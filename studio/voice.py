"""Text-to-speech with Microsoft Edge voices (free, via the edge-tts package).

Besides the audio, edge-tts tells us exactly when each word is spoken. We keep
those "word timings" to sync scenes and, later, to animate captions word by word.
"""

from pathlib import Path

import edge_tts
from pydantic import BaseModel

# edge-tts measures time in "ticks" of 100 nanoseconds
TICKS_PER_SECOND = 10_000_000


class Voice(BaseModel):
    id: str
    name: str
    language: str
    gender: str


class Word(BaseModel):
    text: str
    start: float  # seconds
    end: float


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


async def synthesize(text: str, voice: str, out_path: Path, rate: str = "+0%") -> list[Word]:
    """Speak `text` with `voice`, save it as an MP3 at `out_path`, return word timings.

    `rate` changes the speed: "+10%" is faster, "-10%" is slower.
    """
    communicate = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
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
