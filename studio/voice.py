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
import unicodedata
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import aiohttp
import edge_tts
from edge_tts import exceptions as edge_errors
from pydantic import BaseModel

from studio.media import concat_audio, probe_duration, to_wav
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

# How hard to try. The free Microsoft voice service is a WebSocket (no key, no region): the
# connection is accepted first, and only then does it speak or not. Three different things go
# wrong, and each is treated differently:
#   * "no audio" for THIS text  -> trying the same text again rarely helps: split it instead
#   * a hiccup (network, 429, 5xx, timeout) -> try again, waiting longer each time
#   * a refusal (400/401/403/404, a response we don't understand) -> stop at once and say so
NOAUDIO_ATTEMPTS = 2
TRANSIENT_ATTEMPTS = 4
BACKOFF_SECONDS = (1.0, 2.0, 4.0)  # doubling, one wait between attempts
TRANSIENT_STATUS = {408, 425, 429, 500, 502, 503, 504}
MIN_AUDIO_BYTES = 256
SNIPPET = 100
sleep = asyncio.sleep  # (tests replace it, so retries don't wait)

# Things that can't be spoken: emoji and pictographs, and Markdown marks around words
_PICTURE = (
    "[\\U0001F000-\\U0001FAFF\\U0001F1E6-\\U0001F1FF\\u2300-\\u23FF\\u2600-\\u27BF\\u2B00-\\u2BFF]"
)
# an emoji (with its variation selector / keycap mark), and ZWJ only when it joins emoji:
# a ZWJ is also a real letter-joiner in Hindi, Malayalam, Arabic... and must stay there
_EMOJI = re.compile(
    f"{_PICTURE}[\\uFE0E\\uFE0F\\u20E3]*(?:\\u200D{_PICTURE}[\\uFE0E\\uFE0F]*)*"
    "|[\\uFE0E\\uFE0F\\u20E3]"
)
_MARKDOWN = re.compile(r"(?<!\d)\*+|\*+(?!\d)|[`~]+|^#{1,6}[ \t]+|(?<!\w)_+|_+(?!\w)", re.M)
# Invisible or invalid characters that copy-paste and AI text carry around: they are not valid
# in the XML the voice service reads (or say nothing), and some make it answer with no audio.
_INVISIBLE = re.compile(
    "[\\u00AD\\u200B\\u200E\\u200F\\u202A-\\u202E\\u2060-\\u2064\\u2066-\\u2069\\uFEFF\\uFFF9-\\uFFFD"
    "\\uD800-\\uDFFF\\uFDD0-\\uFDEF]|[\\U0001FFFE\\U0001FFFF\\U0002FFFE\\U0002FFFF\\U0010FFFE\\U0010FFFF]"
)
_NONCHAR = re.compile("[\\uFFFE\\uFFFF]")
_ADDRESS = re.compile(r"(?:https?|wss?)://\S+")
_PLAIN = str.maketrans(
    {"“": '"', "”": '"', "„": '"', "‘": "'", "’": "'", "‚": "'", "–": "-", "—": ", ",
     "…": "...", " ": " ", " ": " ", " ": " ", "«": '"', "»": '"'}
)  # fmt: skip


def speakable(text: str) -> str:
    """The text as the voice should get it: no emoji, Markdown marks or invisible characters
    (the project's own script is never changed; only the request to the voice service is)."""
    text = _NONCHAR.sub("", _INVISIBLE.sub("", _MARKDOWN.sub("", _EMOJI.sub("", text))))
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def plain_punctuation(text: str) -> str:
    """The same words with typographic punctuation written the plain way (curly quotes, long
    dashes, ellipsis, no-break spaces): a second try for text the service refuses."""
    return re.sub(r"[ \t]{2,}", " ", unicodedata.normalize("NFC", text).translate(_PLAIN)).strip()


def has_words(text: str) -> bool:
    """True if there is anything to read aloud (a letter or digit in any language)."""
    return any(ch.isalnum() for ch in text)


_SENTENCE = re.compile(r"[^\n]+?(?:[.!?…。！？؟۔।]{1,8}[\"'”’)\]]{0,4}(?=\s|$)|(?=\n)|$)")


def split_sentences(text: str) -> list[str]:
    """The text cut after each sentence end (or line break). Nothing is dropped or changed:
    joining the pieces with a space gives back the words and punctuation in order."""
    return [m.group().strip() for m in _SENTENCE.finditer(text) if m.group().strip()]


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


@dataclass
class Stats:
    """What happened to one request (safe to show: no keys, no addresses)."""

    chars: int = 0
    attempts: int = 0
    audio_bytes: int = 0
    word_events: int = 0
    status: int | None = None  # HTTP status of a refused connection, if there was one
    content_type: str = ""
    reason: str = ""
    waits: list = field(default_factory=list)


async def _edge_once(text, voice, out_path, rate, pitch, stats: Stats) -> list[Word]:
    # The connection to Microsoft is made by edge-tts (it signs it for us; there is no key).
    communicate = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
    words: list[Word] = []
    stats.audio_bytes = stats.word_events = 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(out_path, "wb") as audio_file:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_file.write(chunk["data"])
                    stats.audio_bytes += len(chunk["data"])
                elif chunk["type"] == "WordBoundary":
                    stats.word_events += 1
                    start = chunk["offset"] / TICKS_PER_SECOND
                    end = (chunk["offset"] + chunk["duration"]) / TICKS_PER_SECOND
                    words.append(Word(text=chunk["text"], start=round(start, 3), end=round(end, 3)))
    except BaseException:
        out_path.unlink(missing_ok=True)  # (never leave half a file behind)
        raise
    return words


class _NoAudio(Exception):
    """The service accepted the request and then answered with no audio."""


def _refusal(voice: str, stats: Stats, err: Exception) -> VoiceError:
    got = f"HTTP {stats.status}" if stats.status else type(err).__name__
    kind = f", content type {stats.content_type}" if stats.content_type else ""
    return VoiceError(
        f"Microsoft's voice service refused the request for {voice} ({got}{kind}; "
        f"{_reason(err)[:160]}). This is not about your text. If it keeps happening the free "
        "service may be blocking this network, or the app's voice package needs updating "
        "(close the app and start it again with start.bat)."
    )


async def _attempt(text, voice, out_path, rate, pitch, stats: Stats) -> list[Word]:
    """One piece of text -> audio, trying again only for hiccups. Raises _NoAudio when the
    service keeps answering with nothing, or VoiceError for a refusal / dead connection."""
    no_audio_left, transient_used = NOAUDIO_ATTEMPTS, 0
    while True:
        stats.attempts += 1
        stats.status, stats.content_type = None, ""  # (only what THIS attempt got)
        try:
            words = await _edge_once(text, voice, out_path, rate, pitch, stats)
            check_audio(out_path)
            return words
        except edge_errors.NoAudioReceived:
            stats.reason = "the service ended the request with no audio"
        except VoiceError as err:  # (a file that isn't audio is the same as no audio)
            stats.reason = str(err)
        except aiohttp.ClientResponseError as err:  # the connection itself was answered "no"
            stats.status = err.status
            stats.content_type = str((err.headers or {}).get("Content-Type", ""))[:80]
            stats.reason = f"HTTP {err.status}"
            if err.status not in TRANSIENT_STATUS:  # 400/401/403/404...: trying again won't help
                raise _refusal(voice, stats, err) from None
            transient_used += 1
            if transient_used >= TRANSIENT_ATTEMPTS:
                raise _transient_failure(voice, stats) from None
            await _wait(stats, transient_used)
            continue
        except (edge_errors.UnexpectedResponse, edge_errors.UnknownResponse) as err:
            raise _refusal(voice, stats, err) from None  # a protocol we don't understand
        except (
            aiohttp.ClientError,
            edge_errors.WebSocketError,
            TimeoutError,
            OSError,
        ) as err:  # network trouble: worth trying again, waiting longer each time
            stats.reason = _reason(err)
            transient_used += 1
            if transient_used >= TRANSIENT_ATTEMPTS:
                raise _transient_failure(voice, stats) from None
            await _wait(stats, transient_used)
            continue
        except edge_errors.EdgeTTSException as err:  # (e.g. a clock-skew fix that can't be made)
            raise _refusal(voice, stats, err) from None
        no_audio_left -= 1
        if no_audio_left <= 0:
            raise _NoAudio
        await _wait(stats, 1)


async def _wait(stats: Stats, number: int) -> None:
    seconds = BACKOFF_SECONDS[min(number, len(BACKOFF_SECONDS)) - 1]
    stats.waits.append(seconds)
    await sleep(seconds)


def _transient_failure(voice: str, stats: Stats) -> VoiceError:
    status = f"HTTP {stats.status}, " if stats.status else ""
    return VoiceError(
        f"Can't get an answer from Microsoft's voice service for {voice} ({status}{stats.reason}). "
        f"It was tried {stats.attempts} times, waiting {', '.join(f'{w:g}s' for w in stats.waits)} "
        "in between. Check your internet connection, or try again in a few minutes."
    )


class _Fragment(Exception):
    """One sentence that the service will not speak, even in plain punctuation."""

    def __init__(self, text: str, stats: Stats, plain_tried: bool):
        super().__init__(text)
        self.text, self.stats, self.plain_tried = text, stats, plain_tried


async def _speak(text, voice, path: Path, rate, pitch, trace: list, depth: int = 0):
    """Text -> [(audio file, words)], in order. If the service answers with no audio, the text
    is cut at sentence boundaries (halves, then halves again) to find what it refuses."""
    stats = Stats(chars=len(text))
    try:
        words = await _attempt(text, voice, path, rate, pitch, stats)
    except _NoAudio:
        trace.append(_record(text, stats, ok=False, note="no audio: splitting"))
        sentences = split_sentences(text)
        if len(sentences) > 1:
            mid = len(sentences) // 2
            first = await _speak(
                " ".join(sentences[:mid]), voice, _part(path, "a"), rate, pitch, trace, depth + 1
            )
            second = await _speak(
                " ".join(sentences[mid:]), voice, _part(path, "b"), rate, pitch, trace, depth + 1
            )
            return first + second
        plain = plain_punctuation(text)
        if plain != text:  # same words, plain punctuation: the second chance for one sentence
            again = Stats(chars=len(plain))
            try:
                words = await _attempt(plain, voice, _part(path, "p"), rate, pitch, again)
            except _NoAudio:
                trace.append(_record(plain, again, ok=False, note="no audio (plain punctuation)"))
                raise _Fragment(text, again, plain_tried=True) from None
            trace.append(_record(plain, again, ok=True, note="spoken with plain punctuation"))
            return [(_part(path, "p"), words)]
        raise _Fragment(text, stats, plain_tried=False) from None
    trace.append(_record(text, stats, ok=True))
    return [(path, words)]


def _part(path: Path, tag: str) -> Path:
    return path.with_name(f"{path.stem}.{tag}{path.suffix}")


def _record(text: str, stats: Stats, ok: bool, note: str = "") -> dict:
    return {
        "chars": stats.chars, "ok": ok, "attempts": stats.attempts, "note": note,
        "audio_bytes": stats.audio_bytes, "word_events": stats.word_events,
        "status": stats.status, "text": text[:60],
    }  # fmt: skip


def _join(parts: list[tuple[Path, list[Word]]], out_path: Path) -> list[Word]:
    """Join the pieces in order into out_path; word times are moved to where each piece
    really starts (measured on exact WAV copies, so nothing drifts or overlaps)."""
    if len(parts) == 1 and parts[0][0] == out_path:
        return parts[0][1]
    wavs, words, start = [], [], 0.0
    try:
        for path, piece in parts:
            wav = path.with_suffix(".wav")
            to_wav(path, wav)
            wavs.append(wav)
            words += [
                Word(text=w.text, start=round(start + w.start, 3), end=round(start + w.end, 3))
                for w in piece
            ]
            start += probe_duration(wav)
        concat_audio(wavs, out_path)
    finally:
        for path, _ in parts:
            if path != out_path:
                path.unlink(missing_ok=True)
        for wav in wavs:
            wav.unlink(missing_ok=True)
    check_audio(out_path)
    return words


async def _voice_listed(voice: str) -> bool | None:
    """Is this voice in Microsoft's current list? None when the list can't be read."""
    from studio import voice_catalog
    from studio.config import settings

    try:
        voices = await asyncio.wait_for(voice_catalog.all_voices(settings.cache_dir), 10)
    except Exception:
        return None
    if len(voices) < 50:  # (only the built-in short list: the real one couldn't be loaded)
        return None
    return any(v.id == voice for v in voices)


async def _no_audio_error(voice: str, total: int, err: _Fragment) -> VoiceError:
    listed = await _voice_listed(voice)
    where = {True: "is in", False: "is NOT in", None: "could not be checked against"}[listed]
    snippet = " ".join(err.text.split())
    snippet = snippet[:SNIPPET] + ("…" if len(snippet) > SNIPPET else "")
    split = (
        f"The text ({total} characters) was cut at sentence boundaries to find the cause, "
        f"and this part ({len(err.text)} characters) still gets no audio: “{snippet}”. "
        if total > len(err.text)
        else f"The text is {total} characters: “{snippet}”. "
    )
    plain = " Plain punctuation was tried as well." if err.plain_tried else ""
    st = err.stats
    return VoiceError(
        f"Microsoft's voice service accepted the request but answered with no audio for {voice}. "
        f"{split}Details: audio received {st.audio_bytes} bytes, {st.word_events} word events, "
        f"tried {st.attempts} times.{plain} The voice {where} Microsoft's current voice list. "
        "Reword or remove that sentence (unusual symbols, odd characters), or pick another voice."
    )


async def synthesize(
    text: str,
    voice: str,
    out_path: Path,
    rate: str = "+0%",
    pitch: str = "+0Hz",
    trace: list | None = None,
) -> list[Word]:
    """Speak `text` with `voice`, save it as an MP3 at `out_path`, return word timings.

    `rate` changes the speed: "+10%" is faster, "-10%" is slower.
    `pitch` makes the voice higher ("+20Hz") or deeper ("-20Hz"); Edge voices only.
    `trace`, if given, is filled with one record per request made (for the voice check).
    Raises VoiceError (with the real reason) if no usable audio could be made.
    """
    trace = [] if trace is None else trace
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
    out_path.parent.mkdir(parents=True, exist_ok=True)
    work = out_path.with_name(f"{out_path.stem}.{uuid.uuid4().hex[:6]}{out_path.suffix}")
    try:
        parts = await _speak(spoken, voice, work, rate, pitch, trace)
        if len(parts) == 1:
            parts[0][0].replace(out_path)
            return parts[0][1]
        return _join(parts, out_path)
    except _Fragment as err:
        raise await _no_audio_error(voice, len(spoken), err) from None
    finally:
        for stray in out_path.parent.glob(f"{work.stem}*"):
            stray.unlink(missing_ok=True)
