import re
import subprocess
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from studio.api import audio as audio_api
from studio.api.main import app
from studio.api.projects import get_store
from studio.mixing import build_mix, clip_length, credits_text
from studio.models import AudioClip, Project, Scene
from studio.projects import ProjectStore
from studio.render import RenderError, plan_render, render_project


def tone(path, seconds, freq=1000, silent_after=None):
    """A sine tone; optionally silent after `silent_after` seconds."""
    graph = f"sine=f={freq}:d={seconds}"
    if silent_after is not None:
        graph += f",volume='if(gte(t,{silent_after}),0,1)':eval=frame"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", graph, str(path)], check=True
    )


def band_level(video, start, end, freq):
    """Loudness (dB) of one frequency between two times of a video's soundtrack."""
    result = subprocess.run(
        ["ffmpeg", "-v", "info", "-i", str(video), "-vn", "-af",
         f"atrim={start}:{end},bandpass=f={freq}:width_type=q:w=8,astats",
         "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )  # fmt: skip
    levels = re.findall(r"RMS level dB: (-?[\d.]+|-inf)", result.stderr)
    return float(levels[-1]) if levels and levels[-1] != "-inf" else -120.0


@pytest.fixture
def project_folder(tmp_path):
    store = ProjectStore(tmp_path / "projects")
    store.create("Mix")
    folder = store.folder("mix")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=teal:s=160x90",
         "-frames:v", "1", str(folder / "images" / "a.png")],
        check=True,
    )  # fmt: skip
    # The "voice": a 440 Hz tone for 2 s, then 2 s of silence
    tone(folder / "audio" / "voice.mp3", 4, freq=440, silent_after=2)
    project = store.load("mix")
    project.audio, project.audio_duration = "audio/voice.mp3", 4.0
    project.scenes = [Scene(start=0, media="images/a.png")]
    store.save(project)
    return store


def test_clip_length(tmp_path):
    tone(tmp_path / "song.mp3", 3)
    looping = AudioClip(path="song.mp3", start=1)
    once = AudioClip(path="song.mp3", start=1, loop=False)
    trimmed = AudioClip(path="song.mp3", start=1, loop=False, offset=1, duration=5)
    assert clip_length(looping, tmp_path, total=10) == 9  # loops until the video ends
    assert clip_length(once, tmp_path, total=10) == pytest.approx(3, abs=0.06)
    assert clip_length(trimmed, tmp_path, total=10) == pytest.approx(2, abs=0.06)
    assert clip_length(AudioClip(path="song.mp3", start=12), tmp_path, total=10) == 0


def test_mix_without_music_is_just_the_voice():
    project = Project(slug="p", title="p", audio="audio/v.mp3", audio_duration=3)
    inputs, graph, out = build_mix(project, Path("."), 3)
    assert inputs == ["-i", str(Path("audio/v.mp3"))]  # "audio\\v.mp3" on Windows
    assert "amix" not in graph and out == "[aout]"


def test_music_ducks_under_the_voice(project_folder):
    store = project_folder
    folder = store.folder("mix")
    tone(folder / "audio" / "music.mp3", 4, freq=1000)
    project = store.load("mix")
    project.audio_clips = [AudioClip(path="audio/music.mp3", volume=0.5, fade_in=0, fade_out=0)]
    store.save(project)

    video = render_project(project, folder, "16:9", "preview", size=(160, 90), fps=10,
                           encoder="x264")  # fmt: skip

    while_speaking = band_level(video, 0.8, 1.8, 1000)
    in_the_pause = band_level(video, 2.8, 3.8, 1000)
    # the music is clearly quieter (at least 6 dB) while the voice talks
    assert in_the_pause - while_speaking > 6
    assert band_level(video, 0.8, 1.8, 440) > -40  # and the voice is still there


def test_sound_effect_starts_on_time(project_folder):
    store = project_folder
    folder = store.folder("mix")
    tone(folder / "audio" / "whoosh.mp3", 1, freq=3000)
    project = store.load("mix")
    project.audio_clips = [
        AudioClip(kind="sfx", path="audio/whoosh.mp3", start=2.5, volume=1, loop=False,
                  duck=False, fade_in=0, fade_out=0)
    ]  # fmt: skip
    store.save(project)

    video = render_project(project, folder, "16:9", "preview", size=(160, 90), fps=10,
                           encoder="x264")  # fmt: skip

    assert band_level(video, 1.0, 2.3, 3000) < -50  # nothing before 2.5 s
    assert band_level(video, 2.6, 3.4, 3000) > -30  # the effect plays from 2.5 s


def test_credits(project_folder):
    store = project_folder
    folder = store.folder("mix")
    tone(folder / "audio" / "music.mp3", 4)
    project = store.load("mix")
    project.audio_clips = [
        AudioClip(path="audio/music.mp3", credit='"Calm" by Ann, CC BY 4.0'),
        AudioClip(path="audio/music.mp3", credit='"Calm" by Ann, CC BY 4.0'),  # listed once
        AudioClip(path="audio/music.mp3"),  # CC0: no credit
    ]
    store.save(project)
    assert credits_text(project) == 'Music & sounds:\n• "Calm" by Ann, CC BY 4.0\n'
    render_project(project, folder, "16:9", "preview", size=(160, 90), fps=10, encoder="x264")
    assert "Ann" in (folder / "meta" / "credits.txt").read_text(encoding="utf-8")


def test_missing_music_file_is_explained(project_folder):
    project = project_folder.load("mix")
    project.audio_clips = [AudioClip(name="Lost song", path="audio/gone.mp3")]
    with pytest.raises(RenderError, match="Lost song"):
        plan_render(project, project_folder.folder("mix"), "16:9")


class FakeResponse:
    def __init__(self, payload, status=200):
        self.status_code, self._payload = status, payload

    def json(self):
        return self._payload


def test_audio_api(project_folder, tmp_path, monkeypatch):
    store = project_folder
    app.dependency_overrides[get_store] = lambda: store
    client = TestClient(app)
    try:
        tone(tmp_path / "my song.mp3", 3)
        with open(tmp_path / "my song.mp3", "rb") as f:
            added = client.post(
                "/api/projects/mix/audio-clips/upload",
                files={"file": ("my song.mp3", f, "audio/mpeg")},
                data={"kind": "music"},
            )
        assert added.status_code == 200
        clip = added.json()["audio_clips"][0]
        assert clip["path"] == "audio/music/my song.mp3"
        assert clip["loop"] is True and clip["duck"] is True

        bad = client.post(
            "/api/projects/mix/audio-clips/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
        )
        assert bad.status_code == 400

        changed = client.patch(
            f"/api/projects/mix/audio-clips/{clip['id']}",
            json={"volume": 0.4, "start": 1.5, "duration": 0},
        ).json()["audio_clips"][0]
        assert changed["volume"] == 0.4 and changed["start"] == 1.5
        assert changed["duration"] is None

        assert (
            client.patch("/api/projects/mix/mix", json={"voice_volume": 1.3}).json()["voice_volume"]
            == 1.3
        )

        # free library: search and add (the internet is replaced by fakes here)
        monkeypatch.setattr(httpx, "get", lambda *a, **k: FakeResponse({"results": [
            {"id": "a1", "title": "Calm", "creator": "Ann", "license": "by",
             "license_version": "4.0", "duration": 61000, "url": "https://x/calm.mp3",
             "attribution": '"Calm" by Ann is licensed under CC BY 4.0.'},
            {"id": "a2", "title": "Paid", "creator": "Bob", "license": "by-nc",
             "duration": 1000, "url": "https://x/paid.mp3"},
        ]}))  # fmt: skip
        found = client.get("/api/music/search", params={"q": "calm"}).json()
        assert [t["title"] for t in found] == ["Calm"]  # non-commercial licence left out
        assert found[0]["duration"] == 61 and "Ann" in found[0]["credit"]

        def fake_download(url, folder, name):
            folder.mkdir(parents=True, exist_ok=True)
            tone(folder / "calm.mp3", 2)
            return folder / "calm.mp3"

        monkeypatch.setattr(audio_api, "download", fake_download)
        library = client.post(
            "/api/projects/mix/audio-clips/library",
            json={"url": "https://x/calm.mp3", "title": "Calm", "credit": found[0]["credit"]},
        ).json()
        assert len(library["audio_clips"]) == 2
        assert "Ann" in client.get("/api/projects/mix/credits").json()["text"]

        removed = client.delete(f"/api/projects/mix/audio-clips/{clip['id']}").json()
        assert len(removed["audio_clips"]) == 1
        assert client.delete("/api/projects/mix/audio-clips/nope").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_library_falls_back_to_the_internet_archive(monkeypatch):
    from studio import music_library

    calls = []

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append(url)
        assert "AutomationStudios" in headers["User-Agent"]  # some sites refuse unnamed apps
        if "openverse" in url:
            raise httpx.ReadTimeout("The read operation timed out")
        if "advancedsearch" in url:
            return FakeResponse({"response": {"docs": [
                {"identifier": "calm-piano-01", "title": "Calm Piano", "creator": "Ann",
                 "licenseurl": "http://creativecommons.org/licenses/by/4.0/"},
                {"identifier": "old-song", "title": "Old Song", "creator": ["A", "B"],
                 "licenseurl": "http://creativecommons.org/publicdomain/mark/1.0/"},
                {"identifier": "nc-song", "title": "No", "creator": "C",
                 "licenseurl": "http://creativecommons.org/licenses/by-nc/4.0/"},
            ]}})  # fmt: skip
        if "metadata" in url:
            return FakeResponse({"files": [{"name": "cover.jpg"}, {"name": "Calm Piano.mp3"}]})
        raise AssertionError(url)

    monkeypatch.setattr(httpx, "get", fake_get)
    tracks = music_library.search("calm")

    assert sum("openverse" in c for c in calls) == 2  # tried twice before giving up
    assert [t.title for t in tracks] == ["Calm Piano", "Old Song"]  # non-commercial left out
    assert tracks[0].license == "by" and "Ann" in tracks[0].credit
    assert tracks[1].license == "pdm" and tracks[1].credit is None
    assert tracks[0].url == "/api/music/archive/calm-piano-01"
    assert music_library.archive_file_url("calm-piano-01").endswith("/calm-piano-01/Calm Piano.mp3")


def test_library_explains_when_everything_is_down(monkeypatch):
    from studio import music_library

    def down(*args, **kwargs):
        raise httpx.ConnectError("no internet")

    monkeypatch.setattr(httpx, "get", down)
    with pytest.raises(music_library.LibraryError, match="Upload my own"):
        music_library.search("calm")
    with pytest.raises(music_library.LibraryError, match="valid"):
        music_library.archive_file_url("../etc/passwd")
