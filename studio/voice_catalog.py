"""Every Microsoft Edge voice (400+ voices, 140+ languages and accents) and "auto voice".

The full list comes from the voice service and is kept in the cache folder for a week,
so the Voice Lab opens instantly and still works offline. If the list has never been
downloaded, the hand-picked voices in studio/voice.py are used.

Auto voice: find the language of a script (Urdu, Hindi, Spanish…) and suggest the
voices that speak it best.
"""

import json
import re
import time
import unicodedata
from pathlib import Path

import edge_tts
from langdetect import DetectorFactory, LangDetectException, detect_langs

from studio.voice import VOICES, Voice

DetectorFactory.seed = 0  # same text → same answer every time
MAX_AGE = 7 * 24 * 3600  # refresh the list once a week

# For languages spoken in many countries: the accent to suggest first
PREFERRED_REGION = {
    "en": "en-US", "es": "es-MX", "pt": "pt-BR", "fr": "fr-FR", "de": "de-DE", "ar": "ar-SA",
    "zh": "zh-CN", "ur": "ur-PK", "hi": "hi-IN", "bn": "bn-IN", "ta": "ta-IN", "it": "it-IT",
    "nl": "nl-NL", "sw": "sw-KE", "ms": "ms-MY", "ko": "ko-KR", "ja": "ja-JP", "ru": "ru-RU",
}  # fmt: skip

# The voices we think sound best, per language (first = first choice)
FAVOURITES = {
    "en": ["en-US-AndrewNeural", "en-US-AvaNeural", "en-US-GuyNeural", "en-US-JennyNeural"],
    "ur": ["ur-PK-AsadNeural", "ur-PK-UzmaNeural"],
    "hi": ["hi-IN-MadhurNeural", "hi-IN-SwaraNeural"],
}


def _language_name(friendly: str, locale: str) -> str:
    # "Microsoft Guy Online (Natural) - English (United States)" → "English (United States)"
    if " - " in friendly:
        return friendly.rsplit(" - ", 1)[1].strip()
    return locale


def _short_name(short_name: str) -> str:
    # "en-US-AndrewMultilingualNeural" → "Andrew Multilingual"
    tail = short_name.split("-", 2)[-1].removesuffix("Neural")
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", tail).strip()


def _from_edge(item: dict) -> Voice:
    tags = item.get("VoiceTag") or {}
    traits = list(dict.fromkeys((tags.get("VoicePersonalities") or [])
                                + (tags.get("ContentCategories") or [])))  # fmt: skip
    locale = item.get("Locale", "")
    return Voice(
        id=item["ShortName"],
        name=_short_name(item["ShortName"]),
        language=_language_name(item.get("FriendlyName", ""), locale),
        gender=item.get("Gender", ""),
        locale=locale,
        traits=traits,
        multilingual="Multilingual" in item["ShortName"],
    )


def _fallback() -> list[Voice]:
    return [v.model_copy(update={"locale": "-".join(v.id.split("-")[:2])}) for v in VOICES]


async def all_voices(cache_dir: Path, refresh: bool = False) -> list[Voice]:
    """All Edge voices, from the cache when it's fresh, else from the voice service."""
    path = Path(cache_dir) / "edge_voices.json"
    fresh = path.is_file() and time.time() - path.stat().st_mtime < MAX_AGE
    if fresh and not refresh:
        return [Voice.model_validate(v) for v in json.loads(path.read_text("utf-8"))]
    try:
        items = await edge_tts.list_voices()
        voices = sorted((_from_edge(i) for i in items), key=lambda v: (v.language, v.name))
    except Exception:
        if path.is_file():  # offline: an old list is better than none
            return [Voice.model_validate(v) for v in json.loads(path.read_text("utf-8"))]
        return _fallback()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([v.model_dump() for v in voices], ensure_ascii=False), "utf-8")
    return voices


# ------------------------------------------------------------------ auto voice

# Writing systems that tell us the language straight away
_SCRIPTS = [
    ("DEVANAGARI", "hi"), ("BENGALI", "bn"), ("GURMUKHI", "pa"), ("GUJARATI", "gu"),
    ("TAMIL", "ta"), ("TELUGU", "te"), ("KANNADA", "kn"), ("MALAYALAM", "ml"),
    ("SINHALA", "si"), ("THAI", "th"), ("LAO", "lo"), ("KHMER", "km"), ("MYANMAR", "my"),
    ("HANGUL", "ko"), ("HIRAGANA", "ja"), ("KATAKANA", "ja"), ("CJK", "zh"),
    ("GEORGIAN", "ka"), ("ARMENIAN", "hy"), ("ETHIOPIC", "am"), ("HEBREW", "he"),
    ("GREEK", "el"),
]  # fmt: skip
_URDU_LETTERS = set("ٹڈڑںےۓھ")
_PERSIAN_LETTERS = set("پچژگ")
_UKRAINIAN_LETTERS = set("іїєґІЇЄҐ")


def detect_language(text: str) -> str | None:
    """The language code of a text ("en", "ur", "es"…), or None if unsure."""
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return None
    counts: dict[str, int] = {}
    for char in letters:
        name = unicodedata.name(char, "")
        for script, code in _SCRIPTS:
            if script in name:
                counts[code] = counts.get(code, 0) + 1
                break
        else:
            if "ARABIC" in name:
                counts["arabic"] = counts.get("arabic", 0) + 1
            elif "CYRILLIC" in name:
                counts["cyrillic"] = counts.get("cyrillic", 0) + 1
    if counts:
        best, number = max(counts.items(), key=lambda kv: kv[1])
        if number > len(letters) / 3:
            if best == "ja" or (best == "zh" and counts.get("ja")):
                return "ja"  # Japanese mixes kana with Chinese characters
            if best == "arabic":
                chars = set(text)
                if chars & _URDU_LETTERS:
                    return "ur"
                return "fa" if chars & _PERSIAN_LETTERS else "ar"
            if best == "cyrillic":
                return "uk" if set(text) & _UKRAINIAN_LETTERS else "ru"
            return best
    try:
        guesses = detect_langs(text)
    except LangDetectException:
        return None
    if not guesses or guesses[0].prob < 0.6:
        return None
    return guesses[0].lang.split("-")[0]  # "zh-cn" → "zh"


def suggest_voices(voices: list[Voice], language: str, gender: str | None = None) -> list[Voice]:
    """The best voices for a language, best first (optionally only one gender)."""
    matching = [v for v in voices if v.locale.split("-")[0] == language]
    if gender:
        matching = [v for v in matching if v.gender.lower() == gender.lower()] or matching
    favourites = FAVOURITES.get(language, [])
    region = PREFERRED_REGION.get(language)

    def rank(voice: Voice) -> tuple:
        return (
            favourites.index(voice.id) if voice.id in favourites else len(favourites),
            voice.locale != region,
            voice.multilingual,  # single-language voices sound more native
            voice.name,
        )

    return sorted(matching, key=rank)
