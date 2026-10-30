"""Word-by-word captions.

1. WORDS: we need the time of every spoken word. They come from one of:
   - "voice":      the voiceover this app generated (edge-tts reports word times)
   - "transcribe": an imported voiceover, sent to Groq's Whisper (needs GROQ_API_KEY)
   - "script":     the scene texts, spread over each scene (an estimate, works offline)
   They are saved in captions/words.json and can be edited line by line.
2. STYLE: a caption style decides font, colours, position and animation.
3. ASS FILE: the words + style become an .ass subtitle file, which FFmpeg's libass
   draws onto the video while rendering (no extra encoding pass).
"""

import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel

from studio.caption_styles import (  # noqa: F401  (re-exported for older imports)
    CAPTION_STYLES,
    HINDI_FONT,
    STYLES_BY_NAME,
    URDU_FONT,
    CaptionStyle,
)
from studio.fonts import ass_size
from studio.models import AspectRatio, CaptionLook, CaptionSettings, Project
from studio.net import USER_AGENT
from studio.projects import ProjectStore
from studio.voice import Word

Source = Literal["auto", "voice", "transcribe", "script"]

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3-turbo"


class CaptionError(Exception):
    pass


# ---------------------------------------------------------------- words


def words_path(store: ProjectStore, slug: str) -> Path:
    return store.folder(slug) / "captions" / "words.json"


def load_words(store: ProjectStore, slug: str) -> list[Word]:
    path = words_path(store, slug)
    if not path.is_file():
        return []
    return [Word(**w) for w in json.loads(path.read_text(encoding="utf-8"))]


def save_words(store: ProjectStore, slug: str, words: list[Word]) -> None:
    path = words_path(store, slug)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = [w.model_dump(exclude_none=True) for w in words]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    (path.parent / "captions.srt").write_text(build_srt(words), encoding="utf-8")


def words_from_voice(store: ProjectStore, project: Project) -> list[Word]:
    """Word times recorded when this app generated the voiceover."""
    path = store.folder(project.slug) / "audio" / "words.json"
    if project.audio != "audio/voice.mp3" or not path.is_file():
        raise CaptionError("This project's voiceover wasn't generated here; use 'transcribe'")
    return [
        Word(text=w["text"], start=w["start"], end=w["end"])
        for w in json.loads(path.read_text(encoding="utf-8"))
    ]


def words_from_script(project: Project) -> list[Word]:
    """Estimate word times from each scene's narration (no internet needed).

    Each scene's words are spread across the scene; longer words get more time
    and punctuation adds a small pause. Good enough when the voice reads the text.
    """
    if not project.audio_duration:
        raise CaptionError("Add a voiceover first")
    if not any(scene.text.strip() for scene in project.scenes):
        raise CaptionError("The scenes have no narration text to turn into captions")

    ends = [s.start for s in project.scenes[1:]] + [project.audio_duration]
    words: list[Word] = []
    for scene, end in zip(project.scenes, ends, strict=True):
        tokens = scene.text.split()
        if not tokens:
            continue
        weights = [len(t) + 2 + (3 if t[-1] in ".,!?;:،۔" else 0) for t in tokens]
        span = (end - scene.start) * 0.95  # leave a short gap before the next scene
        time = scene.start
        for token, weight in zip(tokens, weights, strict=True):
            length = span * weight / sum(weights)
            words.append(Word(text=token, start=round(time, 3), end=round(time + length, 3)))
            time += length
    return words


def words_from_groq(audio: Path, api_key: str, language: str | None = None) -> list[Word]:
    """Send the voiceover to Groq's Whisper and get every word's time back."""
    if not api_key:
        raise CaptionError("Add GROQ_API_KEY to your .env file to transcribe voiceovers")
    # A small mono MP3 uploads fast and stays under Groq's file size limit
    with tempfile.TemporaryDirectory() as tmp:
        small = Path(tmp) / "voice.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "16000",
             "-b:a", "48k", str(small)],
            check=True,
        )  # fmt: skip
        data = {
            "model": GROQ_MODEL,
            "response_format": "verbose_json",
            "timestamp_granularities[]": "word",
        }
        if language:
            data["language"] = language
        with open(small, "rb") as f:
            try:
                response = httpx.post(
                    GROQ_URL,
                    headers={"Authorization": f"Bearer {api_key}", "User-Agent": USER_AGENT},
                    data=data,
                    files={"file": ("voice.mp3", f, "audio/mpeg")},
                    timeout=180,
                )
            except httpx.HTTPError as err:
                raise CaptionError(f"Couldn't reach Groq: {err}") from None
    if response.status_code != 200:
        raise CaptionError(f"Groq said {response.status_code}: {response.text[:300]}")
    words = response.json().get("words") or []
    if not words:
        raise CaptionError("Groq found no words in the voiceover")
    return [
        Word(text=w["word"].strip(), start=round(w["start"], 3), end=round(w["end"], 3))
        for w in words
        if w["word"].strip()
    ]


# ---------------------------------------------------------------- lines


class Line(BaseModel):
    start: float
    end: float
    text: str


def group_words(
    words: list[Word], max_words: int = 6, pause: float = 0.6, max_chars: int | None = None
) -> list[list[Word]]:
    """Split words into caption lines: at most max_words (and max_chars letters), and
    break after a sentence ends or the speaker pauses."""
    groups: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        length = sum(len(w.text) + 1 for w in current) + len(word.text)
        if current and (
            len(current) >= max_words
            or (max_chars and length > max_chars)
            or word.start - current[-1].end > pause
            or current[-1].text[-1] in ".!?۔"
        ):
            groups.append(current)
            current = []
        current.append(word)
    if current:
        groups.append(current)
    return groups


def words_to_lines(words: list[Word]) -> list[Line]:
    """Lines for editing on the page (up to 8 words each)."""
    return [
        Line(start=g[0].start, end=g[-1].end, text=" ".join(w.text for w in g))
        for g in group_words(words, max_words=8)
    ]


def lines_to_words(lines: list[Line], old_words: list[Word]) -> list[Word]:
    """Turn edited lines back into timed words. Unchanged lines keep their exact word
    times; edited lines spread their words across the line's time span."""
    old_by_line = {(round(g[0].start, 3), " ".join(w.text for w in g)): g
                   for g in group_words(old_words, max_words=8)}  # fmt: skip
    words: list[Word] = []
    for line in lines:
        tokens = line.text.split()
        if not tokens:
            continue  # an emptied line removes its caption
        kept = old_by_line.get((round(line.start, 3), " ".join(tokens)))
        if kept:
            words += kept
            continue
        # an edited caption keeps the look it had (from the caption editor)
        before = [w for w in old_words if line.start - 0.01 <= w.start < line.end]
        look = before[0].look if before else None
        weights = [len(t) + 2 for t in tokens]
        time = line.start
        span = max(line.end - line.start, 0.1 * len(tokens))
        for token, weight in zip(tokens, weights, strict=True):
            length = span * weight / sum(weights)
            start, end = round(time, 3), round(time + length, 3)
            words.append(Word(text=token, start=start, end=end, look=look))
            time += length
    return sorted(words, key=lambda w: w.start)


# ---------------------------------------------------------------- ASS / SRT


def _ass_color(hex_color: str) -> str:
    """'#RRGGBB' or '#RRGGBBAA' → ASS '&HAABBGGRR' (ASS stores colours backwards)."""
    value = hex_color.lstrip("#")
    r, g, b = value[0:2], value[2:4], value[4:6]
    alpha = value[6:8] if len(value) == 8 else "00"
    return f"&H{alpha}{b}{g}{r}".upper()


def _ass_time(seconds: float) -> str:
    cs = max(0, round(seconds * 100))
    h, rest = divmod(cs, 360000)
    m, rest = divmod(rest, 6000)
    s, cs = divmod(rest, 100)
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _clean(text: str, upper: bool) -> str:
    text = text.replace("\\", "").replace("{", "(").replace("}", ")")
    return text.upper() if upper and not _NON_LATIN.search(text) else text


_NON_LATIN = re.compile(r"[؀-ۿݐ-ݿऀ-ॿ]")
_URDU = re.compile(r"[؀-ۿݐ-ݿ]")
_HINDI = re.compile(r"[ऀ-ॿ]")
_SMALL_WORDS = {
    "about", "after", "again", "against", "because", "before", "between", "could", "every",
    "having", "other", "should", "their", "there", "these", "those", "through", "under",
    "until", "where", "which", "while", "would", "yourself", "themselves", "something",
}  # fmt: skip


def is_important(word: str) -> bool:
    """A word worth colouring: a number, or a long word that isn't a filler word."""
    bare = re.sub(r"[^\w]", "", word.lower())
    if any(ch.isdigit() for ch in bare):
        return True
    return len(bare) >= 7 and bare not in _SMALL_WORDS


def key_word_of(group: list[Word]) -> Word | None:
    """The one word in a caption worth colouring: a number first, else the longest."""
    important = [w for w in group if is_important(w.text)]
    if not important:
        return None
    numbers = [w for w in important if any(ch.isdigit() for ch in w.text)]
    return numbers[0] if numbers else max(important, key=lambda w: len(w.text))


def glow_layer(text: str, color: str, scale: float) -> str:
    """A soft coloured halo drawn under `text` (its own subtitle event, one layer down).

    libass's \\blur also softens the letters' own edges (and the letters themselves
    when there's no outline), which made glowing captions blurry. So the glow is a
    separate copy: letters invisible, a thick outline in the glow colour, blurred,
    while the real letters on top stay sharp, as in the editor's preview. Its tags
    close every override block, so word colours or resets inside can't undo it.
    """
    tags = (
        f"\\1a&HFF&\\3c{_ass_color(color)}\\3a&H30&\\bord{max(2, round(4 * scale))}"
        f"\\shad0\\blur{max(2, round(9 * scale))}"
    )
    if not text.startswith("{"):
        text = "{}" + text
    return re.sub(r"\}", tags.replace("\\", "\\\\") + "}", text)


def merge_look(style: CaptionStyle, look: CaptionLook | None) -> CaptionStyle:
    """A style with your changes on top (only the values you changed)."""
    if not look:
        return style
    changes = {k: v for k, v in look.changes().items() if k in CaptionStyle.model_fields}
    return style.model_copy(update=changes) if changes else style


def _colors(s: CaptionStyle) -> tuple[str, str]:
    # Karaoke paints "primary" over "secondary" as each word is spoken
    text, highlight = _ass_color(s.color), _ass_color(s.highlight)
    return (highlight, text) if s.animation == "karaoke" else (text, highlight)


def _loop_tags(kind: str | None, ms: int) -> str:
    """A movement that repeats for the whole time the caption is on screen."""
    if kind not in ("pulse", "wobble") or ms < 400:
        return ""
    step = 600 if kind == "pulse" else 400
    out = []
    for k in range(min(30, ms // step)):
        a, mid, b = k * step, k * step + step // 2, (k + 1) * step
        if kind == "pulse":
            out.append(f"\\t({a},{mid},\\fscx106\\fscy106)\\t({mid},{b},\\fscx100\\fscy100)")
        else:
            out.append(f"\\t({a},{mid},\\frz3)\\t({mid},{b},\\frz-3)")
    return "".join(out)


def build_ass(
    words: list[Word],
    style: CaptionStyle,
    width: int,
    height: int,
    aspect: AspectRatio,
    settings: CaptionSettings | None = None,
) -> str:
    """The .ass subtitle file for these words in this style and video size.

    Looks are layered: the style, then your changes for all captions
    (settings.custom), then a single caption's changes (its first word's `look`),
    then single words (`word_look`).
    """
    settings = settings or CaptionSettings()
    custom = settings.custom
    style = merge_look(style, custom)
    position = custom.position or settings.position or style.position
    upper = next(
        v for v in (custom.uppercase, settings.uppercase, style.uppercase) if v is not None
    )
    default_words = {"16:9": 6, "9:16": 3, "1:1": 4}[aspect]
    max_words = settings.max_words or style.max_words or default_words
    max_chars = style.max_chars or {"16:9": 36, "9:16": 20, "1:1": 26}[aspect]
    if max_words == 1:
        max_chars = None

    # Phones show Shorts small, so vertical (and square) captions are drawn bigger
    scale = min(width, height) / 1080 * {"16:9": 1.2, "9:16": 1.35, "1:1": 1.2}[aspect]
    size = round(style.size * scale)
    alignment = {"bottom": 2, "middle": 5, "top": 8}[position]
    # Keep Shorts captions above the like/comment buttons
    bottom = 0.22 if aspect == "9:16" else 0.08
    margin_v = (
        0 if position == "middle" else round(height * (bottom if position == "bottom" else 0.08))
    )
    margin_h = round(width * 0.06)

    if style.box:
        border_style, outline_c = 3, _ass_color(style.box_color)
        back_c = outline_c
    else:
        border_style, outline_c, back_c = 1, _ass_color(style.outline_color), "&H80000000"
    primary, secondary = _colors(style)

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, \
Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, \
Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{style.font},{ass_size(size, style.font)},{primary},{secondary},{outline_c},{back_c},\
{-1 if style.bold else 0},{-1 if style.italic else 0},0,0,100,100,{style.spacing * scale:.1f},0,\
{border_style},{style.outline * scale:.1f},{style.shadow * scale:.1f},{alignment},{margin_h},\
{margin_h},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    def group_tags(gs: CaptionStyle) -> str:
        """Tags that turn the Cap style into this caption's own look."""
        t = []
        if gs.font != style.font:
            t.append(f"\\fn{gs.font}")
        if gs.size != style.size or gs.font != style.font:
            t.append(f"\\fs{ass_size(gs.size * scale, gs.font)}")
        if gs.bold != style.bold:
            t.append(f"\\b{int(gs.bold)}")
        if gs.italic != style.italic:
            t.append(f"\\i{int(gs.italic)}")
        if gs.spacing != style.spacing:
            t.append(f"\\fsp{gs.spacing * scale:.1f}")
        if _colors(gs) != (primary, secondary):
            p, s2 = _colors(gs)
            t.append(f"\\1c{p}\\2c{s2}")
        edge = gs.box_color if style.box else gs.outline_color
        if _ass_color(edge) != outline_c:
            t.append(f"\\3c{_ass_color(edge)}")
        if gs.outline != style.outline:
            t.append(f"\\bord{gs.outline * scale:.1f}")
        if gs.shadow != style.shadow:
            t.append(f"\\shad{gs.shadow * scale:.1f}")
        return "".join(t)

    # small → a bit too big → normal, fading in
    pop = (
        "\\fscx55\\fscy55\\alpha&HFF&\\t(0,70,\\alpha&H00&)"
        "\\t(0,90,\\fscx115\\fscy115)\\t(90,170,\\fscx100\\fscy100)"
    )
    jump = "\\t(0,90,\\fscx115\\fscy115)\\t(90,180,\\fscx100\\fscy100)"
    tilt = "\\frz-9\\t(0,150,\\frz0)"
    rise = round(height * 0.035)
    events = []
    groups = group_words(words, max_words=max_words, max_chars=max_chars)

    def render_group(n: int, group: list[Word]) -> None:
        """The subtitle events of one caption."""
        look = group[0].look
        gs = merge_look(style, look)  # this caption's look
        extra = {**custom.changes(), **(look.changes() if look else {})}
        a_in, a_out, a_loop = extra.get("anim_in"), extra.get("anim_out"), extra.get("anim_loop")
        free = extra.get("pos_x") is not None and extra.get("pos_y") is not None
        if free:  # dragged somewhere on the video
            ax, ay = round(extra["pos_x"] * width), round(extra["pos_y"] * height)
        else:
            g_position = (look.position if look and look.position else None) or position
            ay = {"bottom": height - margin_v, "middle": height // 2, "top": margin_v}[g_position]
            ax = width // 2
            if g_position != position:  # this caption sits somewhere else than the others
                free = True
                ay = {"bottom": height - margin_v - size // 2, "middle": height // 2,
                      "top": margin_v + size // 2}[g_position]  # fmt: skip

        base = group_tags(gs)
        reset = "{\\r" + base + "}"
        pill = round(gs.size * 0.16 * scale)
        highlight = _ass_color(gs.highlight)
        accent = _ass_color(gs.accent) if gs.accent else None
        if gs.word_box:
            spoken = (
                f"\\3c{_ass_color(gs.word_box_color)}\\bord{pill}\\shad0\\blur0"
                f"\\1c{_ass_color(gs.word_box_text)}"
            )
        elif gs.glow:
            spoken = "\\1c&H00FFFFFF&"  # white letters: the glow layer underneath colours them
        else:
            spoken = f"\\1c{highlight}"

        def word_tags(w: Word, with_color: bool = True) -> str:
            wl = w.word_look
            if not wl:
                return ""
            t = []
            color = wl.color
            factor = wl.size or 1.0
            if wl.emphasis:
                color = color or gs.accent or gs.highlight
                factor = max(factor, 1.25)
            if color and with_color:
                t.append(f"\\1c{_ass_color(color)}")
            if factor != 1 or wl.font:  # (each font needs its own size: see fonts.py)
                t.append(f"\\fs{ass_size(gs.size * scale * factor, wl.font or gs.font)}")
            if wl.bold or wl.emphasis:
                t.append("\\b1")
            if wl.italic:
                t.append("\\i1")
            if wl.font:
                t.append(f"\\fn{wl.font}")
            return "".join(t)

        def add(start: float, end: float, text: str, first: bool, last: bool,
                fade: tuple[int, int] = (0, 0), move: bool = False) -> None:  # fmt: skip
            if end <= start:
                return
            ms = round((end - start) * 1000)
            tags = base
            fi, fo = fade
            if first and a_in == "fade":
                fi = max(fi, 220)
            if last and a_out == "fade":
                fo = max(fo, 220)
            if fi or fo:
                tags += f"\\fad({fi},{fo})"
            if first and a_in == "pop":
                tags += (
                    "\\fscx60\\fscy60\\t(0,120,\\fscx108\\fscy108)\\t(120,200,\\fscx100\\fscy100)"
                )
            if first and a_in == "zoom":
                tags += "\\fscx140\\fscy140\\alpha&HFF&"
                tags += "\\t(0,220,\\fscx100\\fscy100\\alpha&H00&)"
            if last and a_out == "pop":
                tags += f"\\t({max(0, ms - 150)},{ms},\\fscx0\\fscy0)"
            if last and a_out == "zoom":
                tags += f"\\t({max(0, ms - 200)},{ms},\\fscx140\\fscy140\\alpha&HFF&)"
            tags += _loop_tags(a_loop, ms)
            an = "\\an5" if free else ""
            if move or (first and a_in == "slide-up"):
                tags += f"{an}\\move({ax},{ay + rise},{ax},{ay},0,220)"
            elif last and a_out == "slide-down":
                tags += f"{an}\\move({ax},{ay},{ax},{ay + rise},{max(0, ms - 220)},{ms})"
            elif free:
                tags += f"\\an5\\pos({ax},{ay})"
            prefix = "{" + tags + "}" if tags else ""
            when = f"{_ass_time(start)},{_ass_time(end)}"
            if gs.glow:  # the glow on its own layer under the sharp letters
                glow = glow_layer(prefix + text, gs.highlight, scale)
                events.append(f"Dialogue: 0,{when},Cap,,0,0,0,,{glow}")
            events.append(f"Dialogue: 1,{when},Cap,,0,0,0,,{prefix}{text}")

        cased = upper if not (look and look.uppercase is not None) else look.uppercase
        tokens = [_clean(w.text, cased) for w in group]
        key_word = key_word_of(group)  # at most one emphasised word per caption

        def calm(i: int) -> str:
            """A word that isn't being spoken right now (maybe in a special colour)."""
            w = group[i]
            own = word_tags(w)
            if own:
                return f"{{{own}}}{tokens[i]}{reset}"
            if accent and w is key_word:
                return f"{{\\1c{accent}}}{tokens[i]}{reset}"
            return tokens[i]

        line = " ".join(w.text for w in group)
        font = URDU_FONT if _URDU.search(line) else HINDI_FONT if _HINDI.search(line) else None
        lead = f"{{\\fn{font}\\fs{ass_size(gs.size * scale, font)}}}" if font else ""
        # Show the caption until the next one starts (with a short hold after the last word)
        next_start = groups[n + 1][0].start if n + 1 < len(groups) else group[-1].end + 0.6
        line_end = min(group[-1].end + 0.4, next_start)
        # each word "owns" the time until the next word starts
        word_ends = [w.start for w in group[1:]] + [line_end]
        last_i = len(group) - 1

        anim = gs.animation
        if anim == "karaoke":
            parts = []
            for i, w in enumerate(group):
                own = word_tags(w, with_color=False)
                lead_tags = f"\\kf{max(1, round((word_ends[i] - w.start) * 100))}{own}"
                parts.append(f"{{{lead_tags}}}{tokens[i]}" + (reset if own else ""))
            add(group[0].start, line_end, lead + " ".join(parts), True, True)
        elif anim in ("highlight", "bounce", "wobble"):
            move = {"bounce": jump, "wobble": tilt}.get(anim, "")
            # a pill needs a little room so it doesn't touch the next word
            pad = "\\h" if gs.word_box else ""
            for i, w in enumerate(group):
                own = word_tags(w, with_color=False)
                shown = [
                    f"{pad}{{{spoken}{move}{own}}}{t}{reset}{pad}" if j == i else calm(j)
                    for j, t in enumerate(tokens)
                ]
                add(w.start, word_ends[i], lead + " ".join(shown), i == 0, i == last_i)
        elif anim == "pop":
            # words appear one by one; the newest one pops in
            for i, w in enumerate(group):
                shown = [calm(j) for j in range(i)]
                newest = word_tags(w) or (f"\\1c{accent}" if accent and w is key_word else "")
                shown.append(f"{{{pop}{newest}}}{tokens[i]}{reset}")
                add(w.start, word_ends[i], lead + " ".join(shown), i == 0, i == last_i)
        elif anim == "word":
            for i, w in enumerate(group):
                add(w.start, word_ends[i], lead + calm(i), i == 0, i == last_i)
        elif anim == "typewriter":
            for i, w in enumerate(group):
                shown = " ".join(calm(j) for j in range(i + 1))
                add(w.start, word_ends[i], lead + shown, i == 0, i == last_i)
        elif anim == "fade":
            text = " ".join(calm(j) for j in range(len(tokens)))
            add(group[0].start, line_end, lead + text, True, True, fade=(150, 100))
        elif anim == "slide":
            text = " ".join(calm(j) for j in range(len(tokens)))
            if not free:
                free = True  # \\move needs the caption's centre
                ay -= size // 2 if (look and look.position or position) == "bottom" else 0
            add(group[0].start, line_end, lead + text, True, True, fade=(160, 90), move=True)
        else:  # static
            text = " ".join(calm(j) for j in range(len(tokens)))
            add(group[0].start, line_end, lead + text, True, True)

    for n, group in enumerate(groups):
        render_group(n, group)

    return header + "\n".join(events) + "\n"


def caption_file(
    project: Project,
    folder: Path,
    aspect: AspectRatio,
    width: int,
    height: int,
    words: list[Word] | None = None,
) -> str:
    """The .ass captions for rendering this project at this size."""
    if words is None:
        path = folder / "captions" / "words.json"
        words = [Word(**w) for w in json.loads(path.read_text(encoding="utf-8"))]
    style = STYLES_BY_NAME.get(project.captions.style, CAPTION_STYLES[0])
    return build_ass(words, style, width, height, aspect, project.captions)


def build_srt(words: list[Word]) -> str:
    """Plain .srt subtitles (for uploading to YouTube as a separate file)."""

    def stamp(seconds: float) -> str:
        ms = max(0, round(seconds * 1000))
        h, rest = divmod(ms, 3_600_000)
        m, rest = divmod(rest, 60_000)
        s, ms = divmod(rest, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    blocks = []
    for n, group in enumerate(group_words(words, max_words=8), start=1):
        text = " ".join(w.text for w in group)
        blocks.append(f"{n}\n{stamp(group[0].start)} --> {stamp(group[-1].end)}\n{text}\n")
    return "\n".join(blocks)


# ---------------------------------------------------------------- making captions


def generate_words(
    store: ProjectStore,
    slug: str,
    source: Source = "auto",
    groq_key: str = "",
    language: str | None = None,
) -> tuple[list[Word], str]:
    """Create the project's caption words. Returns the words and the source used."""
    project = store.load(slug)
    if not project.audio:
        raise CaptionError("Add a voiceover first")
    if source == "auto":
        voice_words = store.folder(slug) / "audio" / "words.json"
        if project.audio == "audio/voice.mp3" and voice_words.is_file():
            source = "voice"
        elif groq_key:
            source = "transcribe"
        else:
            source = "script"

    if source == "voice":
        words = words_from_voice(store, project)
    elif source == "transcribe":
        words = words_from_groq(store.folder(slug) / project.audio, groq_key, language)
    else:
        words = words_from_script(project)
    if source != "script" and project.voice_start:
        # the voiceover was moved later on the timeline: its words move with it
        words = [
            w.model_copy(update={"start": round(w.start + project.voice_start, 3),
                                 "end": round(w.end + project.voice_start, 3)})
            for w in words
        ]  # fmt: skip
    save_words(store, slug, words)
    return words, source


def remove_words(store: ProjectStore, slug: str) -> None:
    folder = store.folder(slug) / "captions"
    if folder.exists():
        shutil.rmtree(folder)
