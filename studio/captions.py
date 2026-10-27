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
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel

from studio.models import AspectRatio, CaptionSettings, Position, Project
from studio.projects import ProjectStore
from studio.voice import Word

Animation = Literal["karaoke", "highlight", "pop", "word", "typewriter", "fade", "bounce", "static"]
Source = Literal["auto", "voice", "transcribe", "script"]

GROQ_URL = "https://api.groq.com/openai/v1/audio/transcriptions"
GROQ_MODEL = "whisper-large-v3-turbo"


class CaptionError(Exception):
    pass


# ---------------------------------------------------------------- styles


class CaptionStyle(BaseModel):
    name: str
    description: str
    animation: Animation
    font: str = "Arial"
    size: int = 64  # at 1080 pixels; scaled for other sizes
    bold: bool = True
    italic: bool = False
    color: str = "#FFFFFF"  # text
    highlight: str = "#FFD400"  # the word being spoken
    outline_color: str = "#000000"
    outline: float = 4
    shadow: float = 1
    box: bool = False  # solid box behind the text instead of an outline
    box_color: str = "#00000060"  # last two digits = transparency (00 solid … FF invisible)
    position: Position = "bottom"
    uppercase: bool = False
    max_words: int | None = None  # words per caption; None = depends on video shape


def _s(name, description, animation, **kw) -> CaptionStyle:
    return CaptionStyle(name=name, description=description, animation=animation, **kw)


CAPTION_STYLES = [
    # karaoke: the words fill with colour as they are spoken
    _s("karaoke-yellow", "Words fill yellow as they're spoken", "karaoke"),
    _s("karaoke-green", "Green karaoke fill", "karaoke", highlight="#39FF6A"),
    _s("karaoke-cyan", "Cyan karaoke fill", "karaoke", highlight="#2BE4FF"),
    _s("karaoke-pink", "Pink karaoke fill", "karaoke", highlight="#FF4FB8"),
    _s("karaoke-box", "Karaoke on a dark box", "karaoke", box=True, outline=14, shadow=0),
    # highlight: the current word changes colour
    _s("highlight-yellow", "Current word turns yellow", "highlight"),
    _s("highlight-green", "Current word turns green", "highlight", highlight="#39FF6A"),
    _s("highlight-red", "Current word turns red", "highlight", highlight="#FF3B3B"),
    _s("highlight-purple", "Current word turns purple", "highlight", highlight="#B26BFF"),
    _s("highlight-box", "Highlight on a dark box", "highlight", box=True, outline=14, shadow=0),
    _s("highlight-white-box", "Black text on a white box", "highlight", color="#111111",
       highlight="#E0201B", box=True, box_color="#FFFFFF00", outline=14, shadow=0),
    # pop: one word at a time, popping in
    _s("pop-white", "One word at a time, pops in", "pop", size=100, max_words=1),
    _s("pop-yellow", "Yellow pop words", "pop", size=100, color="#FFD400", max_words=1),
    _s("viral-bold", "Big bold uppercase, YouTube-Shorts style", "pop", font="Arial Black",
       size=124, uppercase=True, outline=8, shadow=3, max_words=1, position="middle"),
    _s("viral-two-words", "Bold uppercase, two words at a time", "highlight", font="Arial Black",
       size=108, uppercase=True, outline=8, shadow=3, max_words=2, position="middle"),
    # bounce: current word jumps
    _s("bounce-yellow", "Current word bounces, yellow", "bounce"),
    _s("bounce-white", "Current word bounces, white", "bounce", highlight="#FFFFFF"),
    # one word / typewriter
    _s("word-by-word", "Single words, no animation", "word", size=80, max_words=1),
    _s("typewriter", "Words appear one after another", "typewriter"),
    _s("typewriter-mono", "Typewriter in a typewriter font", "typewriter", font="Courier New",
       bold=False),
    # calm, full-line styles
    _s("classic", "Plain white subtitles", "static", bold=False, outline=3),
    _s("classic-fade", "White subtitles that fade in", "fade", bold=False, outline=3),
    _s("netflix", "Clean, soft shadow", "static", font="Arial", bold=False, outline=1.5,
       shadow=2, size=58),
    _s("documentary-serif", "Elegant serif font", "fade", font="Georgia", bold=False,
       outline=2, shadow=2),
    _s("boxed-black", "White text on a black box", "static", box=True, outline=14, shadow=0),
    _s("boxed-white", "Black text on a white box", "static", color="#111111", box=True,
       box_color="#FFFFFF00", outline=14, shadow=0),
    _s("two-line", "Up to two lines, bottom", "static", max_words=12, size=56),
    _s("top-minimal", "Small captions at the top", "fade", position="top", size=52,
       bold=False, outline=2),
    _s("middle-bold", "Bold in the middle of the screen", "highlight", position="middle",
       size=76),
    # themed
    _s("neon-pink", "Glowing pink neon", "highlight", color="#FFE6F4", highlight="#FF3FB0",
       outline_color="#FF3FB0", outline=3, shadow=0),
    _s("neon-blue", "Glowing blue neon", "highlight", color="#E6F6FF", highlight="#2BC8FF",
       outline_color="#1E7BFF", outline=3, shadow=0),
    _s("horror-red", "Blood red with dark outline", "fade", font="Georgia", color="#D90000",
       highlight="#FF2A2A", outline_color="#000000", outline=5),
    _s("comic", "Playful comic font", "bounce", font="Comic Sans MS", highlight="#FF7A00"),
    _s("gold-glow", "Golden glowing words", "highlight", color="#FFF3C4", highlight="#FFB800",
       outline_color="#5A3B00", outline=4),
    _s("kids-bounce", "Big, bouncy and colourful", "bounce", font="Comic Sans MS", size=80,
       highlight="#00D1FF", max_words=3, position="middle"),
]  # fmt: skip

STYLES_BY_NAME = {style.name: style for style in CAPTION_STYLES}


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
    data = [w.model_dump() for w in words]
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
                    headers={"Authorization": f"Bearer {api_key}"},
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


def group_words(words: list[Word], max_words: int = 6, pause: float = 0.6) -> list[list[Word]]:
    """Split words into caption lines: at most max_words, and break after a sentence
    ends or the speaker pauses."""
    groups: list[list[Word]] = []
    current: list[Word] = []
    for word in words:
        if current and (
            len(current) >= max_words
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
        weights = [len(t) + 2 for t in tokens]
        time = line.start
        span = max(line.end - line.start, 0.1 * len(tokens))
        for token, weight in zip(tokens, weights, strict=True):
            length = span * weight / sum(weights)
            words.append(Word(text=token, start=round(time, 3), end=round(time + length, 3)))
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
    return text.upper() if upper else text


def build_ass(
    words: list[Word],
    style: CaptionStyle,
    width: int,
    height: int,
    aspect: AspectRatio,
    settings: CaptionSettings | None = None,
) -> str:
    """The .ass subtitle file for these words in this style and video size."""
    settings = settings or CaptionSettings()
    position = settings.position or style.position
    upper = style.uppercase if settings.uppercase is None else settings.uppercase
    default_words = {"16:9": 6, "9:16": 3, "1:1": 4}[aspect]
    max_words = settings.max_words or style.max_words or default_words

    scale = min(width, height) / 1080
    size = round(style.size * scale)
    alignment = {"bottom": 2, "middle": 5, "top": 8}[position]
    # Keep Shorts captions above the like/comment buttons
    bottom = 0.22 if aspect == "9:16" else 0.08
    margin_v = (
        0 if position == "middle" else round(height * (bottom if position == "bottom" else 0.08))
    )
    margin_h = round(width * 0.06)

    text_color, highlight = _ass_color(style.color), _ass_color(style.highlight)
    if style.box:
        border_style, outline_c = 3, _ass_color(style.box_color)
        back_c = outline_c
    else:
        border_style, outline_c, back_c = 1, _ass_color(style.outline_color), "&H80000000"
    # Karaoke paints "primary" over "secondary" as each word is spoken
    primary, secondary = (highlight, text_color) if style.animation == "karaoke" else (
        text_color, highlight)  # fmt: skip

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
Style: Cap,{style.font},{size},{primary},{secondary},{outline_c},{back_c},\
{-1 if style.bold else 0},{-1 if style.italic else 0},0,0,100,100,0,0,{border_style},\
{style.outline * scale:.1f},{style.shadow * scale:.1f},{alignment},{margin_h},{margin_h},\
{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []

    def add(start: float, end: float, text: str) -> None:
        if end > start:
            events.append(f"Dialogue: 0,{_ass_time(start)},{_ass_time(end)},Cap,,0,0,0,,{text}")

    groups = group_words(words, max_words=max_words)
    for n, group in enumerate(groups):
        tokens = [_clean(w.text, upper) for w in group]
        # Show the caption until the next one starts (with a short hold after the last word)
        next_start = groups[n + 1][0].start if n + 1 < len(groups) else group[-1].end + 0.6
        line_end = min(group[-1].end + 0.4, next_start)
        # each word "owns" the time until the next word starts
        word_ends = [w.start for w in group[1:]] + [line_end]

        anim = style.animation
        if anim == "karaoke":
            parts = [
                f"{{\\kf{max(1, round((word_ends[i] - w.start) * 100))}}}{tokens[i]}"
                for i, w in enumerate(group)
            ]
            # time before the first word is spoken counts too
            add(group[0].start, line_end, " ".join(parts))
        elif anim in ("highlight", "bounce"):
            hl = f"\\1c{highlight}"
            jump = "\\t(0,90,\\fscx112\\fscy112)\\t(90,180,\\fscx100\\fscy100)"
            for i, w in enumerate(group):
                shown = [
                    f"{{{hl}{jump if anim == 'bounce' else ''}}}{t}{{\\r}}" if j == i else t
                    for j, t in enumerate(tokens)
                ]
                add(w.start, word_ends[i], " ".join(shown))
        elif anim in ("pop", "word"):
            for i, w in enumerate(group):
                pop = "{\\fscx70\\fscy70\\t(0,90,\\fscx106\\fscy106)\\t(90,150,\\fscx100\\fscy100)}"
                add(w.start, word_ends[i], (pop if anim == "pop" else "") + tokens[i])
        elif anim == "typewriter":
            for i, w in enumerate(group):
                add(w.start, word_ends[i], " ".join(tokens[: i + 1]))
        elif anim == "fade":
            add(group[0].start, line_end, "{\\fad(150,100)}" + " ".join(tokens))
        else:  # static
            add(group[0].start, line_end, " ".join(tokens))

    return header + "\n".join(events) + "\n"


def caption_file(
    project: Project, folder: Path, aspect: AspectRatio, width: int, height: int
) -> str:
    """The .ass captions for rendering this project at this size."""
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
    save_words(store, slug, words)
    return words, source


def remove_words(store: ProjectStore, slug: str) -> None:
    folder = store.folder(slug) / "captions"
    if folder.exists():
        shutil.rmtree(folder)
