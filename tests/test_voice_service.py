"""Voice generation: real MP3 audio or a plain explanation, never an empty "success".

The Microsoft (Edge) voice service and ElevenLabs are pretended: nothing here uses the
network or a real key."""

import asyncio
import base64
import json
from pathlib import Path

import aiohttp
import pytest
from edge_tts import exceptions as edge_errors
from fastapi.testclient import TestClient

from studio import elevenlabs, voice
from studio.api.main import app
from studio.api.projects import get_store
from studio.config import settings
from studio.elevenlabs import ElevenLabsError
from studio.projects import ProjectStore
from studio.voice import VoiceError, check_audio, has_words, speakable, synthesize
from tests.conftest import make_silence

VOICE = "en-US-GuyNeural"
KEY = "xi_SECRETKEY1234567890"


@pytest.fixture(scope="module")
def mp3_bytes(tmp_path_factory) -> bytes:
    path = tmp_path_factory.mktemp("audio") / "a.mp3"
    make_silence(path, 1.0)
    return path.read_bytes()


class Edge:
    """A pretend edge_tts.Communicate: each call gets the next scripted behaviour."""

    def __init__(self, *script):
        self.script = list(script)
        self.calls: list[dict] = []

    def __call__(self, text, voice_name, rate="+0%", pitch="+0Hz", boundary=None):
        self.calls.append({"text": text, "voice": voice_name, "rate": rate, "pitch": pitch})
        action = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        return Stream(action)


class Stream:
    def __init__(self, action):
        self.action = action

    async def stream(self):
        if isinstance(self.action, Exception):
            raise self.action
        for chunk in self.action:
            yield chunk


def good(mp3: bytes):
    return [
        {"type": "WordBoundary", "offset": 0, "duration": 4_000_000, "text": "Hello"},
        {"type": "audio", "data": mp3},
        {"type": "WordBoundary", "offset": 5_000_000, "duration": 4_000_000, "text": "world"},
    ]


@pytest.fixture
def edge(monkeypatch):
    def install(*script):
        fake = Edge(*script)
        monkeypatch.setattr(voice.edge_tts, "Communicate", fake)
        return fake

    async def no_wait(seconds):
        return None

    monkeypatch.setattr(voice, "sleep", no_wait)
    return install


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- success
def test_good_audio_is_saved_checked_and_timed(edge, mp3_bytes, tmp_path):
    fake = edge(good(mp3_bytes))
    out = tmp_path / "a" / "scene.mp3"
    words = run(synthesize("Hello world", VOICE, out, "+10%", "+5Hz"))
    assert out.read_bytes() == mp3_bytes
    assert [(w.text, w.start, w.end) for w in words] == [("Hello", 0.0, 0.4), ("world", 0.5, 0.9)]
    assert fake.calls == [{"text": "Hello world", "voice": VOICE, "rate": "+10%", "pitch": "+5Hz"}]


def test_what_is_sent_has_no_emoji_or_markdown_but_the_words_stay(edge, mp3_bytes, tmp_path):
    fake = edge(good(mp3_bytes))
    run(synthesize("# Big **news** 🎉 today_ `now`", VOICE, tmp_path / "s.mp3"))
    assert fake.calls[0]["text"] == "Big news today now"
    keep = "Café 日本 snake_case 3 > 2 & more 3*4 ©™ #tag नमस्ते"
    assert speakable(keep) == keep
    assert speakable("Hi 👩\u200d👩\u200d👧 1\ufe0f\u20e3 ✔ ok") == "Hi 1 ok"
    # a joiner inside a word is part of the word (Hindi, Persian) and stays
    assert speakable("क्\u200dष نمی\u200cخواهم") == "क्\u200dष نمی\u200cخواهم"
    assert has_words("...!?") is False and has_words("🎬") is False and has_words("٣") is True


# ---------------------------------------------------------------- no audio
def test_no_audio_is_retried_once_then_explained(edge, tmp_path):
    fake = edge(edge_errors.NoAudioReceived("No audio was received. Please verify..."))
    out = tmp_path / "s.mp3"
    with pytest.raises(VoiceError) as err:
        run(synthesize("Hello there", VOICE, out))
    text = str(err.value)
    assert len(fake.calls) == voice.NOAUDIO_ATTEMPTS == 2  # (same text again rarely helps)
    assert "answered with no audio" in text and VOICE in text and "11 characters" in text
    assert "tried 2 times" in text and "audio received 0 bytes" in text
    assert not out.exists()  # nothing half-written is left behind
    assert not list(tmp_path.glob("*"))


def test_a_busy_moment_is_survived(edge, mp3_bytes, tmp_path):
    fake = edge(edge_errors.NoAudioReceived("empty"), good(mp3_bytes))
    run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
    assert len(fake.calls) == 2


def test_empty_or_fake_audio_is_never_accepted(edge, mp3_bytes, tmp_path):
    out = tmp_path / "s.mp3"
    edge([{"type": "audio", "data": b""}])  # the service "answered" with nothing
    with pytest.raises(VoiceError, match="answered with no audio"):
        run(synthesize("Hello world", VOICE, out))
    assert not out.exists()
    edge([{"type": "audio", "data": b"<html>Service unavailable</html>" * 20}])
    with pytest.raises(VoiceError, match="answered with no audio"):
        run(synthesize("Hello world", VOICE, out))
    assert not out.exists()
    edge([{"type": "audio", "data": mp3_bytes[:100]}])  # far too short to be speech
    with pytest.raises(VoiceError, match="answered with no audio"):
        run(synthesize("Hello world", VOICE, out))


def test_check_audio_directly(tmp_path, mp3_bytes):
    ok = tmp_path / "ok.mp3"
    ok.write_bytes(mp3_bytes)
    check_audio(ok)
    assert ok.exists()
    with_tag = tmp_path / "tag.mp3"
    with_tag.write_bytes(b"ID3" + b"\x00" * 300)
    check_audio(with_tag)
    missing = tmp_path / "nothing.mp3"
    with pytest.raises(VoiceError):
        check_audio(missing)


# ---------------------------------------------------------------- bad voice / bad text
def test_a_bad_voice_name_never_reaches_the_service(edge, tmp_path):
    fake = edge([])
    for bad in ("", "Guy", "en-US-Guy", "ur-PK-Asad;rm", "eleven"):
        with pytest.raises(VoiceError, match="isn't a Microsoft voice name"):
            run(synthesize("Hello", bad, tmp_path / "s.mp3"))
    assert fake.calls == []
    # a well-formed name that was retired is only found out by the service: it says so
    gone = edge(edge_errors.NoAudioReceived("x"))
    with pytest.raises(VoiceError, match="en-US-GoneNeural"):
        run(synthesize("Hello", "en-US-GoneNeural", tmp_path / "s.mp3"))
    assert len(gone.calls) == 2


def test_real_microsoft_voice_names_are_accepted():
    for name in ("en-US-GuyNeural", "zh-CN-liaoning-XiaoniNeural", "iu-Latn-CA-SiqiniqNeural",
                 "en-US-AvaMultilingualNeural", "fil-PH-AngeloNeural", "sr-RS-NicholasNeural",
                 "en-US-Andrew:DragonHDLatestNeural", "ur-PK-UzmaNeural"):  # fmt: skip
        assert voice.EDGE_VOICE.match(name), name


def test_text_with_nothing_to_say_is_refused_before_asking(edge, tmp_path):
    fake = edge([])
    for text in ("🎬🎬", "...", "***", "—", "  \n "):
        with pytest.raises(VoiceError, match="nothing to read aloud"):
            run(synthesize(text, VOICE, tmp_path / "s.mp3"))
    assert fake.calls == []


# ---------------------------------------------------------------- provider trouble
def test_network_timeouts_and_odd_answers_are_explained(edge, tmp_path):
    for error in (aiohttp.ClientConnectionError("down"), TimeoutError(),
                  edge_errors.WebSocketError("boom")):  # fmt: skip
        fake = edge(error)
        with pytest.raises(VoiceError, match="Can't get an answer from Microsoft"):
            run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
        assert len(fake.calls) == voice.TRANSIENT_ATTEMPTS == 4
    for error in (edge_errors.UnexpectedResponse("odd"), edge_errors.UnknownResponse("odd")):
        fake = edge(error)
        with pytest.raises(VoiceError, match="refused the request"):
            run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
        assert len(fake.calls) == 1  # (a response we don't understand will not change)


def test_addresses_are_not_echoed(edge, tmp_path):
    secret = "wss://speech.platform.bing.com/x?TrustedClientToken=abc&Sec-MS-GEC=DEADBEEF"
    edge(edge_errors.WebSocketError(f"403, url={secret}"))
    with pytest.raises(VoiceError) as err:
        run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
    assert "DEADBEEF" not in str(err.value) and "<address>" in str(err.value)


# ---------------------------------------------------------------- ElevenLabs
class FakeClient:
    reply: tuple[int, dict] = (200, {})
    seen: dict = {}

    def __init__(self, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def post(self, url, params=None, headers=None, json=None):
        FakeClient.seen = {"url": url, "headers": headers}
        import httpx

        status, body = FakeClient.reply
        return httpx.Response(status, json=body, request=httpx.Request("POST", url))


def test_elevenlabs_audio_is_decoded_checked_and_timed(monkeypatch, mp3_bytes, tmp_path):
    body = {
        "audio_base64": base64.b64encode(mp3_bytes).decode(),
        "alignment": {
            "characters": list("Hi yo"),
            "character_start_times_seconds": [0, 0.1, 0.2, 0.3, 0.4],
            "character_end_times_seconds": [0.1, 0.2, 0.3, 0.4, 0.5],
        },
    }
    monkeypatch.setattr(elevenlabs.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "elevenlabs_api_key", KEY)
    FakeClient.reply = (200, body)
    out = tmp_path / "e.mp3"
    words = run(synthesize("Hi yo", "eleven:voice123", out))
    assert [w.text for w in words] == ["Hi", "yo"] and out.read_bytes() == mp3_bytes


@pytest.mark.parametrize("body", [{}, {"audio_base64": ""}, {"audio_base64": "!!not base64!!"}])
def test_elevenlabs_without_audio_is_an_error(monkeypatch, tmp_path, body):
    monkeypatch.setattr(elevenlabs.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "elevenlabs_api_key", KEY)
    FakeClient.reply = (200, body)
    with pytest.raises(ElevenLabsError, match="sent no audio"):
        run(synthesize("Hi yo", "eleven:voice123", tmp_path / "e.mp3"))
    assert not (tmp_path / "e.mp3").exists()


def test_elevenlabs_key_and_voice_problems(monkeypatch, tmp_path):
    monkeypatch.setattr(elevenlabs.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "elevenlabs_api_key", KEY)
    FakeClient.reply = (401, {"detail": {"message": "invalid api key"}})
    with pytest.raises(ElevenLabsError, match="didn't accept the API key") as err:
        run(synthesize("Hi yo", "eleven:voice123", tmp_path / "e.mp3"))
    assert KEY not in str(err.value)
    FakeClient.reply = (404, {"detail": {"message": "A voice with this id was not found"}})
    with pytest.raises(ElevenLabsError, match="404.*not found"):
        run(synthesize("Hi yo", "eleven:nope", tmp_path / "e.mp3"))
    monkeypatch.setattr(settings, "elevenlabs_api_key", "")
    with pytest.raises(ElevenLabsError, match="Add your ElevenLabs API key"):
        run(synthesize("Hi yo", "eleven:voice123", tmp_path / "e.mp3"))


# ---------------------------------------------------------------- through the app
@pytest.fixture
def app_client(tmp_path, monkeypatch, edge):
    app.dependency_overrides[get_store] = lambda: ProjectStore(tmp_path / "projects")
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    client = TestClient(app)
    client.post("/api/projects", json={"title": "Voice Probe"})
    yield client
    app.dependency_overrides.clear()


def test_voiceover_tells_which_scene_and_why(app_client, edge, mp3_bytes):
    app_client.put("/api/projects/voice-probe/script", json={"text": "First scene.\n\nSecond."})
    edge(edge_errors.NoAudioReceived("No audio was received. Please verify that your parameters"))
    res = app_client.post("/api/projects/voice-probe/voiceover", json={"voice": VOICE})
    assert res.status_code == 502
    detail = res.json()["detail"]
    assert "Scene 1:" in detail and "Scene 2:" in detail and VOICE in detail  # all of them
    assert "Reword or remove" in detail
    assert "Please verify that your parameters" not in detail  # (not the vague library text)


def test_voiceover_refuses_a_symbols_only_scene_before_calling_anyone(app_client, edge):
    app_client.put("/api/projects/voice-probe/script", json={"text": "Real words here.\n\n🎬🎬🎬"})
    fake = edge([])
    res = app_client.post("/api/projects/voice-probe/voiceover", json={"voice": VOICE})
    assert res.status_code == 400 and "Scene 2 has nothing to read aloud" in res.json()["detail"]
    assert fake.calls == []


def test_a_good_voiceover_makes_real_audio_files(app_client, edge, mp3_bytes, tmp_path):
    app_client.put(
        "/api/projects/voice-probe/script", json={"text": "Hello world.\n\nHello world."}
    )
    edge(good(mp3_bytes))
    res = app_client.post("/api/projects/voice-probe/voiceover", json={"voice": VOICE})
    assert res.status_code == 200, res.text
    project = res.json()
    assert project["audio"] == "audio/voice.mp3" and project["audio_duration"] > 1.5
    voice_file = tmp_path / "projects" / "voice-probe" / "audio" / "voice.mp3"
    assert voice_file.stat().st_size > 1000
    words = json.loads((voice_file.parent / "words.json").read_text())
    assert [w["text"] for w in words] == ["Hello", "world"] * 2 and words[2]["scene"] == 2


def test_preview_reports_the_real_reason_and_leaves_no_file(app_client, edge, tmp_path):
    edge(edge_errors.NoAudioReceived("empty"))
    res = app_client.get(f"/api/voices/{VOICE}/preview")
    assert res.status_code == 502 and "no audio" in res.json()["detail"]
    previews = tmp_path / "cache" / "voice_previews"
    assert not previews.exists() or not list(Path(previews).glob("*.mp3"))


def test_eleven_errors_reach_the_page_unchanged(app_client, monkeypatch):
    app_client.put("/api/projects/voice-probe/script", json={"text": "Hello world."})
    monkeypatch.setattr(elevenlabs.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "elevenlabs_api_key", KEY)
    FakeClient.reply = (401, {"detail": "bad"})
    res = app_client.post("/api/projects/voice-probe/voiceover", json={"voice": "eleven:abc"})
    assert res.status_code == 502 and "didn't accept the API key" in res.json()["detail"]
    assert KEY not in res.text


def test_requests_that_can_never_work_are_input_errors(edge, tmp_path):
    """Autopilot retries service hiccups but stops at once on ValueError (a problem to fix)."""
    edge([])
    with pytest.raises(ValueError):
        run(synthesize("Hello", "Guy", tmp_path / "s.mp3"))
    with pytest.raises(ValueError):
        run(synthesize("🎬", VOICE, tmp_path / "s.mp3"))
    assert issubclass(voice.VoiceInputError, VoiceError)
    assert not issubclass(VoiceError, ValueError)  # (a service failure may be tried again)


def test_eleven_scene_errors_name_the_scene(app_client, monkeypatch):
    app_client.put("/api/projects/voice-probe/script", json={"text": "Hello world."})
    monkeypatch.setattr(elevenlabs.httpx, "AsyncClient", FakeClient)
    monkeypatch.setattr(settings, "elevenlabs_api_key", KEY)
    FakeClient.reply = (200, {})
    res = app_client.post("/api/projects/voice-probe/voiceover", json={"voice": "eleven:abc"})
    assert res.status_code == 502 and res.json()["detail"].startswith("Scene 1: ElevenLabs")


def test_a_preview_is_finished_before_it_is_visible(app_client, edge, mp3_bytes, tmp_path):
    edge(good(mp3_bytes))
    res = app_client.get(f"/api/voices/{VOICE}/preview")
    assert res.status_code == 200 and res.content == mp3_bytes
    folder = tmp_path / "cache" / "voice_previews"
    assert [p.suffix for p in folder.iterdir()] == [".mp3"]
    assert not list(folder.glob("*.part.mp3"))  # no leftovers
