"""Draw the app's own animated stickers (run once by the developer; the results are in git).

Every sticker is vector art made here, frame by frame, for a time t that goes 0 → 1
and loops. Frames are drawn with resvg (pip install resvg_py) and joined into an
animated PNG (APNG) with FFmpeg, which browsers play in an <img> and the renderer
plays with the apng demuxer.

    python tools/make_stickers.py            # all stickers
    python tools/make_stickers.py like bell  # only these
"""

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

import resvg_py

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets" / "stickers"
FONTS = str(ROOT / "assets" / "fonts")
SIZE = 360  # pixels; the art is drawn on a 400×400 canvas
FPS = 20

TAU = math.tau
INK = "#141414"  # outlines
WHITE = "#ffffff"


# ---------------------------------------------------------------- small helpers


def wave(t: float, times: float = 1, phase: float = 0) -> float:
    """-1 → 1 → -1, `times` times per loop."""
    return math.sin(TAU * (t * times + phase))


def pulse(t: float, at: float = 0, width: float = 0.12) -> float:
    """0 → 1 → 0 bump around `at` (loops)."""
    d = min(abs(t - at), 1 - abs(t - at))
    return max(0.0, 1 - d / width) ** 2


def ease_out(p: float) -> float:
    p = min(1.0, max(0.0, p))
    return 1 - (1 - p) ** 3


def back(p: float) -> float:
    """Ease out with a little overshoot (a "pop")."""
    p = min(1.0, max(0.0, p))
    c = 1.9
    return 1 + (c + 1) * (p - 1) ** 3 + c * (p - 1) ** 2


def mix(a: float, b: float, p: float) -> float:
    return a + (b - a) * p


def g(inner: str, x: float = 0, y: float = 0, s: float = 1, r: float = 0, cx=200, cy=200) -> str:
    """Group moved by (x, y), turned `r` degrees and scaled `s` around (cx, cy)."""
    return (
        f'<g transform="translate({x:.2f} {y:.2f}) translate({cx} {cy}) rotate({r:.2f}) '
        f'scale({s:.4f}) translate({-cx} {-cy})">{inner}</g>'
    )


def text(
    words: str, x: float, y: float, size: float, fill: str, font: str = "Luckiest Guy",
    stroke: str = INK, width: float = 10, anchor: str = "middle", spacing: float = 0, extra=""
) -> str:  # fmt: skip
    """Bold sticker text with a thick outline behind the letters."""
    return (
        f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round" paint-order="stroke" '
        f'text-anchor="{anchor}" letter-spacing="{spacing}" {extra}>{words}</text>'
    )


def star_points(cx, cy, outer, inner, n=5, turn=-90) -> str:
    pts = []
    for i in range(n * 2):
        r = outer if i % 2 == 0 else inner
        a = math.radians(turn + i * 180 / n)
        pts.append(f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}")
    return " ".join(pts)


def burst(cx, cy, outer, inner, n, fill, turn=0, stroke=INK, width=8) -> str:
    return (
        f'<polygon points="{star_points(cx, cy, outer, inner, n, turn)}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{width}" stroke-linejoin="round"/>'
    )


def sparkle(cx, cy, r, fill="#fff6c8", stroke=None) -> str:
    """A four-point twinkle star."""
    k = r * 0.22
    d = (
        f"M{cx},{cy - r} Q{cx + k},{cy - k} {cx + r},{cy} Q{cx + k},{cy + k} {cx},{cy + r} "
        f"Q{cx - k},{cy + k} {cx - r},{cy} Q{cx - k},{cy - k} {cx},{cy - r}Z"
    )
    edge = f' stroke="{stroke}" stroke-width="5" stroke-linejoin="round"' if stroke else ""
    return f'<path d="{d}" fill="{fill}"{edge}/>'


HEART = (
    "M200,330 C120,270 60,220 60,150 C60,105 95,72 138,72 C165,72 188,88 200,110 "
    "C212,88 235,72 262,72 C305,72 340,105 340,150 C340,220 280,270 200,330Z"
)


def heart(fill="#ff3b5c", s=1.0, x=0.0, y=0.0, r=0.0, width=14) -> str:
    return g(
        f'<path d="{HEART}" fill="{fill}" stroke="{INK}" stroke-width="{width}" '
        f'stroke-linejoin="round"/>'
        '<path d="M110,130 C112,112 124,100 140,98" fill="none" stroke="#ffffff" '
        'stroke-width="12" stroke-linecap="round" opacity="0.7"/>',
        x, y, s, r,
    )  # fmt: skip


def cursor(x, y, s=1.0, pressed=False) -> str:
    """A mouse arrow with its tip at (x, y)."""
    body = "M0,0 L0,92 L24,70 L40,108 L58,100 L42,63 L74,62Z"  # arrow pointing up-left
    sc = s * (0.9 if pressed else 1)
    return (
        f'<g transform="translate({x:.1f} {y:.1f}) scale({sc:.3f})">'
        f'<path d="{body}" fill="{WHITE}" stroke="{INK}" stroke-width="7" stroke-linejoin="round"/></g>'
    )


def drawn(path_d: str, p: float, length: float, color: str, width: float, cap="round") -> str:
    """A line that draws itself: p = 0 (nothing) → 1 (whole line)."""
    off = length * (1 - min(1.0, max(0.0, p)))
    return (
        f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="{width}" '
        f'stroke-linecap="{cap}" stroke-linejoin="round" stroke-dasharray="{length}" '
        f'stroke-dashoffset="{off:.1f}"/>'
    )


def draw_loop(t: float, draw=0.45, hold=0.35) -> float:
    """Draw in (0 → draw), hold, then fade: returns how much is drawn (fade below 0 is
    handled by the caller with `fade_out`)."""
    return ease_out(t / draw)


def fade_out(t: float, start=0.82) -> float:
    return 1 - max(0.0, (t - start) / (1 - start))


def rounded(x, y, w, h, r, fill, stroke=INK, width=10, extra="") -> str:
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="{width}" {extra}/>'
    )


# ---------------------------------------------------------------- the stickers
# Each returns the SVG body for time t (0-1). (id, name, category, seconds, draw)

STICKERS = []


def sticker(sid, name, category, seconds=1.2):
    def add(fn):
        STICKERS.append((sid, name, category, seconds, fn))
        return fn

    return add


# ---- Social


@sticker("subscribe", "Subscribe button", "Social", 2.4)
def _subscribe(t):
    clicked = 0.42 < t < 0.92
    press = pulse(t, 0.42, 0.04)
    pop = back((t - 0.42) / 0.12) if clicked else 1
    s = (1 - 0.08 * press) * (mix(0.92, 1, pop) if clicked else 1)
    color = "#8a8f98" if clicked else "#ff1f2f"
    label = "SUBSCRIBED" if clicked else "SUBSCRIBE"
    size = 46 if clicked else 52
    button = rounded(40, 150, 320, 100, 50, color, width=10) + text(
        label, 200, 218, size, WHITE, width=0, stroke="none"
    )
    if clicked:
        button += (
            f'<g opacity="{min(1, (t - 0.42) / 0.08):.2f}">'
            '<circle cx="345" cy="160" r="30" fill="#2ecc71" stroke="#141414" stroke-width="8"/>'
            '<path d="M331,160 L342,171 L360,150" fill="none" stroke="#fff" stroke-width="9" '
            'stroke-linecap="round" stroke-linejoin="round"/></g>'
        )
    # the mouse comes in, clicks, and leaves
    if t < 0.42:
        p = ease_out(t / 0.4)
        cx, cy = mix(400, 250, p), mix(380, 215, p)
    else:
        p = ease_out((t - 0.55) / 0.35) if t > 0.55 else 0
        cx, cy = mix(250, 420, p), mix(215, 400, p)
    return g(button, s=s) + cursor(cx, cy, 0.9, pressed=press > 0.3)


@sticker("like", "Like", "Social")
def _like(t):
    b = pulse(t, 0.15, 0.2)
    s = 1 + 0.16 * b
    rays = "".join(
        f'<line x1="{200 + 150 * math.cos(a):.1f}" y1="{200 + 150 * math.sin(a):.1f}" '
        f'x2="{200 + (150 + 40 * b) * math.cos(a):.1f}" y2="{200 + (150 + 40 * b) * math.sin(a):.1f}" '
        f'stroke="#2f80ff" stroke-width="12" stroke-linecap="round" opacity="{b:.2f}"/>'
        for a in [i * TAU / 8 + 0.2 for i in range(8)]
    )
    thumb = (
        '<circle cx="200" cy="200" r="130" fill="#2f80ff" stroke="#141414" stroke-width="12"/>'
        '<path d="M132,195 h36 v88 h-36z" fill="#fff" stroke="#141414" stroke-width="9" '
        'stroke-linejoin="round"/>'
        '<path d="M176,195 L214,128 C222,112 248,118 244,140 L236,180 H282 C298,180 306,196 300,210 '
        'L280,268 C276,279 268,284 256,284 H176Z" fill="#fff" stroke="#141414" stroke-width="9" '
        'stroke-linejoin="round"/>'
    )
    return rays + g(thumb, s=s, r=-8 * b)


@sticker("bell", "Notification bell", "Social", 1.4)
def _bell(t):
    swing = 22 * wave(t, 2) * (0.4 + 0.6 * pulse(t, 0.25, 0.45))
    bell = (
        '<path d="M200,70 C140,70 115,120 115,175 C115,230 105,250 80,280 H320 '
        'C295,250 285,230 285,175 C285,120 260,70 200,70Z" fill="#ffc51f" stroke="#141414" '
        'stroke-width="12" stroke-linejoin="round"/>'
        '<rect x="70" y="272" width="260" height="30" rx="15" fill="#ffb000" stroke="#141414" '
        'stroke-width="12"/>'
        '<circle cx="200" cy="64" r="16" fill="#ffc51f" stroke="#141414" stroke-width="10"/>'
        '<path d="M150,120 C140,140 138,160 138,180" fill="none" stroke="#fff3b0" '
        'stroke-width="12" stroke-linecap="round"/>'
    )
    clapper = g(
        '<circle cx="200" cy="320" r="26" fill="#ffb000" stroke="#141414" stroke-width="10"/>',
        x=-1.2 * swing,
    )
    waves = ""
    for side in (-1, 1):
        for i, r in enumerate((60, 95)):
            o = max(0, abs(wave(t, 2)) - 0.3 - i * 0.2)
            waves += (
                f'<path d="M{200 + side * (130 + r * 0.2)},{150 - r * 0.6} '
                f'Q{200 + side * (150 + r * 0.5)},{180} {200 + side * (130 + r * 0.2)},{210 + r * 0.6}" '
                f'fill="none" stroke="#141414" stroke-width="10" stroke-linecap="round" opacity="{o:.2f}"/>'
            )
    return waves + g(clapper + bell, r=swing, cx=200, cy=60)


@sticker("follow", "Follow", "Social")
def _follow(t):
    b = 1 + 0.07 * wave(t, 1)
    plus_turn = 90 * ease_out((t % 0.5) / 0.25) if t % 0.5 < 0.25 else 90
    pill = rounded(30, 140, 340, 120, 60, "#ff2d7a", width=11) + text(
        "FOLLOW", 250, 220, 56, WHITE, width=0, stroke="none"
    )
    plus = g(
        '<circle cx="92" cy="200" r="38" fill="#fff" stroke="#141414" stroke-width="8"/>'
        '<path d="M92,180 V220 M72,200 H112" stroke="#ff2d7a" stroke-width="12" stroke-linecap="round"/>',
        r=plus_turn, cx=92, cy=200,
    )  # fmt: skip
    return g(pill + plus, s=b)


@sticker("heart-like", "Heart burst", "Social", 1.6)
def _heart_like(t):
    beat = 1 + 0.14 * pulse(t, 0.1, 0.1) + 0.1 * pulse(t, 0.3, 0.1)
    small = ""
    for dx, delay, col in [(-110, 0, "#ff6f91"), (110, 0.33, "#ff3b5c"), (-40, 0.66, "#ff9fb8")]:
        p = (t + delay) % 1
        small += heart(
            col, s=0.28 * (1 - 0.3 * p), x=dx + 20 * wave(p, 1), y=-60 - 200 * p, width=22
        ).replace("<g ", f'<g opacity="{(1 - p) * min(1, p * 6):.2f}" ', 1)
    return small + heart(s=beat * 0.92)


@sticker("comment", "Typing bubble", "Social")
def _comment(t):
    bubble = (
        '<path d="M80,90 H320 C345,90 360,105 360,130 V250 C360,275 345,290 320,290 H170 L110,340 '
        'L120,290 H80 C55,290 40,275 40,250 V130 C40,105 55,90 80,90Z" fill="#ffffff" '
        'stroke="#141414" stroke-width="12" stroke-linejoin="round"/>'
    )
    dots = "".join(
        f'<circle cx="{130 + i * 70}" cy="{190 - 26 * pulse(t, i * 0.22 + 0.1, 0.18):.1f}" r="22" '
        f'fill="{["#2f80ff", "#7b61ff", "#ff2d7a"][i]}"/>'
        for i in range(3)
    )
    return bubble + dots


@sticker("share", "Share", "Social")
def _share(t):
    nudge = 18 * ease_out(1 - abs(wave(t, 1)))
    arrow = (
        '<path d="M90,300 C90,190 160,150 240,150 V100 L340,190 L240,280 V230 C180,230 130,245 90,300Z" '
        'fill="#2ecc71" stroke="#141414" stroke-width="13" stroke-linejoin="round"/>'
        '<path d="M120,250 C140,215 175,200 220,198" fill="none" stroke="#b9f5cf" stroke-width="12" '
        'stroke-linecap="round"/>'
    )
    return g(arrow, x=nudge - 9, r=-4 * wave(t, 1))


@sticker("link-in-bio", "Link in bio", "Social")
def _link(t):
    bob = 16 * abs(wave(t, 1, 0.25))
    pill = rounded(30, 70, 340, 110, 55, "#111827", stroke="#ffffff", width=10) + text(
        "LINK IN BIO", 200, 146, 52, "#ffe14d", width=0, stroke="none"
    )
    arrow = (
        f'<path d="M200,{215 + bob} L200,{300 + bob}" stroke="#ffe14d" stroke-width="26" '
        f'stroke-linecap="round"/><path d="M150,{265 + bob} L200,{320 + bob} L250,{265 + bob}" '
        f'fill="none" stroke="#ffe14d" stroke-width="26" stroke-linecap="round" stroke-linejoin="round"/>'
    )
    outline = arrow.replace(
        'stroke="#ffe14d" stroke-width="26"', 'stroke="#141414" stroke-width="40"'
    )
    return outline + arrow + pill


@sticker("swipe-up", "Swipe up", "Social")
def _swipe(t):
    out = ""
    for i in range(3):
        o = 0.25 + 0.75 * pulse(t, 0.66 - i * 0.22, 0.3)
        y = 250 - i * 62
        out += (
            f'<path d="M110,{y + 50} L200,{y} L290,{y + 50}" fill="none" stroke="#141414" '
            f'stroke-width="44" stroke-linecap="round" stroke-linejoin="round" opacity="{o:.2f}"/>'
            f'<path d="M110,{y + 50} L200,{y} L290,{y + 50}" fill="none" stroke="#ffffff" '
            f'stroke-width="26" stroke-linecap="round" stroke-linejoin="round" opacity="{o:.2f}"/>'
        )
    return out + text("SWIPE UP", 200, 370, 46, WHITE, width=9)


# ---- Arrows & pointers


def _block_arrow(fill):
    return (
        f'<path d="M50,160 H220 V95 L350,200 L220,305 V240 H50Z" fill="{fill}" stroke="#141414" '
        'stroke-width="14" stroke-linejoin="round"/>'
        '<path d="M70,180 H230" stroke="#ffffff" stroke-width="10" stroke-linecap="round" opacity="0.6"/>'
    )


@sticker("arrow-right", "Arrow (right)", "Arrows", 0.8)
def _arrow_right(t):
    return g(_block_arrow("#ffd400"), x=-22 + 30 * ease_out(1 - abs(wave(t, 1))))


@sticker("arrow-down", "Arrow (down)", "Arrows", 0.8)
def _arrow_down(t):
    return g(g(_block_arrow("#ff3b3b"), r=90), y=-22 + 30 * ease_out(1 - abs(wave(t, 1))))


@sticker("arrow-left", "Arrow (left)", "Arrows", 0.8)
def _arrow_left(t):
    return g(g(_block_arrow("#22d3ee"), r=180), x=22 - 30 * ease_out(1 - abs(wave(t, 1))))


@sticker("hand-arrow", "Hand-drawn arrow", "Arrows", 1.6)
def _hand_arrow(t):
    p = draw_loop(t)
    o = fade_out(t)
    curve = "M60,320 C80,180 170,100 320,110"
    head = "M262,62 L325,110 L262,160"
    line = drawn(curve, p * 1.15, 380, "#ff2d55", 22) + drawn(
        head, (p - 0.8) * 5, 180, "#ff2d55", 22
    )
    return f'<g opacity="{o:.2f}">{line}</g>'


@sticker("circle-scribble", "Circle it", "Arrows", 1.6)
def _circle(t):
    p = draw_loop(t)
    path = "M210,70 C320,70 370,140 360,210 C350,300 240,330 160,320 C70,305 30,240 45,170 C60,100 140,62 250,80"
    return f'<g opacity="{fade_out(t):.2f}">{drawn(path, p, 1050, "#ff2d2d", 18)}</g>'


@sticker("underline", "Marker underline", "Arrows", 1.4)
def _underline(t):
    p = draw_loop(t, 0.4)
    a = drawn("M40,220 C140,205 260,200 360,212", p, 330, "#ffe600", 34)
    b = drawn("M70,262 C170,250 260,248 340,256", (p - 0.4) / 0.6, 280, "#ffe600", 26)
    return f'<g opacity="{fade_out(t):.2f}">{a}{b}</g>'


@sticker("click", "Click", "Arrows")
def _click(t):
    out = ""
    for i in range(2):
        p = (t + i * 0.5) % 1
        out += (
            f'<circle cx="170" cy="170" r="{20 + 130 * p:.1f}" fill="none" stroke="#ffffff" '
            f'stroke-width="{14 * (1 - p) + 2:.1f}" opacity="{1 - p:.2f}"/>'
        )
    press = pulse(t, 0.02, 0.1)
    return out + cursor(170 + 6 * press, 170 + 6 * press, 1.9, pressed=press > 0.3)


@sticker("check", "Check mark", "Arrows", 1.4)
def _check(t):
    pop = back(t / 0.25)
    circle = '<circle cx="200" cy="200" r="150" fill="#22c55e" stroke="#141414" stroke-width="14"/>'
    tick = drawn("M125,205 L180,260 L285,145", (t - 0.15) / 0.3, 260, "#ffffff", 34)
    return g(circle + tick, s=0.4 + 0.6 * pop if t < 0.25 else 1)


@sticker("cross", "Cross", "Arrows", 1.4)
def _cross(t):
    pop = back(t / 0.25)
    circle = '<circle cx="200" cy="200" r="150" fill="#ef4444" stroke="#141414" stroke-width="14"/>'
    a = drawn("M135,135 L265,265", (t - 0.15) / 0.18, 190, "#ffffff", 34)
    b = drawn("M265,135 L135,265", (t - 0.33) / 0.18, 190, "#ffffff", 34)
    shake = 6 * wave(t, 6) * pulse(t, 0.55, 0.1)
    return g(circle + a + b, s=0.4 + 0.6 * pop if t < 0.25 else 1, x=shake)


# ---- Labels & badges


@sticker("new", "NEW!", "Labels", 1.6)
def _new(t):
    s = 1 + 0.06 * wave(t, 2)
    body = burst(200, 200, 175, 135, 14, "#ffe600", turn=360 * t / 14, width=12) + text(
        "NEW!", 200, 228, 92, "#ff2d55", width=12
    )
    return g(body, s=s, r=-8)


@sticker("sale", "SALE tag", "Labels", 1.6)
def _sale(t):
    tag = (
        '<path d="M120,90 H330 C345,90 355,100 355,115 V285 C355,300 345,310 330,310 H120 L45,200Z" '
        'fill="#ff2d55" stroke="#141414" stroke-width="13" stroke-linejoin="round"/>'
        '<circle cx="105" cy="200" r="16" fill="#fff" stroke="#141414" stroke-width="8"/>'
    ) + text("SALE", 230, 230, 86, WHITE, width=10)
    return g(tag, r=10 * wave(t, 1), cx=60, cy=200)


@sticker("live", "LIVE", "Labels", 1.0)
def _live(t):
    dot = 0.35 + 0.65 * abs(wave(t, 0.5))
    return (
        rounded(40, 135, 320, 130, 26, "#ef1c24", width=12)
        + f'<circle cx="105" cy="200" r="26" fill="#ffffff" opacity="{dot:.2f}"/>'
        + f'<circle cx="105" cy="200" r="{26 + 22 * (t % 1):.1f}" fill="none" stroke="#ffffff" '
        f'stroke-width="5" opacity="{(1 - t) * 0.8:.2f}"/>'
        + text("LIVE", 240, 236, 96, WHITE, width=0, stroke="none")
    )


@sticker("breaking", "Breaking news", "Labels", 1.6)
def _breaking(t):
    shine = mix(-120, 520, (t * 1.25) % 1.25 / 1.25)
    return (
        '<defs><clipPath id="c"><rect x="20" y="120" width="360" height="160" rx="10"/></clipPath>'
        '<linearGradient id="s" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity="0"/>'
        '<stop offset="0.5" stop-color="#fff" stop-opacity="0.55"/><stop offset="1" stop-color="#fff" '
        'stop-opacity="0"/></linearGradient></defs>'
        + rounded(20, 120, 360, 160, 10, "#d90429", width=12)
        + rounded(20, 230, 360, 50, 0, "#141414", width=0)
        + text("BREAKING", 200, 205, 78, WHITE, width=0, stroke="none")
        + text("NEWS", 200, 268, 38, "#ffd60a", width=0, stroke="none", font="Anton", spacing=14)
        + f'<g clip-path="url(#c)"><rect x="{shine:.1f}" y="100" width="90" height="200" '
        'fill="url(#s)" transform="skewX(-20)"/></g>'
    )


@sticker("top10", "TOP 10 ribbon", "Labels", 1.4)
def _top(t):
    s = 1 + 0.05 * wave(t, 1)
    ribbon = (
        (
            '<path d="M120,230 L95,350 L140,325 L170,365 L185,250Z M280,230 L305,350 L260,325 L230,365 '
            'L215,250Z" fill="#1d4ed8" stroke="#141414" stroke-width="11" stroke-linejoin="round"/>'
            '<circle cx="200" cy="170" r="125" fill="#ffc51f" stroke="#141414" stroke-width="13"/>'
            '<circle cx="200" cy="170" r="95" fill="none" stroke="#b45309" stroke-width="7" '
            'stroke-dasharray="6 10"/>'
        )
        + text("TOP", 200, 150, 48, "#7c2d12", width=0, stroke="none")
        + text("10", 200, 228, 88, WHITE, width=10)
    )
    glint = sparkle(285, 80, 30 * pulse(t, 0.5, 0.25))
    return g(ribbon, s=s, r=5 * wave(t, 1)) + glint


# ---- Comic


def _comic(word, fill, color, t, size=96, turn=0):
    s = 1 + 0.12 * pulse(t, 0.08, 0.14) + 0.04 * wave(t, 2)
    shake = 5 * wave(t, 7) * pulse(t, 0.1, 0.18)
    body = burst(200, 200, 185, 120, 12, fill, turn=turn, width=12) + text(
        word, 200, 200 + size * 0.36, size, color, width=12
    )
    return g(body, s=s, x=shake, r=-6)


@sticker("wow", "WOW!", "Comic")
def _wow(t):
    return _comic("WOW!", "#ffe600", "#ff2d55", t)


@sticker("omg", "OMG", "Comic")
def _omg(t):
    return _comic("OMG", "#a855f7", "#ffe600", t, 104, 15)


@sticker("boom", "BOOM!", "Comic")
def _boom(t):
    return _comic("BOOM!", "#ff7a00", "#ffffff", t, 84, 8)


@sticker("lol", "LOL", "Comic")
def _lol(t):
    bubble = (
        '<path d="M200,60 C300,60 365,115 365,185 C365,255 300,305 205,305 C180,305 160,302 140,296 '
        'L70,345 L92,275 C55,250 35,220 35,185 C35,115 100,60 200,60Z" fill="#4ade80" stroke="#141414" '
        'stroke-width="13" stroke-linejoin="round"/>'
    ) + text("LOL", 200, 222, 110, WHITE, width=12)
    return g(bubble, r=8 * wave(t, 1), s=1 + 0.05 * wave(t, 2))


@sticker("exclaim", "!!", "Comic", 0.8)
def _exclaim(t):
    shake = 10 * wave(t, 4)
    return g(text("!!", 200, 320, 300, "#ff2d2d", width=16), r=shake)


@sticker("question", "???", "Comic", 1.4)
def _question(t):
    out = ""
    for i, (x, size, col) in enumerate(
        [(110, 150, "#38bdf8"), (210, 230, "#2f80ff"), (310, 150, "#38bdf8")]
    ):
        hop = 26 * pulse(t, i * 0.25 + 0.1, 0.18)
        out += g(
            text("?", x, 300 - hop, size, col, width=14), r=12 * wave(t, 1, i / 3), cx=x, cy=230
        )
    return out


@sticker("speech-hi", "Speech: HI!", "Comic")
def _hi(t):
    s = mix(0.85, 1, back((t % 1) / 0.3)) if t < 0.3 else 1 + 0.03 * wave(t, 1)
    bubble = (
        '<path d="M60,70 H340 C360,70 372,82 372,102 V250 C372,270 360,282 340,282 H200 L120,350 '
        'L135,282 H60 C40,282 28,270 28,250 V102 C28,82 40,70 60,70Z" fill="#ffffff" stroke="#141414" '
        'stroke-width="13" stroke-linejoin="round"/>'
    ) + text("HI!", 200, 222, 128, "#2f80ff", width=0, stroke="none")
    return g(bubble, s=s, r=-4)


@sticker("thinking", "Thought bubble", "Comic", 1.6)
def _thought(t):
    cloud = (
        '<path d="M110,240 C60,240 45,190 75,165 C55,120 100,85 140,100 C150,60 215,55 235,90 '
        "C270,62 330,85 325,130 C365,140 365,200 330,215 C335,255 285,270 260,250 C240,280 175,280 "
        '160,250 C145,255 125,252 110,240Z" fill="#ffffff" stroke="#141414" stroke-width="12" '
        'stroke-linejoin="round"/>'
        '<circle cx="110" cy="300" r="22" fill="#fff" stroke="#141414" stroke-width="10"/>'
        '<circle cx="78" cy="345" r="13" fill="#fff" stroke="#141414" stroke-width="8"/>'
    )
    dots = "".join(
        f'<circle cx="{150 + i * 55}" cy="175" r="16" fill="#141414" '
        f'opacity="{0.25 + 0.75 * (1 if t * 4 > i + 0.2 else 0):.2f}"/>'
        for i in range(3)
    )
    return g(cloud + dots, y=6 * wave(t, 1))


@sticker("wait", "Wait for it…", "Comic", 1.6)
def _wait(t):
    dots = "." * min(3, int(t * 4))
    return g(
        text("WAIT", 200, 175, 110, "#ffe600", width=14)
        + text(f"FOR IT{dots}", 60, 285, 72, WHITE, width=12, anchor="start"),
        r=-5, s=1 + 0.03 * wave(t, 2),
    )  # fmt: skip


# ---- Sparkles & shapes


@sticker("sparkles", "Sparkles", "Sparkle", 1.4)
def _sparkles(t):
    out = ""
    for x, y, r, phase, col in [
        (150, 170, 110, 0, "#fff3a0"), (290, 100, 60, 0.33, "#ffffff"), (285, 290, 70, 0.66, "#ffd84d")
    ]:  # fmt: skip
        k = 0.35 + 0.65 * abs(wave(t, 1, phase))
        out += g(sparkle(x, y, r * k, fill=col, stroke=INK), r=30 * wave(t, 0.5, phase), cx=x, cy=y)
    return out


@sticker("stars", "Spinning stars", "Sparkle", 2.0)
def _stars(t):
    out = ""
    for i in range(6):
        a = TAU * (i / 6 + t / 2)
        x, y = 200 + 120 * math.cos(a), 200 + 120 * math.sin(a)
        size = 34 + 10 * wave(t, 2, i / 6)
        col = ["#ffe600", "#ff8fab", "#7dd3fc"][i % 3]
        out += f'<polygon points="{star_points(x, y, size, size * 0.45, 5, -90 + t * 360)}" fill="{col}" stroke="#141414" stroke-width="7" stroke-linejoin="round"/>'
    return out


@sticker("focus-lines", "Focus lines", "Sparkle", 0.6)
def _focus(t):
    out = ""
    for i in range(28):
        a = TAU * i / 28 + 0.05 * wave(t, 1, i * 0.37)
        r0 = 120 + 30 * abs(wave(t, 1, i * 0.21))
        out += (
            f'<path d="M{200 + r0 * math.cos(a - 0.03):.1f},{200 + r0 * math.sin(a - 0.03):.1f} '
            f"L{200 + 260 * math.cos(a):.1f},{200 + 260 * math.sin(a):.1f} "
            f'L{200 + r0 * math.cos(a + 0.03):.1f},{200 + r0 * math.sin(a + 0.03):.1f}Z" fill="#141414"/>'
        )
    return out


@sticker("confetti-pop", "Party popper", "Sparkle", 1.4)
def _popper(t):
    bits = ""
    for i in range(14):
        p = (t + i / 14) % 1
        a = math.radians(-100 + 80 * ((i * 37) % 14) / 14)
        d = 60 + 220 * ease_out(p)
        x = 120 + d * math.cos(a) + 25 * wave(p, 2, i / 5)
        y = 290 + d * math.sin(a) + 120 * p * p
        col = ["#ff2d55", "#ffd400", "#22d3ee", "#a855f7", "#22c55e"][i % 5]
        bits += g(
            f'<rect x="{x - 13:.1f}" y="{y - 7:.1f}" width="26" height="14" rx="3" fill="{col}" '
            'stroke="#141414" stroke-width="4"/>',
            r=360 * p + i * 40, cx=x, cy=y,
        ).replace("<g ", f'<g opacity="{min(1, (1 - p) * 3):.2f}" ', 1)  # fmt: skip
    cone = (
        '<path d="M60,360 L170,250 L110,220Z" fill="#ffb000" stroke="#141414" stroke-width="11" '
        'stroke-linejoin="round"/><path d="M88,330 L140,300 M74,350 L102,335" stroke="#ff2d55" '
        'stroke-width="10" stroke-linecap="round"/>'
    )
    return bits + g(cone, r=4 * wave(t, 2), cx=80, cy=340)


@sticker("lightning", "Lightning", "Sparkle", 0.8)
def _bolt(t):
    flicker = 0.6 + 0.4 * (1 if (int(t * 8) % 3) else 0)
    bolt = (
        '<path d="M230,30 L90,220 H185 L150,370 L310,160 H210Z" fill="#ffe600" stroke="#141414" '
        'stroke-width="14" stroke-linejoin="round"/>'
    )
    glow = f'<path d="M230,30 L90,220 H185 L150,370 L310,160 H210Z" fill="#fff9b0" opacity="{0.5 * flicker:.2f}" transform="translate(200 200) scale(1.18) translate(-200 -200)"/>'
    return glow + g(bolt, s=0.95 + 0.05 * flicker)


@sticker("fire", "Fire", "Sparkle", 0.9)
def _fire(t):
    def flame(scale, fill, phase):
        w1, w2 = 14 * wave(t, 2, phase), 10 * wave(t, 3, phase + 0.3)
        d = (
            f"M200,{360} C110,360 75,290 95,225 C110,180 140,165 140,{120 + w2} "
            f"C175,150 175,180 180,195 C185,140 215,{80 + w1} 240,{40 + w1} "
            f"C250,110 300,150 305,230 C312,300 280,360 200,360Z"
        )
        return g(
            f'<path d="{d}" fill="{fill}" stroke="#141414" stroke-width="{12 / scale:.1f}" stroke-linejoin="round"/>',
            s=scale,
            y=(1 - scale) * 160,
        )

    return flame(1, "#ff4d00", 0) + flame(0.7, "#ffa000", 0.2) + flame(0.42, "#ffe066", 0.45)


@sticker("hearts", "Floating hearts", "Sparkle", 2.0)
def _hearts(t):
    out = ""
    for i, (x, size, col) in enumerate(
        [
            (120, 0.32, "#ff3b5c"),
            (220, 0.42, "#ff6f91"),
            (300, 0.28, "#ff9fb8"),
            (170, 0.24, "#ff3b5c"),
        ]
    ):
        p = (t + i / 4) % 1
        out += heart(
            col, s=size, x=x - 200 + 25 * wave(p, 1), y=150 - 300 * p, width=26, r=15 * wave(p, 1)
        ).replace("<g ", f'<g opacity="{min(1, p * 5) * (1 - p):.2f}" ', 1)
    return out


@sticker("music-notes", "Music notes", "Sparkle", 2.0)
def _notes(t):
    def note(x, y, col, double):
        if double:
            return (
                f'<path d="M{x},{y} V{y - 110} L{x + 90},{y - 130} V{y - 20}" fill="none" stroke="#141414" stroke-width="12"/>'
                f'<path d="M{x},{y - 110} L{x + 90},{y - 130}" stroke="#141414" stroke-width="22"/>'
                f'<ellipse cx="{x - 22}" cy="{y}" rx="28" ry="21" fill="{col}" stroke="#141414" stroke-width="9" transform="rotate(-20 {x - 22} {y})"/>'
                f'<ellipse cx="{x + 68}" cy="{y - 20}" rx="28" ry="21" fill="{col}" stroke="#141414" stroke-width="9" transform="rotate(-20 {x + 68} {y - 20})"/>'
            )
        return (
            f'<path d="M{x},{y} V{y - 120} C{x + 30},{y - 100} {x + 50},{y - 95} {x + 45},{y - 60}" fill="none" stroke="#141414" stroke-width="12" stroke-linecap="round"/>'
            f'<ellipse cx="{x - 22}" cy="{y}" rx="28" ry="21" fill="{col}" stroke="#141414" stroke-width="9" transform="rotate(-20 {x - 22} {y})"/>'
        )

    out = ""
    for i, (x, col, double) in enumerate(
        [(110, "#a855f7", True), (270, "#22d3ee", False), (190, "#ff2d7a", False)]
    ):
        p = (t + i / 3) % 1
        out += g(
            note(x, 330, col, double), y=-200 * p, r=12 * wave(p, 1), s=0.8, cx=x, cy=300
        ).replace("<g ", f'<g opacity="{min(1, p * 5) * min(1, (1 - p) * 3):.2f}" ', 1)
    return out


@sticker("100", "100", "Sparkle", 1.0)
def _hundred(t):
    shake = 3 * wave(t, 6)
    body = text(
        "100", 200, 240, 170, "#ef1c24", font="Permanent Marker", width=0, stroke="none"
    ) + (
        '<path d="M60,275 C150,262 260,262 345,275" fill="none" stroke="#ef1c24" stroke-width="16" stroke-linecap="round"/>'
        '<path d="M80,310 C170,298 250,298 330,310" fill="none" stroke="#ef1c24" stroke-width="14" stroke-linecap="round"/>'
    )
    return g(body, r=-8 + shake, s=1 + 0.05 * pulse(t, 0.1, 0.2))


@sticker("coin", "Spinning coin", "Sparkle", 1.2)
def _coin(t):
    sx = math.cos(TAU * t)
    face = (
        '<circle cx="200" cy="200" r="140" fill="#ffc51f" stroke="#141414" stroke-width="13"/>'
        '<circle cx="200" cy="200" r="108" fill="none" stroke="#e09b00" stroke-width="9"/>'
    ) + (
        text("$", 200, 262, 170, "#e09b00", font="Anton", width=0, stroke="none") if sx > 0 else ""
    )
    return (
        f'<g transform="translate(200 0) scale({max(0.06, abs(sx)):.3f} 1) translate(-200 0)">{face}</g>'
        + sparkle(300, 90, 34 * pulse(t, 0.0, 0.2))
    )


@sticker("clock", "Ticking clock", "Sparkle", 2.0)
def _clock(t):
    tick = math.floor(t * 8) / 8  # jumps, like a real clock
    hand = 360 * tick
    body = (
        '<circle cx="200" cy="210" r="140" fill="#ffffff" stroke="#141414" stroke-width="14"/>'
        + "".join(
            f'<line x1="{200 + 112 * math.sin(TAU * i / 12):.1f}" y1="{210 - 112 * math.cos(TAU * i / 12):.1f}" '
            f'x2="{200 + 125 * math.sin(TAU * i / 12):.1f}" y2="{210 - 125 * math.cos(TAU * i / 12):.1f}" '
            'stroke="#141414" stroke-width="9" stroke-linecap="round"/>'
            for i in range(12)
        )
        + g(
            '<line x1="200" y1="210" x2="200" y2="110" stroke="#ef4444" stroke-width="12" stroke-linecap="round"/>',
            r=hand,
            cx=200,
            cy=210,
        )
        + '<line x1="200" y1="210" x2="255" y2="210" stroke="#141414" stroke-width="14" stroke-linecap="round"/>'
        '<circle cx="200" cy="210" r="14" fill="#141414"/>'
        '<rect x="175" y="40" width="50" height="36" rx="8" fill="#ef4444" stroke="#141414" stroke-width="10"/>'
    )
    return g(body, r=3 * wave(t, 8))


@sticker("loading", "Loading", "Sparkle", 1.0)
def _loading(t):
    out = ""
    for i in range(8):
        a = TAU * i / 8
        o = 0.15 + 0.85 * ((i / 8 - t) % 1)
        out += (
            f'<circle cx="{200 + 120 * math.cos(a):.1f}" cy="{200 + 120 * math.sin(a):.1f}" r="30" '
            f'fill="#ffffff" stroke="#141414" stroke-width="8" opacity="{o:.2f}"/>'
        )
    return out


@sticker("countdown", "3-2-1 countdown", "Sparkle", 3.0)
def _countdown(t):
    n = 3 - int(t * 3)
    p = (t * 3) % 1
    s = mix(1.5, 1, ease_out(p / 0.3)) if p < 0.3 else 1
    ring = drawn("M200,55 A145,145 0 1 1 199.9,55", 1 - p, 912, "#ffe600", 22, cap="butt")
    return (
        '<circle cx="200" cy="200" r="145" fill="#141414" opacity="0.85"/>'
        + ring
        + g(text(str(n), 200, 262, 180, WHITE, width=0, stroke="none"), s=s)
    )


@sticker("thanks", "THANKS!", "Labels", 1.4)
def _thanks(t):
    return g(
        text("THANKS", 200, 205, 96, "#ff2d7a", width=14)
        + text("for watching", 200, 280, 50, WHITE, font="Permanent Marker", width=10),
        r=-6 + 3 * wave(t, 1), s=1 + 0.04 * wave(t, 2),
    )  # fmt: skip


# ---------------------------------------------------------------- making the files


def frame(fn, t: float) -> bytes:
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 400" width="{SIZE}" height="{SIZE}">{fn(t)}</svg>'
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, font_dirs=[FONTS], width=SIZE, height=SIZE))


def make(sid: str, seconds: float, fn) -> Path:
    frames = max(2, round(seconds * FPS))
    target = OUT / f"{sid}.apng"
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(frames):
            (Path(tmp) / f"{i:03d}.png").write_bytes(frame(fn, i / frames))
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", f"{tmp}/%03d.png",
             "-plays", "0", "-pred", "mixed", "-f", "apng", str(target)],
            check=True,
        )  # fmt: skip
    return target


def main(only: list[str]) -> None:
    catalogue_file = OUT / "stickers.json"
    old = json.loads(catalogue_file.read_text("utf-8"))
    emoji = [s for s in old if not s.get("animated")]
    for s in emoji:
        s["category"] = "Emoji"  # the Twemoji pictures, kept at the end
    made = []
    for sid, name, category, seconds, fn in STICKERS:
        if not only or sid in only:
            path = make(sid, seconds, fn)
            print(f"{path.name:24} {path.stat().st_size // 1024:5} KB")
        made.append(
            {"id": sid, "name": name, "category": category, "file": f"{sid}.apng", "animated": True}
        )
    catalogue_file.write_text(json.dumps(made + emoji, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1:])
