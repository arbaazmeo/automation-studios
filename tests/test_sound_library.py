import subprocess

import pytest
from fastapi.testclient import TestClient

from studio.api.main import app
from studio.api.projects import get_store
from studio.config import settings
from studio.media import probe_duration
from studio.projects import ProjectStore
from studio.sound_library import MUSIC, SFX, SOUNDS_BY_ID, sound_file


def _peak_db(path):
    out = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    ).stderr  # fmt: skip
    return float(out.split("max_volume:")[1].split("dB")[0])


@pytest.mark.parametrize("sound", SFX, ids=lambda s: s.id)
def test_every_sound_effect_is_made_and_audible(tmp_path, sound):
    path = sound_file(sound.id, tmp_path)
    assert abs(probe_duration(path) - sound.duration) < 0.15
    assert -20 < _peak_db(path) <= 0


@pytest.mark.parametrize("sound_id", ["suspense-pulse", "lofi-chill"])
def test_music_beds_loop_at_their_length(tmp_path, sound_id):
    sound = SOUNDS_BY_ID[sound_id]
    path = sound_file(sound_id, tmp_path)
    assert abs(probe_duration(path) - sound.duration) < 0.15
    assert _peak_db(path) > -12  # normalised, not silent


def test_sounds_are_made_once(tmp_path):
    first = sound_file("pop", tmp_path)
    stamp = first.stat().st_mtime_ns
    assert sound_file("pop", tmp_path).stat().st_mtime_ns == stamp


def test_catalogue_is_complete():
    assert len(MUSIC) >= 8 and len(SFX) >= 20
    assert len({s.id for s in MUSIC + SFX}) == len(MUSIC + SFX)


def test_builtin_sound_api(tmp_path):
    store = ProjectStore(tmp_path / "projects")
    store.create("Sounds")
    app.dependency_overrides[get_store] = lambda: store
    client = TestClient(app)
    try:
        listed = client.get("/api/sounds?kind=sfx").json()
        assert {s["kind"] for s in listed} == {"sfx"} and len(listed) == len(SFX)

        audio = client.get("/api/sounds/whoosh/audio")
        assert audio.status_code == 200 and audio.headers["content-type"] == "audio/mpeg"
        assert (settings.cache_dir / "sounds").is_dir()
        assert client.get("/api/sounds/nope/audio").status_code == 404

        project = client.post(
            "/api/projects/sounds/audio-clips/builtin", json={"id": "whoosh", "start": 2}
        ).json()
        clip = project["audio_clips"][0]
        assert clip["kind"] == "sfx" and clip["name"] == "Whoosh" and clip["start"] == 2
        assert clip["credit"] is None and clip["loop"] is False
        assert (store.folder("sounds") / clip["path"]).is_file()
        missing = client.post("/api/projects/sounds/audio-clips/builtin", json={"id": "nope"})
        assert missing.status_code == 404
    finally:
        app.dependency_overrides.clear()
