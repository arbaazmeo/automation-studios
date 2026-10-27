import pytest
from fastapi.testclient import TestClient

from studio import voiceover
from studio.api.main import app
from studio.api.projects import get_store
from studio.projects import ProjectStore
from tests.conftest import fake_synthesize


@pytest.fixture
def client(tmp_path, monkeypatch):
    app.dependency_overrides[get_store] = lambda: ProjectStore(tmp_path / "projects")
    monkeypatch.setattr(voiceover, "synthesize", fake_synthesize)
    client = TestClient(app)
    client.post("/api/projects", json={"title": "Api Voice"})
    yield client
    app.dependency_overrides.clear()


def test_list_voices_includes_urdu(client):
    ids = [v["id"] for v in client.get("/api/voices").json()]
    assert "en-US-GuyNeural" in ids
    assert "ur-PK-AsadNeural" in ids


def test_unknown_voice_preview(client):
    assert client.get("/api/voices/xx-Nobody/preview").status_code == 404


def test_script_then_voiceover_then_download(client):
    script = client.put(
        "/api/projects/api-voice/script", json={"text": "One two.\n\nThree four five."}
    )
    assert script.status_code == 200
    assert len(script.json()["scenes"]) == 2

    made = client.post("/api/projects/api-voice/voiceover", json={"voice": "en-GB-RyanNeural"})
    assert made.status_code == 200
    project = made.json()
    assert project["audio"] == "audio/voice.mp3"
    assert project["scenes"][1]["start"] == pytest.approx(0.8, abs=0.08)

    audio = client.get("/api/projects/api-voice/files/audio/voice.mp3")
    assert audio.status_code == 200
    assert len(audio.content) > 1000


def test_voiceover_errors(client):
    assert client.post("/api/projects/api-voice/voiceover", json={}).status_code == 400
    bad_rate = client.post("/api/projects/api-voice/voiceover", json={"rate": "fast"})
    assert bad_rate.status_code == 422
    assert client.put("/api/projects/api-voice/script", json={"text": ""}).status_code == 400
    assert client.post("/api/projects/nope/voiceover", json={}).status_code == 404


def test_voice_service_failure_is_reported(client, monkeypatch):
    async def broken(*args):
        raise ConnectionError("no internet")

    monkeypatch.setattr(voiceover, "synthesize", broken)
    client.put("/api/projects/api-voice/script", json={"text": "Hello there."})
    response = client.post("/api/projects/api-voice/voiceover", json={})
    assert response.status_code == 502
    assert "no internet" in response.json()["detail"]


def test_files_cannot_escape_the_project(client):
    assert client.get("/api/projects/api-voice/files/project.json").status_code == 200
    assert client.get("/api/projects/api-voice/files/../../secret.txt").status_code == 404
    assert client.get("/api/projects/api-voice/files/%2e%2e/%2e%2e/x").status_code == 404
    assert client.get("/api/projects/api-voice/files/audio/missing.mp3").status_code == 404
