"""Video effects you can drop on any part of the video, and the custom transitions.

Every effect is built from plain FFmpeg filters. In a rendered piece the picture runs on
the whole video's clock (see render.piece_command), so an effect between `start` and
`end` seconds is switched on with  enable='between(t,start,end)'.

`intensity` (0-100) makes each effect gentler or stronger.
"""

import math

from pydantic import BaseModel

from studio.models import EffectClip


class EffectInfo(BaseModel):
    id: str
    name: str
    category: str
    description: str


# (id, name, category, description)
_TABLE = [
    ("fade-in-black", "Fade in (black)", "Basic", "Comes out of black"),
    ("fade-out-black", "Fade out (black)", "Basic", "Goes to black"),
    ("fade-in-white", "Fade in (white)", "Basic", "Comes out of white"),
    ("fade-out-white", "Fade out (white)", "Basic", "Goes to white"),
    ("flash", "Flash", "Basic", "A bright white flash"),
    ("strobe", "Strobe", "Basic", "Fast flashing light"),
    ("static", "TV static", "Retro", "Black-and-white noise"),
    ("black-noise", "Black noise", "Retro", "Dark, grainy noise"),
    ("vhs", "VHS", "Retro", "Old tape: scanlines, colour bleed"),
    ("old-film", "Old film", "Retro", "Sepia, grain and flicker"),
    ("glitch", "Glitch", "Glitch", "Digital glitches and jumps"),
    ("rgb-split", "RGB split", "Glitch", "Colours pulled apart"),
    ("pixelate", "Pixelate", "Glitch", "Big square pixels"),
    ("shake", "Shake", "Motion", "Camera shake"),
    ("zoom-pulse", "Zoom pulse", "Motion", "Beat-like zoom in and out"),
    ("zoom-in", "Zoom in", "Motion", "Pushes into the picture"),
    ("zoom-blur", "Zoom blur", "Motion", "Fast zoom with blur"),
    ("light-leak", "Light leak", "Light", "Warm light sweeping across"),
    ("film-burn", "Film burn", "Light", "Orange burning flares"),
    ("dream-glow", "Dream glow", "Light", "Soft, glowing picture"),
    ("black-white", "Black & white", "Color", "No colour"),
    ("sepia", "Sepia", "Color", "Warm brown, like old photos"),
    ("invert", "Invert", "Color", "Negative colours"),
    ("color-cycle", "Colour cycle", "Color", "Colours keep changing"),
    ("blur", "Blur", "Color", "Soft blur"),
    ("vignette", "Vignette", "Color", "Dark edges"),
    ("mirror", "Mirror", "Color", "Flipped left to right"),
    ("blink", "Blink", "Basic", "Eyelids closing and opening"),
    ("cinematic-bars", "Cinema bars", "Basic", "Black bars slide in, film look"),
    ("film-grain", "Film grain", "Retro", "Fine moving grain"),
    ("night-vision", "Night vision", "Retro", "Green, grainy night camera"),
    ("thermal", "Thermal", "Retro", "Heat camera colours"),
    ("posterize", "Posterize", "Retro", "Few flat colours, poster style"),
    ("rgb-shake", "RGB shake", "Glitch", "Colours jumping left and right"),
    ("earthquake", "Earthquake", "Motion", "Violent shaking"),
    ("heartbeat", "Heartbeat", "Motion", "Double zoom pulse like a heartbeat"),
    ("zoom-out", "Zoom out", "Motion", "Pulls back from the picture"),
    ("lens-flare", "Lens flare", "Light", "A bright flare sliding across"),
    ("sparkle", "Sparkle", "Particles", "Twinkling star sparkles"),
    ("glow-pulse", "Glow pulse", "Light", "Brightness gently pulsing"),
    ("neon-edges", "Neon edges", "Color", "Glowing coloured outlines"),
    ("sketch", "Sketch", "Color", "Pencil drawing"),
    ("kaleidoscope", "Kaleidoscope", "Color", "Four-way mirror"),
    ("split-screen", "Split screen", "Color", "Four copies in a grid"),
    ("flip-vertical", "Upside down", "Color", "Flipped top to bottom"),
    ("warm", "Warm", "Color", "Golden, warmer colours"),
    ("cool", "Cool", "Color", "Blue, colder colours"),
    ("duotone", "Duotone", "Color", "Two-colour pink and blue look"),
    ("black-flash", "Black flash", "Basic", "Quick black frames, like a camera flicker"),
    ("blur-in", "Blur in", "Basic", "Starts blurry and comes into focus"),
    ("blur-out", "Blur out", "Basic", "Goes out of focus"),
    ("impact", "Impact", "Motion", "A punchy zoom hit, great on a beat drop"),
    ("swing", "Swing", "Motion", "The picture sways from side to side"),
    ("spin", "Spin", "Motion", "One full turn"),
    ("snow", "Snow", "Particles", "Soft snowflakes falling"),
    ("rain", "Rain", "Particles", "Rain streaks, slightly darker picture"),
    ("bokeh", "Bokeh", "Particles", "Soft glowing light circles drifting up"),
    ("confetti", "Confetti", "Particles", "Colourful confetti raining down"),
    ("rainbow", "Rainbow light", "Light", "A moving rainbow glow"),
    ("mist", "Mist", "Light", "Slow drifting fog"),
]  # fmt: skip
VIDEO_EFFECTS = [EffectInfo(id=i, name=n, category=c, description=d) for i, n, c, d in _TABLE]
EFFECTS_BY_ID = {e.id: e for e in VIDEO_EFFECTS}

SEPIA = "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131"


def _n(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".") or "0"


def _random(t: str, speed: int, seed: float) -> str:
    """A different random number (0-1) every 1/speed seconds, the same on every computer."""
    x = f"sin(floor({t}*{speed})*{seed})*43758.5453"
    return f"({x}-floor({x}))"


def _frac(x: str) -> str:
    return f"(({x})-floor({x}))"


def _ease(p: str) -> str:
    """Smooth start and stop (ease in-out cubic) for p going 0 → 1."""
    return f"if(lt({p},0.5),4*pow({p},3),1-pow(2-2*{p},3)/2)"


def particle_alpha(
    cell: float, vx: float, vy: float, seed: float, density: float, radius: float,
    shape: str = "dot", sway: float = 0.0,
) -> str:  # fmt: skip
    """geq: how much of a particle covers pixel (X, Y) at time T (0-1).

    The picture is cut into a grid of `cell`-pixel squares that moves with the speed
    (vx, vy); a random number per square says whether it holds a particle (above
    `density`) and where. The browser preview (effectPreview.jsx) uses the same maths.
    """
    x = f"(X-T*{_n(vx)}+{_n(sway)}*sin(T*1.7+Y*0.05))" if sway else f"(X-T*{_n(vx)})"
    parts = [
        f"st(0,{x}/{_n(cell)})",
        f"st(1,(Y-T*{_n(vy)})/{_n(cell)})",
        f"st(2,{_frac(f'sin(floor(ld(0))*12.9898+floor(ld(1))*78.233+{_n(seed)})*43758.5453')})",
        f"st(3,({_frac('ld(0)')}-0.25-0.5*{_frac('ld(2)*7.31')})*{_n(cell)})",
        f"st(4,({_frac('ld(1)')}-0.25-0.5*{_frac('ld(2)*3.77')})*{_n(cell)})",
    ]
    r = f"({_n(radius)}*(0.6+0.8*{_frac('ld(2)*5.13')}))"  # every particle its own size
    if shape == "streak":  # rain: long, thin and slanted
        cover = f"clip(1-hypot(ld(3)+ld(4)*0.2,ld(4)/9)/{r},0,1)"
    elif shape == "square":  # confetti: a flat square that flutters
        flutter = "max(0.15,abs(sin(T*6+ld(2)*20)))"
        cover = f"lt(max(abs(ld(3)),abs(ld(4))/{flutter}),{r})"
    elif shape == "star":  # a twinkling four-point star
        twinkle = "pow(max(0,sin(T*3+ld(2)*40)),2)"
        glow = "(exp(-abs(ld(3))*0.9-abs(ld(4))*0.12)+exp(-abs(ld(4))*0.9-abs(ld(3))*0.12))"
        cover = f"min(1,{glow}*{twinkle})*lt(hypot(ld(3),ld(4)),{r}*4)"
    elif shape == "bokeh":  # a soft disc with a slightly brighter rim, gently pulsing
        d = f"(hypot(ld(3),ld(4))/{r})"
        cover = f"clip((1-{d})*6,0,1)*(0.55+0.3*{d})*(0.7+0.3*sin(T*2+ld(2)*6.28))"
    else:
        cover = f"clip(1-hypot(ld(3),ld(4))/{r},0,1)"
    return ";".join([*parts, f"gt(ld(2),{_n(density)})*{cover}"])


def particle_color(seed_mult: float, phase: float) -> str:
    """geq: a bright colour per particle (call after particle_alpha's st() steps)."""
    return f"128+127*sin(ld(2)*{_n(seed_mult)}+{_n(phase)})"


def effect_graph(
    e: EffectClip, src: str, out: str, start: float, end: float,
    w: int, h: int, fps: int, seconds: float, offset: float,
) -> str:  # fmt: skip
    """Filters that draw effect `e` (on between `start` and `end`, video time) over [src].

    `seconds` is how long this piece is, `offset` where it starts in the video: extra
    pictures made here (colour layers, light leaks) start at the piece's real time.
    """
    k = e.intensity / 100
    length = max(0.04, end - start)
    on = f"between(t,{_n(start)},{_n(end)})"
    en = f":enable='{on}'"
    shift = f"setpts=PTS+{_n(offset)}/TB"
    layer_time = f"d={_n(seconds + 1)}"

    def plain(filters: str) -> str:
        return f"[{src}]{filters}[{out}]"

    def boxes(filters: str, items: list[tuple[str, str, str, str, str]]) -> str:
        """Solid boxes that move: (colour, width, height, x, y) laid over the picture.

        (drawbox can't move a box over time: its `t` means line thickness, not time.)
        """
        parts = [f"[{src}]{filters or 'null'}[{out}0]"]
        for i, (color, bw, bh, x, y) in enumerate(items):
            last = out if i == len(items) - 1 else f"{out}{i + 1}"
            parts.append(
                f"color=c={color}:s={bw}x{bh}:r={fps}:{layer_time},format=rgba,{shift}[{out}k{i}];"
                f"[{out}{i}][{out}k{i}]overlay=x='{x}':y='{y}'{en}[{last}]"
            )
        return ";".join(parts)

    def color_layer(color: str, fade: str, fade_len: float, peak: float) -> str:
        return (
            f"color=c={color}:s={w}x{h}:r={fps}:{layer_time},format=yuva420p,{shift},"
            f"fade=t={fade}:st={_n(start)}:d={_n(fade_len)}:alpha=1,"
            f"colorchannelmixer=aa={_n(peak)}[{out}l];"
            f"[{src}][{out}l]overlay=format=auto{en},format=yuv420p[{out}]"
        )

    def zoom(z: str, extra: str = "") -> str:
        # zoompan makes its own clock, so put the video's clock back afterwards
        return (
            f"[{src}]zoompan=z='if({on.replace('t,', 'it,')},{z},1)'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={w}x{h}:fps={fps},"
            f"setpts=PTS-STARTPTS+{_n(offset)}/TB,setsar=1{extra}[{out}]"
        )

    def light(r: str, g: str, b: str, mode: str = "screen", opacity: float | None = None) -> str:
        # drawn small (cheap), then stretched over the frame and blended on top
        return (
            f"nullsrc=s=160x90:r={fps}:{layer_time},{shift},format=gbrp,"
            f"geq=r='{r}':g='{g}':b='{b}',scale={w}:{h},format=gbrp[{out}l];"
            f"[{src}]format=gbrp[{out}b];"
            f"[{out}b][{out}l]blend=all_mode={mode}"
            f":all_opacity={_n(opacity if opacity is not None else 0.3 + 0.7 * k)}{en},"
            f"format=yuv420p[{out}]"
        )

    p = f"((T-{_n(start)})/{_n(length)})"  # 0 → 1 through the effect (in geq)
    kind = e.kind
    if kind == "fade-in-black":
        return color_layer("black", "out", length, 1)
    if kind == "fade-out-black":
        return color_layer("black", "in", length, 1)
    if kind == "fade-in-white":
        return color_layer("white", "out", length, 1)
    if kind == "fade-out-white":
        return color_layer("white", "in", length, 1)
    if kind == "flash":
        # like an over-exposed camera flash: a quick burst that fades out
        u = f"(T-{_n(start)})"
        env = f"if(lt({u},0.06),{u}/0.06,exp(-({u}-0.06)/{_n(0.12 + 0.2 * k)}))"
        e2 = f"{_n(0.6 + 0.4 * k)}*{env}"
        return (
            f"[{src}]split[{out}a][{out}b];[{out}a][{out}b]blend="
            f"c0_expr='A+(255-A)*{e2}':c1_expr='A+(128-A)*{e2}':c2_expr='A+(128-A)*{e2}'{en}[{out}]"
        )
    if kind == "strobe":
        beat = 0.24
        expr = f"{_n(0.2 + 0.5 * k)}*{on}*lt(mod(t-{_n(start)},{beat}),{beat / 2})"
        return plain(f"eq=brightness='{expr}':eval=frame")
    if kind == "static":
        return plain(
            f"noise=alls={round(30 + 60 * k)}:allf=t+u{en},hue=s=0{en},"
            f"eq=contrast={_n(1 + 0.6 * k)}{en}"
        )
    if kind == "black-noise":
        return plain(
            f"eq=brightness={_n(-0.12 - 0.25 * k)}:contrast=1.2{en},"
            f"noise=alls={round(25 + 45 * k)}:allf=t+u{en},hue=s=0.2{en}"
        )
    if kind == "vhs":
        px = max(2, round(w * 0.004 * (0.5 + k)))
        look = (
            f"rgbashift=rh=-{px}:bh={px}{en},noise=alls={round(8 + 14 * k)}:allf=t{en},"
            f"eq=saturation=1.35:contrast=1.1{en},"
            f"drawgrid=w=iw:h=4:t=1:c=black@{_n(0.12 + 0.25 * k)}{en},gblur=sigma=0.7{en}"
        )
        # the bright tracking band that rolls down the picture
        return boxes(look, [("white@0.13", str(w), str(max(2, h // 20)), "0", "mod(t*H*0.35,H)")])
    if kind == "old-film":
        flicker = f"{_n(0.04 + 0.06 * k)}*sin(t*37)*{on}"
        look = (
            f"{SEPIA}{en},noise=alls={round(10 + 20 * k)}:allf=t{en},"
            f"vignette=angle={_n(0.5 + 0.4 * k)}{en},eq=brightness='{flicker}':eval=frame"
        )
        # a scratch on the film that jumps around (off now and then)
        scratch = f"if(gt({_random('t', 8, 4.1)},0.4),W*{_random('t', 8, 17.3)},-10)"
        return boxes(look, [("white@0.35", str(max(2, w // 400)), str(h), scratch, "0")])
    if kind == "glitch":
        # 15 times a second: maybe a hit. A hit shifts two bands of the picture sideways,
        # pulls the colours apart and adds a little noise, like CapCut's glitch.
        hit = f"{on}*gt({_random('t', 15, 12.9898)},{_n(0.7 - 0.4 * k)})"
        y1, y2 = _random("t", 15, 78.233), _random("t", 15, 51.17)
        dx1 = f"({_random('t', 15, 37.719)}-0.5)*W*{_n(0.08 + 0.14 * k)}"
        dx2 = f"({_random('t', 15, 93.989)}-0.5)*W*{_n(0.06 + 0.1 * k)}"
        px = max(4, round(w * 0.012 * (0.5 + k)))
        return (
            f"[{src}]split=3[{out}a][{out}b][{out}c];"
            f"[{out}b]crop=w=iw:h=trunc(ih*0.12/2)*2:x=0:y='ih*0.86*{y1}'[{out}s];"
            f"[{out}c]crop=w=iw:h=trunc(ih*0.05/2)*2:x=0:y='ih*0.93*{y2}'[{out}t];"
            f"[{out}a][{out}s]overlay=x='{dx1}':y='H*0.86*{y1}':enable='{hit}'[{out}u];"
            f"[{out}u][{out}t]overlay=x='{dx2}':y='H*0.93*{y2}':enable='{hit}',"
            f"rgbashift=rh=-{px}:bh={px}:enable='{hit}',noise=alls=25:allf=t:enable='{hit}'[{out}]"
        )
    if kind == "rgb-split":
        px = max(2, round(w * 0.012 * (0.3 + k)))
        return plain(f"rgbashift=rh=-{px}:bh={px}:gv={px // 2}{en}")
    if kind == "pixelate":
        block = max(4, round(w / (90 - 70 * k)))
        return plain(f"pixelize=w={block}:h={block}{en}")
    if kind == "shake":
        return _jitter(src, out, w, 0.02 * (0.3 + k), 0.012 + 0.02 * k, 15, 1.12, on)
    zp = f"clip((it-{_n(start)})/{_n(length)},0,1)"  # 0 → 1 through the effect (zoompan)
    if kind == "zoom-pulse":
        # on the beat (120 BPM): a quick push in that eases back out
        return zoom(f"1+{_n(0.05 + 0.12 * k)}*exp(-mod(it-{_n(start)},0.5)*9)")
    if kind == "zoom-in":
        return zoom(f"1+{_n(0.15 + 0.45 * k)}*{_ease(zp)}")
    if kind == "zoom-blur":
        sigma = _n(2 + 8 * k)
        return zoom(f"1+{_n(0.3 + 0.6 * k)}*pow({zp},2)", f",gblur=sigma={sigma}{en}")
    if kind == "light-leak":
        blob = f"exp(-(pow(X-W*(-0.2+1.4*{p}),2)+pow(Y-H*0.3,2))/(2*pow(W*0.33,2)))"
        return light(f"255*{blob}", f"150*{blob}", f"50*{blob}")
    if kind == "film-burn":
        one = f"exp(-(pow(X-W*(0.1+0.3*{p}),2)+pow(Y-H*0.8,2))/(2*pow(W*0.22,2)))"
        two = f"exp(-(pow(X-W*(0.95-0.2*{p}),2)+pow(Y-H*0.15,2))/(2*pow(W*0.18,2)))"
        glow = f"min(1,({one}+{two})*(0.75+0.25*sin(T*23)))"
        return light(f"255*{glow}", f"120*{glow}", f"25*{glow}")
    if kind == "dream-glow":
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]gblur=sigma={_n(6 + 14 * k)},format=gbrp[{out}g];"
            f"[{out}a]format=gbrp[{out}p];"
            f"[{out}p][{out}g]blend=all_mode=screen:all_opacity={_n(0.25 + 0.45 * k)}{en},"
            f"format=yuv420p[{out}]"
        )
    if kind == "black-white":
        return plain(f"hue=s={_n(1 - k)}{en}")
    if kind == "sepia":
        return plain(f"{SEPIA}{en}")
    if kind == "invert":
        return plain(f"negate=enable='{on}'")
    if kind == "color-cycle":
        return plain(f"hue=h='t*{round(90 + 270 * k)}'{en}")
    if kind == "blur":
        return plain(f"gblur=sigma={_n(1 + 12 * k)}{en}")
    if kind == "vignette":
        return plain(f"vignette=angle={_n(0.3 + 0.95 * k)}{en}")
    if kind == "mirror":
        return plain(f"hflip=enable='{on}'")

    def swap(filters: str) -> str:
        """Effects that redraw the whole frame: made on a copy, shown only in their time."""
        return (
            f"[{src}]split[{out}a][{out}b];[{out}b]format=yuv420p,{filters},scale={w}:{h},setsar=1,"
            f"format=yuv420p[{out}t];[{out}a][{out}t]overlay=enable='{on}'[{out}]"
        )

    u = f"(t-{_n(start)})"
    if kind == "blink":
        lid = f"if(lt(mod({u},2),0.5),sin(PI*mod({u},2)/0.5),0)*{_n(0.5 + 0.5 * k)}"
        half = str(h // 2 + 2)
        return boxes("", [
            ("black", str(w), half, "0", f"-h+H/2*{lid}"),
            ("black", str(w), half, "0", f"H-H/2*{lid}"),
        ])  # fmt: skip
    if kind == "cinematic-bars":
        bar = f"H*{_n(0.06 + 0.08 * k)}*{_ease(f'min(1,{u}/0.4)')}"  # slides in
        tall = str(h // 4)
        return boxes("", [
            ("black", str(w), tall, "0", f"-h+{bar}"),
            ("black", str(w), tall, "0", f"H-{bar}"),
        ])  # fmt: skip
    if kind == "film-grain":
        return plain(f"noise=alls={round(6 + 16 * k)}:allf=t{en}")
    if kind == "night-vision":
        return plain(
            f"hue=s=0{en},colorchannelmixer=.1:.3:.05:0:.3:.9:.2:0:.05:.2:.05{en},"
            f"noise=alls={round(12 + 20 * k)}:allf=t{en},vignette=angle=0.8{en}"
        )
    if kind == "thermal":
        return plain(f"pseudocolor=p=turbo:opacity={_n(0.4 + 0.6 * k)}{en}")
    if kind == "posterize":
        step = round(96 - 64 * k)
        q = f"floor(val/{step})*{step}+{step // 2}"
        return plain(f"lutrgb=r='{q}':g='{q}':b='{q}'{en}")
    if kind == "rgb-shake":
        px = max(3, round(w * 0.015 * (0.3 + k)))
        left = f"{on}*lt(mod(t*10,2),1)"
        right = f"{on}*gte(mod(t*10,2),1)"
        return plain(
            f"rgbashift=rh=-{px}:bh={px}:enable='{left}',rgbashift=rh={px}:bh=-{px}:enable='{right}'"
        )
    if kind == "earthquake":
        return _jitter(src, out, w, 0.05 * (0.4 + k), 0.03 + 0.04 * k, 20, 1.3, on)
    if kind == "heartbeat":
        beat = f"mod(it-{_n(start)},1)"
        pulse = (
            f"if(lt({beat},0.12),sin(PI*{beat}/0.12),"
            f"if(between({beat},0.2,0.32),0.7*sin(PI*({beat}-0.2)/0.12),0))"
        )
        return zoom(f"1+{_n(0.05 + 0.12 * k)}*{pulse}")
    if kind == "zoom-out":
        return zoom(f"1+{_n(0.15 + 0.45 * k)}*(1-{_ease(zp)})")
    if kind == "lens-flare":
        cx = f"W*(0.15+0.7*{p})"
        spot = f"exp(-(pow(X-{cx},2)+pow(Y-H*0.3,2))/(2*pow(W*0.06,2)))"
        streak = f"0.6*exp(-pow(Y-H*0.3,2)/(2*pow(H*0.02,2)))*exp(-pow(X-{cx},2)/(2*pow(W*0.4,2)))"
        glow = f"min(1,{spot}+{streak})"
        return light(f"255*{glow}", f"235*{glow}", f"190*{glow}")
    if kind == "glow-pulse":
        amount = f"{_n(0.05 + 0.15 * k)}*(0.5+0.5*sin(t*6))*{on}"
        return plain(f"eq=brightness='{amount}':saturation=1.1:eval=frame")
    if kind == "neon-edges":
        dim = "val*0.35"  # the picture darkened, so the coloured edges glow
        return (
            f"[{src}]split=3[{out}a][{out}b][{out}c];"
            f"[{out}b]format=yuv420p,edgedetect=mode=colormix:high=0.2:low=0.05,format=gbrp[{out}e];"
            f"[{out}c]format=gbrp,lutrgb=r='{dim}':g='{dim}':b='{dim}'[{out}d];"
            f"[{out}d][{out}e]blend=all_mode=screen,format=yuv420p[{out}n];"
            f"[{out}a][{out}n]overlay=enable='{on}'[{out}]"
        )
    if kind == "sketch":
        return swap("edgedetect=low=0.05:high=0.2,negate")
    if kind == "kaleidoscope":
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]crop=trunc(iw/4)*2:trunc(ih/4)*2:0:0,split[{out}q][{out}r];"
            f"[{out}r]hflip[{out}rf];[{out}q][{out}rf]hstack,split[{out}u][{out}v];"
            f"[{out}v]vflip[{out}vf];[{out}u][{out}vf]vstack,scale={w}:{h},setsar=1[{out}t];"
            f"[{out}a][{out}t]overlay=enable='{on}'[{out}]"
        )
    if kind == "split-screen":
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]scale=trunc(iw/4)*2:trunc(ih/4)*2,split=4[{out}1][{out}2][{out}3][{out}4];"
            f"[{out}1][{out}2]hstack[{out}r1];[{out}3][{out}4]hstack[{out}r2];"
            f"[{out}r1][{out}r2]vstack,scale={w}:{h},setsar=1[{out}t];"
            f"[{out}a][{out}t]overlay=enable='{on}'[{out}]"
        )
    if kind == "flip-vertical":
        return plain(f"vflip=enable='{on}'")
    if kind == "warm":
        return plain(f"colortemperature=temperature={round(6500 - 3000 * k)}{en}")
    if kind == "cool":
        return plain(f"colortemperature=temperature={round(6500 + 5000 * k)}{en}")
    if kind == "duotone":
        mix = _n(k)
        return plain(
            f"hue=s=0{en},lutrgb=r='val*(1-{mix})+{mix}*(20+val*235/255)'"
            f":g='val*(1-{mix})+{mix}*(30+val*90/255)':b='val*(1-{mix})+{mix}*(90+val*110/255)'{en}"
        )
    if kind == "black-flash":
        hit = f"{on}*gt({_random('t', 12, 91.7)},{_n(0.6 - 0.3 * k)})"
        return plain(f"drawbox=x=0:y=0:w=iw:h=ih:c=black:t=fill:enable='{hit}'")
    if kind in ("blur-in", "blur-out"):
        # a sharp and a blurred copy, mixed: in = blurry → sharp, out = sharp → blurry
        mix = _ease(f"clip((T-{_n(start)})/{_n(length)},0,1)")
        amount = f"(1-{mix})" if kind == "blur-in" else mix
        return (
            f"[{src}]split[{out}a][{out}b];[{out}b]gblur=sigma={_n(6 + 18 * k)}[{out}g];"
            f"[{out}a][{out}g]blend=all_expr='A*(1-{amount})+B*{amount}'{en}[{out}]"
        )
    if kind == "impact":
        # a fast punch in on the first beat, then it settles back
        u = f"(it-{_n(start)})"
        hit = f"if(lt({u},0.1),{u}/0.1,exp(-({u}-0.1)*5))"
        smear = f"between(t,{_n(start)},{_n(start + 0.12)})"
        blur = f",gblur=sigma={_n(2 + 4 * k)}:enable='{smear}'"
        return zoom(f"1+{_n(0.12 + 0.25 * k)}*{hit}", blur)
    if kind in ("swing", "spin"):
        if kind == "swing":
            angle = f"{_n(0.03 + 0.06 * k)}*sin((t-{_n(start)})*PI*1.8)"
            grow = 1 + 0.1 + 0.1 * k
        else:
            angle = f"2*PI*{_ease(f'clip((t-{_n(start)})/{_n(length)},0,1)')}"
            grow = math.hypot(w, h) / min(w, h) + 0.02  # the corners never show while it turns
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]scale=trunc(iw*{_n(grow)}/2)*2:trunc(ih*{_n(grow)}/2)*2,"
            f"rotate='{angle}':c=black:ow=iw:oh=ih[{out}z];"
            f"[{out}a][{out}z]overlay=x='-(w-W)/2':y='-(h-H)/2'{en}[{out}]"
        )
    if kind in PARTICLES:
        return _particles(kind, src, out, w, h, fps, k, start, end, offset, seconds, on)
    if kind == "rainbow":
        a = "(6.2832*((X+Y*0.6)/W-T*0.25))"
        return light(
            f"255*(0.5+0.5*sin({a}))", f"255*(0.5+0.5*sin({a}+2.09))",
            f"255*(0.5+0.5*sin({a}+4.19))", opacity=0.15 + 0.35 * k,
        )  # fmt: skip
    if kind == "mist":
        fog = (
            "255*clip(0.3+0.25*sin(X/W*5+T*0.4)*sin(Y/H*3-T*0.25)"
            "+0.2*sin((X+Y)/W*7-T*0.6)+0.15*(Y/H),0,1)"
        )
        return light(fog, fog, fog, opacity=0.15 + 0.35 * k)
    return plain("null")  # unknown effects are skipped, never fatal


def _jitter(
    src: str, out: str, w: int, amount: float, turn: float, speed: int, grow: float, on: str
) -> str:  # fmt: skip
    """Camera shake: a slightly bigger copy jumps to a new random spot `speed` times a
    second (and tilts a little), so the edges never show."""
    a = w * amount
    jx = f"({_random('t', speed, 12.9898)}-0.5)*2*{_n(a)}"
    jy = f"({_random('t', speed, 78.233)}-0.5)*2*{_n(a)}"
    tilt = f"({_random('t', speed, 37.719)}-0.5)*{_n(turn)}"
    return (
        f"[{src}]split[{out}a][{out}b];"
        f"[{out}b]scale=trunc(iw*{_n(grow)}/2)*2:trunc(ih*{_n(grow)}/2)*2,"
        f"rotate='{tilt}':c=black:ow=iw:oh=ih[{out}z];"
        f"[{out}a][{out}z]overlay=x='-(w-W)/2+{jx}':y='-(h-H)/2+{jy}':enable='{on}'[{out}]"
    )


# (cell, vx, vy, seed, density, radius, shape, sway) in pixels of the 1/3-size layer of
# a video 1080 pixels on its short side (scaled for other sizes); speeds are pixels per
# second. The browser preview has the same table.
PARTICLES = {
    "snow": [(26, 0, 32, 1.7, 0.72, 2.6, "dot", 6), (16, 0, 55, 9.1, 0.8, 1.5, "dot", 4)],
    "rain": [(22, -60, 520, 3.3, 0.6, 1.4, "streak", 0)],
    "bokeh": [(42, 5, -10, 5.9, 0.4, 11, "bokeh", 0)],
    "confetti": [(28, 0, 60, 7.7, 0.7, 4.2, "square", 8)],
    "sparkle": [(26, 0, 0, 2.2, 0.45, 3, "star", 0)],
}


def _particles(
    kind: str, src: str, out: str, w: int, h: int, fps: int, k: float,
    start: float, end: float, offset: float, seconds: float, on: str,
) -> str:  # fmt: skip
    """Falling / floating particles, drawn on a see-through layer only while the
    effect is on (it is the slow part), then laid over the picture."""
    lw, lh = max(2, w // 3 // 2 * 2), max(2, h // 3 // 2 * 2)
    begin = max(start, offset)
    length = min(end, offset + seconds) - begin
    if length <= 0:
        return f"[{src}]null[{out}]"
    # sizes and speeds are for a 1080-pixel short side; smaller videos look the same
    f = min(lw, lh) / 360
    alphas = [
        particle_alpha(cell * f, vx * f, vy * f, seed, density, radius * f, shape, sway * f)
        for cell, vx, vy, seed, density, radius, shape, sway in PARTICLES[kind]
    ]
    alpha = alphas[0] if len(alphas) == 1 else f"max({alphas[0]},{alphas[1]})"
    strength = {"rain": 0.45, "bokeh": 0.7}.get(kind, 0.95) * (0.5 + 0.5 * k)
    # colours per particle need the particle's random number: the same steps first
    setup = alphas[0].rsplit(";", 1)[0] + ";"
    r, g, b = {
        "confetti": [setup + particle_color(41, phase) for phase in (0, 2.1, 4.2)],
        "bokeh": ["255", f"{setup}170+70*sin(ld(2)*31)", f"{setup}90+80*sin(ld(2)*17+1)"],
        "sparkle": ["255", "245", "200"],
        "rain": ["210", "225", "255"],
    }.get(kind, ["255", "255", "255"])
    layer = (
        f"nullsrc=s={lw}x{lh}:r={fps}:d={_n(length + 1 / fps)},setpts=PTS+{_n(begin)}/TB,"
        f"format=rgba,geq=r='{r}':g='{g}':b='{b}':a='255*{_n(strength)}*({alpha})',"
        f"scale={w}:{h}[{out}p]"
    )
    darker = f"eq=brightness=-0.06:saturation=0.85:enable='{on}'," if kind == "rain" else ""
    return (
        f"{layer};[{src}]{darker}null[{out}b];"
        f"[{out}b][{out}p]overlay=eof_action=pass:format=auto:enable='{on}',format=yuv420p[{out}]"
    )


# ---------------------------------------------------------------- custom transitions


def transition_graph(name: str, seconds: float, w: int, h: int, fps: int, out: str = "mix") -> str:
    """Transitions FFmpeg's xfade can't do by itself. Inputs [s0] (old) and [s1] (new)."""
    d = _n(max(seconds, 0.04))
    frames = max(1, round(seconds * fps))
    finish = f"tpad=stop_mode=clone:stop=2,trim=end_frame={frames}"

    def zoomed(label: str, z: str) -> str:
        return (
            f"[{label}]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d=1:s={w}x{h}:fps={fps},setpts=PTS-STARTPTS,settb=1/{fps},setsar=1[{label}z]"
        )

    xfade = f"xfade=transition=fade:duration={d}:offset=0"
    if name == "flash":
        return (
            f"[s0][s1]{xfade},eq=brightness='0.95*pow(sin(PI*t/{d}),4)':eval=frame,{finish}[{out}]"
        )
    if name == "glitch":
        hit = f"gt({_random('t', 15, 12.9898)},0.35)"
        return (
            f"[s0][s1]xfade=transition=pixelize:duration={d}:offset=0,"
            f"rgbashift=rh=-{max(4, w // 90)}:bh={max(4, w // 90)}:enable='{hit}',"
            f"noise=alls=45:allf=t:enable='{hit}',{finish}[{out}]"
        )
    if name == "spin":
        return (
            f"[s0]rotate='PI*t/{d}':c=black[s0r];[s1]rotate='-PI*(1-t/{d})':c=black[s1r];"
            f"[s0r][s1r]{xfade},{finish}[{out}]"
        )
    if name == "pull-in":
        return (
            f"{zoomed('s0', f'1+1.5*it/{d}')};{zoomed('s1', f'1.4-0.4*it/{d}')};"
            f"[s0z][s1z]{xfade},{finish}[{out}]"
        )
    if name == "pull-out":
        return f"{zoomed('s1', f'2.2-1.2*it/{d}')};[s0][s1z]{xfade},{finish}[{out}]"
    if name == "zoom-blur":
        return (
            f"{zoomed('s0', f'1+0.8*it/{d}')};[s0z][s1]xfade=transition=hblur:duration={d}"
            f":offset=0,{finish}[{out}]"
        )
    return f"[s0][s1]{xfade},{finish}[{out}]"


CUSTOM_TRANSITIONS = {"flash", "glitch", "spin", "pull-in", "pull-out", "zoom-blur"}
