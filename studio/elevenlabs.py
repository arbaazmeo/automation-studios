"""ElevenLabs: voice cloning, voice design and speech with those voices.

Needs ELEVENLABS_API_KEY in .env (https://elevenlabs.io → Developers → API keys).
Cloning needs a paid ElevenLabs plan (Starter or above); voice design and speech
work on the free plan within its monthly character allowance.

- clone_voice():  a few clean recordings of a person → a new voice that sounds like them.
                  Only with the speaker's permission (the app asks you to confirm this).
- design_voice(): a description ("old British storyteller, warm and slow") → 3 sample
                  voices to choose from; save_designed_voice() keeps the one you like.
- synthesize():   speech plus the time of every word (for scene sync and captions).
"""

import base64
from pathlib import Path

import httpx

from studio.voice import ELEVEN_PREFIX, Voice, Word

API = "https://api.elevenlabs.io/v1"
TTS_MODEL = "eleven_multilingual_v2"  # 29 languages, the most natural ElevenLabs model
DESIGN_MODEL = "eleven_multilingual_ttv_v2"


class ElevenLabsError(Exception):
    pass


def _headers(key: str) -> dict:
    if not key:
        raise ElevenLabsError(
            "Add your ElevenLabs API key first (Settings page, or ELEVENLABS_API_KEY in .env)"
        )
    return {"xi-api-key": key, "User-Agent": "AutomationStudios/0.1"}


def _check(response: httpx.Response) -> dict:
    if response.status_code < 300:
        return response.json() if response.content else {}
    try:
        detail = response.json().get("detail")
    except ValueError:
        detail = None
    message = detail.get("message") if isinstance(detail, dict) else detail
    if response.status_code == 401:
        raise ElevenLabsError("ElevenLabs didn't accept the API key. Check it in Settings.")
    if response.status_code in (402, 403):
        raise ElevenLabsError(
            f"Your ElevenLabs plan doesn't allow this ({message or 'upgrade needed'}). "
            "Voice cloning needs the Starter plan or above."
        )
    raise ElevenLabsError(f"ElevenLabs error {response.status_code}: {message or response.text}")


def _request(method: str, key: str, path: str, **kwargs) -> dict:
    try:
        response = httpx.request(method, API + path, headers=_headers(key), timeout=120, **kwargs)
    except httpx.HTTPError as err:
        raise ElevenLabsError(f"Couldn't reach ElevenLabs: {err}") from None
    return _check(response)


def _to_voice(item: dict) -> Voice:
    labels = item.get("labels") or {}
    traits = [
        t.replace("_", " ").title()
        for t in (item.get("category"), labels.get("accent"), labels.get("use_case"))
        if t
    ]
    return Voice(
        id=ELEVEN_PREFIX + item["voice_id"],
        name=item.get("name") or "Unnamed",
        language="Multilingual (ElevenLabs)",
        gender=(labels.get("gender") or "").title() or "Neutral",
        provider="elevenlabs",
        traits=traits,
        multilingual=True,
        preview_url=item.get("preview_url"),
    )


def list_voices(key: str) -> list[Voice]:
    """Your ElevenLabs voices: cloned, designed and the ones ElevenLabs provides."""
    data = _request("GET", key, "/voices")
    return [_to_voice(v) for v in data.get("voices", [])]


def clone_voice(
    key: str, name: str, samples: list[Path], description: str = "", remove_noise: bool = True
) -> Voice:
    """Make a voice from recordings (1-25 files; 1-3 minutes of clean speech is ideal)."""
    if not samples:
        raise ElevenLabsError("Add at least one recording of the voice")
    files = [("files", (p.name, p.read_bytes(), "audio/mpeg")) for p in samples]
    data = _request(
        "POST", key, "/voices/add",
        data={
            "name": name,
            "description": description,
            "remove_background_noise": str(remove_noise).lower(),
        },
        files=files,
    )  # fmt: skip
    return Voice(
        id=ELEVEN_PREFIX + data["voice_id"],
        name=name,
        language="Multilingual (ElevenLabs)",
        gender="Neutral",
        provider="elevenlabs",
        traits=["Cloned"],
        multilingual=True,
    )


def design_voice(key: str, description: str, text: str | None = None) -> list[dict]:
    """Three sample voices for a description. Returns [{id, audio (mp3 bytes)}]."""
    body = {"voice_description": description, "model_id": DESIGN_MODEL}
    if text and len(text) >= 100:
        body["text"] = text
    else:
        body["auto_generate_text"] = True
    try:
        data = _request("POST", key, "/text-to-voice/design", json=body)
    except ElevenLabsError as err:
        if "404" not in str(err):
            raise
        body.pop("model_id")  # older accounts: the previous version of the same feature
        data = _request("POST", key, "/text-to-voice/create-previews", json=body)
    return [
        {"id": p["generated_voice_id"], "audio": base64.b64decode(p["audio_base_64"])}
        for p in data.get("previews", [])
    ]


def save_designed_voice(key: str, name: str, description: str, generated_id: str) -> Voice:
    """Keep one of the sample voices from design_voice() in your voice list."""
    body = {
        "voice_name": name,
        "voice_description": description,
        "generated_voice_id": generated_id,
    }
    try:
        data = _request("POST", key, "/text-to-voice", json=body)
    except ElevenLabsError as err:
        if "404" not in str(err) and "405" not in str(err):
            raise
        data = _request("POST", key, "/text-to-voice/create-voice-from-preview", json=body)
    voice = _to_voice({**data, "name": data.get("name") or name})
    voice.traits = ["Designed"]
    return voice


def delete_voice(key: str, voice_id: str) -> None:
    _request("DELETE", key, f"/voices/{voice_id.removeprefix(ELEVEN_PREFIX)}")


def _speed(rate: str) -> float:
    """Edge-style "+10%" → ElevenLabs speed 1.1 (it accepts 0.7 to 1.2)."""
    try:
        value = 1 + int(rate.rstrip("%")) / 100
    except ValueError:
        value = 1.0
    return max(0.7, min(1.2, value))


def words_from_alignment(alignment: dict) -> list[Word]:
    """ElevenLabs times every character; join them into words."""
    chars = alignment.get("characters") or []
    starts = alignment.get("character_start_times_seconds") or []
    ends = alignment.get("character_end_times_seconds") or []
    words: list[Word] = []
    text, start, end = "", 0.0, 0.0
    for char, s, e in zip(chars, starts, ends, strict=False):
        if char.isspace():
            if text:
                words.append(Word(text=text, start=round(start, 3), end=round(end, 3)))
            text = ""
            continue
        if not text:
            start = s
        text += char
        end = e
    if text:
        words.append(Word(text=text, start=round(start, 3), end=round(end, 3)))
    return words


async def synthesize(
    key: str, text: str, voice_id: str, out_path: Path, rate: str = "+0%"
) -> list[Word]:
    """Speak `text`, save an MP3 at `out_path`, return the word timings."""
    body = {"text": text, "model_id": TTS_MODEL, "voice_settings": {"speed": _speed(rate)}}
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            response = await client.post(
                f"{API}/text-to-speech/{voice_id}/with-timestamps",
                params={"output_format": "mp3_44100_128"},
                headers=_headers(key),
                json=body,
            )
    except httpx.HTTPError as err:
        raise ElevenLabsError(f"Couldn't reach ElevenLabs: {err}") from None
    data = _check(response)
    try:
        audio = base64.b64decode(data.get("audio_base64") or "", validate=True)
    except ValueError:
        audio = b""
    if not audio:
        raise ElevenLabsError(
            "ElevenLabs answered but sent no audio: check the voice and your plan"
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(audio)
    return words_from_alignment(data.get("alignment") or data.get("normalized_alignment") or {})
