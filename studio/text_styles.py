"""Text templates (titles, lower-thirds, labels) and how text is drawn.

Text is drawn by the same subtitle engine as the captions (libass), so it gets the same
fonts, outlines, glow, boxes and in / out / loop animations. Every text gets its own
subtitle style, so one can have a box and the next can glow.
"""

from studio.caption_styles import CaptionStyle
from studio.captions import _ass_color, _ass_time, _loop_tags, glow_layer, merge_look
from studio.fonts import ass_size
from studio.models import AspectRatio, TextClip


def _t(name, description, category, extras=None, **look) -> tuple[CaptionStyle, dict]:
    style = CaptionStyle(name=name, description=description, category="Clean",
                         animation="static", position="middle", **look)  # fmt: skip
    return style, {"category": category, **(extras or {})}


_TEMPLATES = [
    _t("title", "Big bold title", "Titles", {"anim_in": "pop", "anim_out": "fade"},
       font="Anton", size=130, uppercase=True, outline=6, shadow=4),
    _t("title-outline", "Clean title with a thick outline", "Titles", {"anim_in": "zoom"},
       font="Archivo Black", size=110, outline=9, outline_color="#111111"),
    _t("neon-title", "Glowing neon title", "Titles", {"anim_in": "fade", "anim_loop": "pulse"},
       font="Poppins Black", size=110, color="#FFE6F4", highlight="#FF3FB0",
       outline_color="#FF3FB0", glow=True, outline=3, shadow=0),
    _t("cinematic", "Wide cinematic letters", "Titles", {"anim_in": "fade", "anim_out": "fade"},
       font="Bebas Neue", size=120, uppercase=True, spacing=12, outline=1.5, shadow=4),
    _t("comic", "Comic-book pop", "Titles", {"anim_in": "pop"},
       font="Bangers", size=120, color="#FFE14D", outline_color="#FF3FA4", outline=8, spacing=3),
    _t("subtitle", "Simple text", "Text", {"anim_in": "fade", "anim_out": "fade"},
       font="Poppins", size=64, outline=4, shadow=2),
    _t("quote", "Elegant quote", "Text", {"anim_in": "slide-up", "anim_out": "fade"},
       font="Playfair Display", italic=True, size=72, outline=2, shadow=3),
    _t("handwritten", "Hand-written marker", "Text", {"anim_in": "fade"},
       font="Permanent Marker", size=80, outline=4),
    _t("lower-third", "Name and title bar, bottom left", "Labels",
       {"anim_in": "slide-up", "anim_out": "fade", "pos_x": 0.3, "pos_y": 0.82},
       font="Poppins", bold=True, size=56, box=True, box_color="#0F172ADD", outline=16, shadow=0),
    _t("label", "Black text on a yellow label", "Labels", {"anim_in": "pop"},
       font="Poppins Black", size=60, color="#111111", box=True, box_color="#FFD400",
       outline=14, shadow=0),
    _t("headline-box", "White on a red news box", "Labels", {"anim_in": "slide-up"},
       font="Archivo Black", size=66, uppercase=True, box=True, box_color="#E11D48",
       outline=16, shadow=0),
    _t("gaming", "Gaming style, cyan glow", "Titles", {"anim_in": "zoom", "anim_loop": "wobble"},
       font="Kanit Black", size=110, uppercase=True, highlight="#2BE4FF", glow=True,
       outline_color="#0E4D64", outline=3),
]  # fmt: skip
TEXT_STYLES = [style for style, _ in _TEMPLATES]
TEXT_EXTRAS = {style.name: extras for style, extras in _TEMPLATES}
TEXT_STYLES_BY_NAME = {s.name: s for s in TEXT_STYLES}


def text_look(clip: TextClip) -> tuple[CaptionStyle, dict]:
    """The template with the clip's changes: (style, extras: position and animations)."""
    base = TEXT_STYLES_BY_NAME.get(clip.template, TEXT_STYLES[0])
    extras = {
        "pos_x": 0.5,
        "pos_y": 0.45,
        "anim_in": "none",
        "anim_out": "none",
        "anim_loop": "none",
    }
    extras |= {k: v for k, v in TEXT_EXTRAS.get(base.name, {}).items() if k != "category"}
    changes = clip.look.changes()
    extras |= {k: v for k, v in changes.items() if k in extras}
    return merge_look(base, clip.look), extras


def _escape(text: str, upper: bool) -> str:
    text = text.replace("{", "(").replace("}", ")").replace("\\", "/")
    text = text.upper() if upper else text
    return text.replace("\r", "").replace("\n", "\\N")


def text_parts(
    texts: list[TextClip], width: int, height: int, aspect: AspectRatio
) -> tuple[list[str], list[str]]:
    """ASS style lines and event lines for the texts (drawn above the captions)."""
    scale = min(width, height) / 1080 * {"16:9": 1.2, "9:16": 1.35, "1:1": 1.2}[aspect]
    styles, events = [], []
    for n, clip in enumerate(sorted(texts, key=lambda c: (c.lane, c.start))):
        s, x = text_look(clip)
        name = f"Txt{n}"
        if s.box:
            border, edge, back = 3, _ass_color(s.box_color), _ass_color(s.box_color)
        else:
            border, edge, back = 1, _ass_color(s.outline_color), "&H80000000"
        styles.append(
            f"Style: {name},{s.font},{ass_size(s.size * scale, s.font)},{_ass_color(s.color)},"
            f"{_ass_color(s.highlight)},{edge},{back},{-1 if s.bold else 0},"
            f"{-1 if s.italic else 0},0,0,100,100,{s.spacing * scale:.1f},0,{border},"
            f"{s.outline * scale:.1f},{s.shadow * scale:.1f},5,0,0,0,1"
        )
        ms = round(clip.duration * 1000)
        ax, ay = round(x["pos_x"] * width), round(x["pos_y"] * height)
        rise = round(height * 0.04)
        tags = "\\an5"
        fade_in = 250 if x["anim_in"] == "fade" else 0
        fade_out = 250 if x["anim_out"] == "fade" else 0
        if fade_in or fade_out:
            tags += f"\\fad({fade_in},{fade_out})"
        if x["anim_in"] == "pop":
            tags += "\\fscx50\\fscy50\\t(0,140,\\fscx110\\fscy110)\\t(140,240,\\fscx100\\fscy100)"
        if x["anim_in"] == "zoom":
            tags += "\\fscx160\\fscy160\\alpha&HFF&\\t(0,300,\\fscx100\\fscy100\\alpha&H00&)"
        if x["anim_out"] == "pop":
            tags += f"\\t({max(0, ms - 180)},{ms},\\fscx0\\fscy0)"
        if x["anim_out"] == "zoom":
            tags += f"\\t({max(0, ms - 250)},{ms},\\fscx160\\fscy160\\alpha&HFF&)"
        tags += _loop_tags(x["anim_loop"], ms)
        if x["anim_in"] == "slide-up":
            tags += f"\\move({ax},{ay + rise},{ax},{ay},0,280)\\fad(200,{fade_out})"
        elif x["anim_out"] == "slide-down":
            tags += f"\\move({ax},{ay},{ax},{ay + rise},{max(0, ms - 280)},{ms})"
        else:
            tags += f"\\pos({ax},{ay})"
        start, end = _ass_time(clip.start), _ass_time(clip.start + clip.duration)
        text = _escape(clip.text, s.uppercase)
        line = f"{{{tags}}}{text}"
        if s.glow:  # a soft halo under the sharp letters (see captions.glow_layer)
            events.append(
                f"Dialogue: 2,{start},{end},{name},,0,0,0,,{glow_layer(line, s.highlight, scale)}"
            )
        # titles go above the captions (layers 0-1)
        events.append(f"Dialogue: 3,{start},{end},{name},,0,0,0,,{line}")
    return styles, events


def with_texts(
    ass: str, texts: list[TextClip], width: int, height: int, aspect: AspectRatio
) -> str:
    """Add the texts to a subtitle file made by captions.build_ass."""
    if not texts:
        return ass
    styles, events = text_parts(texts, width, height, aspect)
    head, _, tail = ass.partition("\n\n[Events]")
    return (
        head
        + "\n"
        + "\n".join(styles)
        + "\n\n[Events]"
        + tail.rstrip("\n")
        + "\n"
        + "\n".join(events)
        + "\n"
    )
