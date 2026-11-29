"""Text-to-speech.

Two engines:
- Microsoft Edge voices (free, via the edge-tts package): 400+ voices in 140+
  languages and accents. See studio/voice_catalog.py for the full list.
- ElevenLabs (needs ELEVENLABS_API_KEY): your cloned and designed voices. Their
  ids look like "eleven:<voice id>". See studio/elevenlabs.py.

Besides the audio, both tell us exactly when each word is spoken. We keep those
"word timings" to sync scenes and to animate captions word by word.
"""

import asyncio
import re
from pathlib import Path
from typing import Literal

import aiohttp
import edge_tts
from edge_tts import exceptions as edge_errors
from pydantic import BaseModel

from studio.models import CaptionLook, WordLook

# edge-tts measures time in "ticks" of 100 nanoseconds
TICKS_PER_SECOND = 10_000_000


class Voice(BaseModel):
    id: str
    name: str
    language: str
    gender: str
    locale: str = ""  # e.g. "en-US"; empty for voices that speak many languages
    provider: Literal["edge", "elevenlabs"] = "edge"
    traits: list[str] = []  # e.g. "Warm", "Confident", "News"
    multilingual: bool = False
    preview_url: str | None = None  # a ready-made sample (ElevenLabs voices)


class Word(BaseModel):
    text: str
    start: float  # seconds
    end: float
    look: CaptionLook | None = None  # this word's caption looks different (caption editor)
    word_look: WordLook | None = None  # just this word looks different


# A hand-picked list. Any other edge-tts voice id also works.
VOICES = [
    Voice(id="en-US-GuyNeural", name="Guy · energetic", language="English (US)", gender="Male"),
    Voice(id="en-US-AndrewNeural", name="Andrew · warm", language="English (US)", gender="Male"),
    Voice(
        id="en-US-ChristopherNeural",
        name="Christopher · deep",
        language="English (US)",
        gender="Male",
    ),
    Voice(id="en-US-EricNeural", name="Eric · calm", language="English (US)", gender="Male"),
    Voice(id="en-US-JennyNeural", name="Jenny · natural", language="English (US)", gender="Female"),
    Voice(
        id="en-US-AriaNeural", name="Aria · expressive", language="English (US)", gender="Female"
    ),
    Voice(id="en-US-AvaNeural", name="Ava · friendly", language="English (US)", gender="Female"),
    Voice(id="en-GB-RyanNeural", name="Ryan · cinematic", language="English (UK)", gender="Male"),
    Voice(
        id="en-GB-SoniaNeural",
        name="Sonia · professional",
        language="English (UK)",
        gender="Female",
    ),
    Voice(
        id="en-IN-PrabhatNeural",
        name="Prabhat · narrator",
        language="English (India)",
        gender="Male",
    ),
    Voice(id="en-IN-NeerjaNeural", name="Neerja", language="English (India)", gender="Female"),
    Voice(id="ur-PK-AsadNeural", name="Asad", language="Urdu (Pakistan)", gender="Male"),
    Voice(id="ur-PK-UzmaNeural", name="Uzma", language="Urdu (Pakistan)", gender="Female"),
    Voice(id="hi-IN-MadhurNeural", name="Madhur", language="Hindi (India)", gender="Male"),
    Voice(id="hi-IN-SwaraNeural", name="Swara", language="Hindi (India)", gender="Female"),
]


ELEVEN_PREFIX = "eleven:"


class VoiceError(Exception):
    """A voice couldn't be made. The message says why, in plain words (it never holds a key)."""


class VoiceInputError(VoiceError, ValueError):
    """The request itself can't work (a bad voice name, nothing to read): trying again won't
    help, so it is a ValueError like the other "fix your input" problems."""


# Microsoft voice names look like en-US-GuyNeural or zh-CN-liaoning-XiaoniNeural
EDGE_VOICE = re.compile(r"^[a-z]{2,3}-[A-Za-z]{2,4}(-[A-Za-z]+)*-[A-Za-z0-9:]+Neural$")
ATTEMPTS = 3  # the voice service sometimes answers a busy moment with an empty turn
MIN_AUDIO_BYTES = 256
sleep = asyncio.sleep  # (tests replace it, so retries don't wait)

# Things that can't be spoken: emoji and pictographs, and Markdown marks around words
_PICTURE = (
    "[\\U0001F000-\\U0001FAFF\\U0001F1E6-\\U0001F1FF\\u2300-\\u23FF\\u2600-\\u27BF\\u2B00-\\u2BFF]"
)
# an emoji (with its variation selector / keycap mark), and ZWJ only when it joins emoji:
# a ZWJ is also a real letter-joiner in Hindi, Malayalam, Arabic... and must stay there
_EMOJI = re.compile(
    f"{_PICTURE}[\\uFE0E\\uFE0F\\u20E3]*(?:\\u200D{_PICTURE}[\\uFE0E\\uFE0F]*)*|[\\uFE0E\\uFE0F\\u20E3]"
)
_MARKDOWN = re.compile(r"(?<!\d)\*+|\*+(?!\d)|[`~]+|^#{1,6}[ \t]+|(?<!\w)_+|_+(?!\w)", re.M)
_ADDRESS = re.compile(r"(?:https?|wss?)://\S+")


def speakable(text: str) -> str:
    """The text as the voice should get it: no emoji or Markdown marks (the project's own
    script is never changed; only the request to the voice service is)."""
    text = _MARKDOWN.sub("", _EMOJI.sub("", text))
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def has_words(text: str) -> bool:
    """True if there is anything to read aloud (a letter or digit in any language)."""
    return any(ch.isalnum() for ch in text)


def check_audio(path: Path) -> None:
    """The file must be real MP3 audio, not an empty or damaged file. Removes it if not."""
    try:
        size = path.stat().st_size
        head = path.read_bytes()[:3] if size else b""
    except OSError:
        size, head = 0, b""
    mp3 = head.startswith(b"ID3") or (len(head) >= 2 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0)
    if size < MIN_AUDIO_BYTES or not mp3:
        path.unlink(missing_ok=True)
        what = "an empty file" if size == 0 else f"{size} bytes that aren't an MP3"
        raise VoiceError(f"The voice service sent {what} instead of audio.")


def _reason(err: Exception) -> str:
    text = _ADDRESS.sub("<address>", str(err)).strip()
    return f"{type(err).__name__}: {text[:200]}" if text else type(err).__name__


async def _edge_once(text, voice, out_path, rate, pitch) -> list[Word]:
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    words: list[Word] = []
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(out_path, "wb") as audio_file:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_file.write(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    start = chunk["offset"] / TICKS_PER_SECOND
                    end = (chunk["offset"] + chunk["duration"]) / TICKS_PER_SECOND
                    text_ = chunk["text"]
                    words.append(Word(text=text_, start=round(start, 3), end=round(end, 3)))
    except BaseException:
        out_path.unlink(missing_ok=True)  # (never leave half a file behind)
        raise
    return words


async def synthesize(
    text: str, voice: str, out_path: Path, rate: str = "+0%", pitch: str = "+0Hz"
) -> list[Word]:
    """Speak `text` with `voice`, save it as an MP3 at `out_path`, return word timings.

    `rate` changes the speed: "+10%" is faster, "-10%" is slower.
    `pitch` makes the voice higher ("+20Hz") or deeper ("-20Hz"); Edge voices only.
    Raises VoiceError (with the real reason) if no usable audio could be made.
    """
    if voice.startswith(ELEVEN_PREFIX):
        from studio import elevenlabs  # only needed for ElevenLabs voices
        from studio.config import settings

        words = await elevenlabs.synthesize(
            settings.elevenlabs_api_key, text, voice.removeprefix(ELEVEN_PREFIX), out_path, rate
        )
        check_audio(out_path)
        return words
    voice = voice.strip()
    if not EDGE_VOICE.match(voice):
        raise VoiceInputError(
            f"{voice!r} isn't a Microsoft voice name (they look like en-US-GuyNeural): "
            "pick a voice in Voice Lab."
        )
    spoken = speakable(text)
    if not has_words(spoken):
        raise VoiceInputError(
            "There is nothing to read aloud (only symbols, emoji or punctuation)."
        )

    problem = ""
    for attempt in range(ATTEMPTS):
        try:
            words = await _edge_once(spoken, voice, out_path, rate, pitch)
            check_audio(out_path)
            return words
        except edge_errors.NoAudioReceived:
            problem = (
                f"Microsoft's voice service answered with no audio for {voice} "
                f"({len(spoken)} characters)."
            )
        except VoiceError as err:  # (the file wasn't audio)
            problem = str(err)
        except (aiohttp.ClientConnectionError, TimeoutError, OSError) as err:
            problem = (
                "Can't reach Microsoft's voice service: check your internet connection "
                f"({_reason(err)})."
            )
        except (edge_errors.EdgeTTSException, aiohttp.ClientError) as err:
            problem = f"Microsoft's voice service refused the request ({_reason(err)})."
        if attempt + 1 < ATTEMPTS:
            await sleep(1.5 * (attempt + 1))
    hint = (
        " It was tried 3 times. If it keeps happening: check the voice still exists "
        "(Voice Lab), try another voice, or try again in a few minutes."
    )
    raise VoiceError(problem + hint)
