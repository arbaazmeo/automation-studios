"""Text-to-speech.

Two engines:
- Microsoft Edge voices (free, via the edge-tts package): 400+ voices in 140+
  languages and accents. See studio/voice_catalog.py for the full list.
- ElevenLabs (needs ELEVENLABS_API_KEY): your cloned and designed voices. Their
  ids look like "eleven:<voice id>". See studio/elevenlabs.py.

Besides the audio, both tell us exactly when each word is spoken. We keep those
"word timings" to sync scenes and to animate captions word by word.
"""

from pathlib import Path
from typing import Literal

import edge_tts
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


async def synthesize(
    text: str, voice: str, out_path: Path, rate: str = "+0%", pitch: str = "+0Hz"
) -> list[Word]:
    """Speak `text` with `voice`, save it as an MP3 at `out_path`, return word timings.

    `rate` changes the speed: "+10%" is faster, "-10%" is slower.
    `pitch` makes the voice higher ("+20Hz") or deeper ("-20Hz"); Edge voices only.
    """
    if voice.startswith(ELEVEN_PREFIX):
        from studio import elevenlabs  # only needed for ElevenLabs voices
        from studio.config import settings

        return await elevenlabs.synthesize(
            settings.elevenlabs_api_key, text, voice.removeprefix(ELEVEN_PREFIX), out_path, rate
        )
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    words: list[Word] = []
    out_path.parent.mkdir(parents=True, exist_ok=True)

    with open(out_path, "wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                start = chunk["offset"] / TICKS_PER_SECOND
                end = (chunk["offset"] + chunk["duration"]) / TICKS_PER_SECOND
                words.append(Word(text=chunk["text"], start=round(start, 3), end=round(end, 3)))

    if out_path.stat().st_size == 0:
        raise RuntimeError(f"No audio came back for voice {voice!r}")
    return words
