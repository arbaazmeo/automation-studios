import asyncio
import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from studio import elevenlabs, voice_catalog, voiceover
from studio.api import settings_api
from studio.api import voices as voices_api
from studio.api.main import app
from studio.config import settings
from studio.projects import ProjectStore
from studio.voice_catalog import all_voices, detect_language, suggest_voices
from tests.conftest import fake_synthesize, make_silence

EDGE_ITEMS = [
    {"ShortName": "en-US-AndrewNeural", "Gender": "Male", "Locale": "en-US",
     "FriendlyName": "Microsoft Andrew Online (Natural) - English (United States)",
     "VoiceTag": {"ContentCategories": ["Conversation"], "VoicePersonalities": ["Warm"]}},
    {"ShortName": "en-GB-SoniaNeural", "Gender": "Female", "Locale": "en-GB",
     "FriendlyName": "Microsoft Sonia Online (Natural) - English (United Kingdom)"},
    {"ShortName": "es-ES-AlvaroNeural", "Gender": "Male", "Locale": "es-ES",
     "FriendlyName": "Microsoft Alvaro Online (Natural) - Spanish (Spain)"},
    {"ShortName": "es-MX-DaliaNeural", "Gender": "Female", "Locale": "es-MX",
     "FriendlyName": "Microsoft Dalia Online (Natural) - Spanish (Mexico)"},
    {"ShortName": "ur-PK-UzmaNeural", "Gender": "Female", "Locale": "ur-PK",
     "FriendlyName": "Microsoft Uzma Online (Natural) - Urdu (Pakistan)"},
    {"ShortName": "en-US-AvaMultilingualNeural", "Gender": "Female", "Locale": "en-US",
     "FriendlyName": "Microsoft AvaMultilingual Online (Natural) - English (United States)"},
]  # fmt: skip


@pytest.fixture
def online(monkeypatch):
    async def fake_list():
        return EDGE_ITEMS

    monkeypatch.setattr(voice_catalog.edge_tts, "list_voices", fake_list)


def test_catalogue_reads_and_caches_the_voice_list(online, monkeypatch):
    voices = asyncio.run(all_voices(settings.cache_dir))
    andrew = next(v for v in voices if v.id == "en-US-AndrewNeural")
    assert andrew.language == "English (United States)" and andrew.locale == "en-US"
    assert andrew.traits == ["Warm", "Conversation"] and andrew.name == "Andrew"
    ava = next(v for v in voices if v.id.startswith("en-US-Ava"))
    assert ava.multilingual and ava.name == "Ava Multilingual"
    # the second time it comes from the cache, even offline
    monkeypatch.setattr(voice_catalog.edge_tts, "list_voices", None)
    assert asyncio.run(all_voices(settings.cache_dir)) == voices


def test_catalogue_offline_falls_back_to_the_built_in_list():
    voices = asyncio.run(all_voices(settings.cache_dir))
    assert any(v.id == "ur-PK-AsadNeural" and v.locale == "ur-PK" for v in voices)


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("Ancient Romans loved a strange snack called dormice.", "en"),
        ("Los antiguos romanos comían lirones con miel.", "es"),
        ("قدیم رومی لوگ ایک عجیب ناشتہ پسند کرتے تھے۔", "ur"),
        ("प्राचीन रोम के लोग एक अजीब नाश्ता पसंद करते थे।", "hi"),
        ("كان الرومان القدماء يحبون وجبة غريبة.", "ar"),
        ("古代ローマ人は奇妙なおやつが大好きでした。", "ja"),
        ("古代罗马人喜欢一种奇怪的零食。", "zh"),
        ("Древние римляне любили странную закуску.", "ru"),
        ("Стародавні римляни їли їжу з медом.", "uk"),
        ("고대 로마인들은 이상한 간식을 좋아했습니다.", "ko"),
        ("12345 !!!", None),
    ],
)
def test_detect_language(text, code):
    assert detect_language(text) == code


def test_suggestions_prefer_the_main_accent_and_gender():
    voices = [voice_catalog._from_edge(i) for i in EDGE_ITEMS]
    spanish = [v.id for v in suggest_voices(voices, "es")]
    assert spanish == ["es-MX-DaliaNeural", "es-ES-AlvaroNeural"]
    english = suggest_voices(voices, "en", "Female")
    assert english[0].id == "en-US-AvaMultilingualNeural" and len(english) == 2
    assert suggest_voices(voices, "en")[0].id == "en-US-AndrewNeural"  # a favourite


@pytest.fixture
def client():
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_auto_voice_api(client, online):
    found = client.post("/api/voices/auto", json={"text": "Los romanos comían lirones."}).json()
    assert found["language"] == "es" and found["language_name"] == "Spanish"
    assert found["voices"][0]["id"] == "es-MX-DaliaNeural"
    unsure = client.post("/api/voices/auto", json={"text": "123"}).json()
    assert unsure["language"] is None and unsure["voices"] == []


def test_preview_with_your_own_text(client, monkeypatch):
    said = []

    async def fake(text, voice, path, *args):
        said.append((text, voice))
        return await fake_synthesize(text, voice, path)

    monkeypatch.setattr(voices_api, "synthesize", fake)
    ok = client.get("/api/voices/es-MX-DaliaNeural/preview")
    assert ok.status_code == 200 and said[-1][0].startswith("¡Hola!")
    client.get("/api/voices/es-MX-DaliaNeural/preview", params={"text": "Hola amigos"})
    assert said[-1] == ("Hola amigos", "es-MX-DaliaNeural")
    client.get("/api/voices/es-MX-DaliaNeural/preview", params={"text": "Hola amigos"})
    assert len(said) == 2  # reused
    assert client.get("/api/voices/xx-Nobody/preview").status_code == 404
    assert client.get("/api/voices/eleven:abc/preview").status_code == 400  # needs text


# ------------------------------------------------------------------ ElevenLabs


def test_words_from_alignment():
    text = "Hi there  you"
    alignment = {
        "characters": list(text),
        "character_start_times_seconds": [i * 0.1 for i in range(len(text))],
        "character_end_times_seconds": [i * 0.1 + 0.1 for i in range(len(text))],
    }
    words = elevenlabs.words_from_alignment(alignment)
    assert [(w.text, w.start, w.end) for w in words] == [
        ("Hi", 0.0, 0.2), ("there", 0.3, 0.8), ("you", 1.0, 1.3),
    ]  # fmt: skip


class FakeElevenLabs:
    """Answers like the ElevenLabs API, and remembers what it was asked."""

    def __init__(self, tmp_path):
        self.calls = []
        make_silence(tmp_path / "s.mp3", 0.5)
        self.mp3 = base64.b64encode((tmp_path / "s.mp3").read_bytes()).decode()

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        if request.headers.get("xi-api-key") != "good-key":
            return httpx.Response(401, json={"detail": {"message": "invalid key"}})
        path = request.url.path
        if path == "/v1/voices" and request.method == "GET":
            return httpx.Response(200, json={"voices": [{
                "voice_id": "v1", "name": "My Clone", "category": "cloned",
                "labels": {"gender": "male"}, "preview_url": "https://x/p.mp3"}]})  # fmt: skip
        if path == "/v1/voices/add":
            return httpx.Response(200, json={"voice_id": "new1"})
        if path == "/v1/text-to-voice/design":
            previews = [{"generated_voice_id": f"gen{i}", "audio_base_64": self.mp3}
                        for i in range(3)]  # fmt: skip
            return httpx.Response(200, json={"previews": previews})
        if path == "/v1/text-to-voice":
            return httpx.Response(200, json={"voice_id": "designed1", "name": "Narrator"})
        if path.endswith("/with-timestamps"):
            return httpx.Response(200, json={"audio_base64": self.mp3, "alignment": {
                "characters": list("Hi you"),
                "character_start_times_seconds": [0, .1, .2, .3, .4, .5],
                "character_end_times_seconds": [.1, .2, .3, .4, .5, .6]}})  # fmt: skip
        if request.method == "DELETE":
            return httpx.Response(200, json={})
        return httpx.Response(404, json={"detail": "not found"})


@pytest.fixture
def eleven(tmp_path, monkeypatch):
    fake = FakeElevenLabs(tmp_path)
    transport = httpx.MockTransport(fake)
    real_client = httpx.Client(transport=transport)
    monkeypatch.setattr(elevenlabs.httpx, "request", real_client.request)
    real_async = httpx.AsyncClient
    monkeypatch.setattr(
        elevenlabs.httpx, "AsyncClient", lambda **kw: real_async(transport=transport, **kw)
    )
    monkeypatch.setattr(settings, "elevenlabs_api_key", "good-key")
    return fake


def test_clone_needs_consent_and_a_key(client, eleven, tmp_path, monkeypatch):
    make_silence(tmp_path / "me.mp3", 1)
    files = [("files", ("me.mp3", (tmp_path / "me.mp3").read_bytes(), "audio/mpeg"))]
    refused = client.post("/api/voices/clone", data={"name": "Me", "consent": "false"}, files=files)
    assert refused.status_code == 400 and "permission" in refused.json()["detail"]
    assert eleven.calls == []

    made = client.post("/api/voices/clone", data={"name": "Me", "consent": "true"}, files=files)
    assert made.status_code == 200, made.text
    assert made.json()["id"] == "eleven:new1" and made.json()["provider"] == "elevenlabs"
    assert b'name="name"' in eleven.calls[-1].content

    monkeypatch.setattr(settings, "elevenlabs_api_key", "wrong")
    bad = client.post("/api/voices/clone", data={"name": "Me", "consent": "true"}, files=files)
    assert bad.status_code == 400 and "API key" in bad.json()["detail"]


def test_design_then_save(client, eleven):
    made = client.post(
        "/api/voices/design", json={"description": "An old British storyteller, warm and slow"}
    )
    assert made.status_code == 200, made.text
    previews = made.json()["previews"]
    assert len(previews) == 3
    assert client.get(previews[0]["url"]).status_code == 200
    sent = json.loads(eleven.calls[-1].content)
    assert sent["auto_generate_text"] is True

    saved = client.post("/api/voices/design/save", json={
        "name": "Narrator", "description": "old storyteller", "generated_id": "gen1"})  # fmt: skip
    assert saved.json()["id"] == "eleven:designed1"
    assert client.get("/api/voices/design/..%2Fsecret.mp3").status_code == 404


def test_voice_list_includes_your_elevenlabs_voices(client, eleven):
    voices = client.get("/api/voices").json()
    assert voices[0]["id"] == "eleven:v1" and voices[0]["gender"] == "Male"
    assert any(v["id"] == "en-US-GuyNeural" for v in voices)
    assert client.delete("/api/voices/eleven:v1").status_code == 200
    assert client.delete("/api/voices/en-US-GuyNeural").status_code == 400


def test_voiceover_with_an_elevenlabs_voice(eleven, tmp_path):
    store = ProjectStore(tmp_path / "projects")
    store.create("Eleven")
    voiceover.set_script(store, "eleven", "Hi you.\n\nHi you.")
    project = asyncio.run(voiceover.generate_voiceover(store, "eleven", voice="eleven:v1"))
    assert project.voice == "eleven:v1" and project.audio
    assert project.scenes[1].start > 0
    tts = [c for c in eleven.calls if c.url.path.endswith("/with-timestamps")]
    assert len(tts) == 2 and json.loads(tts[0].content)["text"] == "Hi you."


def test_pitch_is_saved_and_checked(tmp_path):
    store = ProjectStore(tmp_path / "projects")
    store.create("Pitch")
    voiceover.set_script(store, "pitch", "Hello there.")
    project = asyncio.run(
        voiceover.generate_voiceover(store, "pitch", pitch="-10Hz", synth=fake_synthesize)
    )
    assert project.voice_pitch == "-10Hz"
    with pytest.raises(ValueError):
        asyncio.run(
            voiceover.generate_voiceover(store, "pitch", pitch="low", synth=fake_synthesize)
        )


# ------------------------------------------------------------------ settings


def test_keys_are_saved_to_env_but_never_shown(client, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    # keys set in Windows' own environment variables would also count as "set"
    for name in [*settings_api.KEYS.values(), "STUDIO_FREE_ONLY"]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(settings_api, "ENV_FILE", tmp_path / ".env")
    (tmp_path / ".env").write_text("# my notes\nGROQ_API_KEY=old\nSTUDIO_PORT=7870\n", "utf-8")
    try:
        status = client.put("/api/settings/keys", json={"groq": "gsk_new", "elevenlabs": "el_1"})
        assert status.json() == {"anthropic": False, "gemini": False, "groq": True,
                                 "elevenlabs": True, "youtube": False, "cloudflare": False,
                                 "cloudflare_account": False, "pollinations": False,
                                "gateway": False, "youtube_client_id": False,
                                "youtube_client_secret": False}  # fmt: skip
        assert "gsk_new" not in status.text
        text = (tmp_path / ".env").read_text("utf-8")
        assert "GROQ_API_KEY=gsk_new" in text and "ELEVENLABS_API_KEY=el_1" in text
        assert "# my notes" in text and "STUDIO_PORT=7870" in text and "old" not in text
        assert client.put("/api/settings/keys", json={"groq": "a b"}).status_code == 400
        cleared = client.put("/api/settings/keys", json={"groq": "", "elevenlabs": ""}).json()
        assert cleared["groq"] is False
        both = {"cloudflare": "cf_t", "cloudflare_account": "acc"}
        cf = client.put("/api/settings/keys", json=both)
        assert cf.json()["cloudflare"] and cf.json()["cloudflare_account"]
        # free mode: one switch, saved in .env too
        assert client.get("/api/settings/free-mode").json() == {"free_only": False}
        assert client.put("/api/settings/free-mode", json={"free_only": True}).json()["free_only"]
        assert "STUDIO_FREE_ONLY=true" in (tmp_path / ".env").read_text("utf-8")
    finally:
        (tmp_path / ".env").unlink()
        settings.groq_api_key = ""
        settings.free_only = False
        settings.cloudflare_api_key = settings.cloudflare_account_id = ""
