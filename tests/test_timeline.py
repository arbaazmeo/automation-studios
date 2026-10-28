import subprocess

import pytest
from fastapi.testclient import TestClient

from studio.api.main import app
from studio.api.projects import get_store
from studio.captions import load_words
from studio.models import AudioClip, Overlay, Scene
from studio.render import render_project
from studio.timeline import TimelineEdit, TimelineError, apply_edit, waveform
from studio.voice import Word
from tests.test_audio import tone
from tests.test_captions import project_store  # noqa: F401  (fixture)


def edit_of(project, **changes):
    data = {"scenes": project.scenes, "audio_clips": project.audio_clips, **changes}
    return TimelineEdit(**data)


def test_moving_and_splitting_scenes(project_store):  # noqa: F811
    project = project_store.load("caps")
    a, b = project.scenes
    # split scene 1 at 0.8s (same picture twice) and move scene 2 to 2.0s
    scenes = [
        a,
        a.model_copy(update={"start": 0.8, "text": ""}),
        b.model_copy(update={"start": 2.0}),
    ]
    saved = apply_edit(project_store, "caps", edit_of(project, scenes=scenes))
    assert [s.start for s in saved.scenes] == [0, 0.8, 2.0]
    assert saved.scenes[1].media == a.media
    assert project_store.load("caps").scenes == saved.scenes

    # the edited project still renders
    folder = project_store.folder("caps")
    video = render_project(saved, folder, "16:9", "preview", size=(160, 90), fps=10, encoder="x264")
    assert video.is_file()


def test_first_scene_always_starts_at_zero(project_store):  # noqa: F811
    project = project_store.load("caps")
    scenes = [project.scenes[0].model_copy(update={"start": 0.4}), project.scenes[1]]
    assert apply_edit(project_store, "caps", edit_of(project, scenes=scenes)).scenes[0].start == 0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"start": 0.1}, "too short"),
        ({"start": 2.95}, "end of the voiceover"),
        ({"media": "../../secret.png"}, "isn't in this project"),
        ({"media": "images/missing.png"}, "isn't in this project"),
        ({"transition": "teleport"}, "unknown transition"),
        ({"motion": "spin-forever"}, "unknown motion"),
    ],
)
def test_bad_edits_are_refused_and_nothing_is_saved(project_store, change, message):  # noqa: F811
    before = project_store.load("caps")
    scenes = [before.scenes[0], before.scenes[1].model_copy(update=change)]
    with pytest.raises(TimelineError, match=message):
        apply_edit(project_store, "caps", edit_of(before, scenes=scenes))
    assert project_store.load("caps").scenes == before.scenes


def test_sound_clips_must_be_in_the_project(project_store):  # noqa: F811
    project = project_store.load("caps")
    clip = AudioClip(path="audio/music/nothing.mp3")
    with pytest.raises(TimelineError, match="isn't in this project"):
        apply_edit(project_store, "caps", edit_of(project, audio_clips=[clip]))


def test_caption_words_are_cleaned_and_saved(project_store):  # noqa: F811
    project = project_store.load("caps")
    words = [
        Word(text="world", start=1.0, end=1.4),
        Word(text="Hello", start=0.2, end=0.6),
        Word(text="  ", start=0.7, end=0.8),  # emptied word → removed
        Word(text="late", start=2.9, end=9.0),  # clamped to the voiceover's end
    ]
    apply_edit(project_store, "caps", edit_of(project, words=words, voice_volume=0.8))
    saved = load_words(project_store, "caps")
    assert [w.text for w in saved] == ["Hello", "world", "late"]
    assert saved[-1].end == pytest.approx(project.audio_duration, abs=0.001)
    assert project_store.load("caps").voice_volume == 0.8
    srt = (project_store.folder("caps") / "captions" / "captions.srt").read_text("utf-8")
    assert "Hello world" in srt

    # words=None leaves the captions alone
    apply_edit(project_store, "caps", edit_of(project))
    assert len(load_words(project_store, "caps")) == 3


def test_waveform(project_store, tmp_path):  # noqa: F811
    folder = project_store.folder("caps")
    tone(folder / "audio" / "beep.wav", 2, silent_after=1)
    data = waveform(folder, "audio/beep.wav")
    assert abs(data["duration"] - 2) < 0.05 and data["per_second"] == 50
    assert len(data["peaks"]) == pytest.approx(100, abs=2)
    assert max(data["peaks"][:45]) == 100 and max(data["peaks"][55:]) == 0  # loud, then silent
    assert waveform(folder, "audio/beep.wav") == data  # cached
    with pytest.raises(TimelineError):
        waveform(folder, "../../outside.wav")


def test_timeline_api(project_store):  # noqa: F811
    app.dependency_overrides[get_store] = lambda: project_store
    client = TestClient(app)
    try:
        folder = project_store.folder("caps")
        tone(folder / "audio" / "song.wav", 4)
        project = project_store.load("caps")
        project.audio_clips = [AudioClip(path="audio/song.wav", name="Song")]
        project_store.save(project)

        data = client.get("/api/projects/caps/timeline").json()
        assert data["durations"] == {"audio/song.wav": pytest.approx(4, abs=0.05)}
        assert data["words"] == [] and len(data["project"]["scenes"]) == 2

        body = {
            "scenes": data["project"]["scenes"],
            "audio_clips": [{**data["project"]["audio_clips"][0], "start": 1.5}],
            "words": [{"text": "Hi", "start": 0.1, "end": 0.4}],
        }
        saved = client.put("/api/projects/caps/timeline", json=body).json()
        assert (
            saved["project"]["audio_clips"][0]["start"] == 1.5 and saved["words"][0]["text"] == "Hi"
        )

        body["scenes"][1]["start"] = 0.05
        refused = client.put("/api/projects/caps/timeline", json=body)
        assert refused.status_code == 400 and "too short" in refused.json()["detail"]

        wave = client.get("/api/projects/caps/waveform", params={"path": "audio/song.wav"})
        assert wave.status_code == 200 and wave.json()["peaks"]
        assert client.get("/api/projects/caps/waveform", params={"path": "../x"}).status_code == 404

        image = folder / "images" / "a.png"
        uploaded = client.post(
            "/api/projects/caps/media-file", files={"file": ("new pic.png", image.read_bytes())}
        ).json()
        assert (
            uploaded["path"].startswith("images/manual-") and (folder / uploaded["path"]).is_file()
        )
        bad = client.post("/api/projects/caps/media-file", files={"file": ("x.exe", b"MZ")})
        assert bad.status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_scene_model_still_rejects_duplicates(project_store):  # noqa: F811
    project = project_store.load("caps")
    scenes = [project.scenes[0], Scene(start=1.5), Scene(start=1.5)]
    with pytest.raises(TimelineError):
        apply_edit(project_store, "caps", edit_of(project, scenes=scenes))


def test_tone_helper_makes_audio(tmp_path):
    tone(tmp_path / "t.wav", 0.5)
    out = subprocess.run(["ffprobe", "-v", "error", str(tmp_path / "t.wav")], check=False)
    assert out.returncode == 0


def test_overlays_are_saved_checked_and_left_alone(project_store):  # noqa: F811
    project = project_store.load("caps")
    layer = Overlay(media="images/a.png", start=1, duration=1.5)
    saved = apply_edit(project_store, "caps", edit_of(project, overlays=[layer]))
    assert saved.overlays == [layer]
    # overlays=None (an older page) keeps them
    assert apply_edit(project_store, "caps", edit_of(project)).overlays == [layer]
    for bad, message in [
        (layer.model_copy(update={"media": "../x.png"}), "isn't in this project"),
        (layer.model_copy(update={"start": 9}), "after the end"),
    ]:
        with pytest.raises(TimelineError, match=message):
            apply_edit(project_store, "caps", edit_of(project, overlays=[bad]))


def test_media_list_and_ratio_changes(project_store):  # noqa: F811
    app.dependency_overrides[get_store] = lambda: project_store
    client = TestClient(app)
    try:
        folder = project_store.folder("caps")
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=64x36:r=10",
             "-t", "2", "-pix_fmt", "yuv420p", str(folder / "images" / "clip.mp4")],
            check=True,
        )  # fmt: skip
        (folder / "images" / "notes.txt").write_text("not media")
        media = client.get("/api/projects/caps/media").json()
        assert [m["path"] for m in media] == ["images/a.png", "images/b.png", "images/clip.mp4"]
        assert media[2]["kind"] == "video" and media[2]["duration"] == pytest.approx(2, abs=0.1)

        project = project_store.load("caps")
        project.overlays = [Overlay(media="images/clip.mp4", start=0, duration=1)]
        project_store.save(project)
        assert "images/clip.mp4" in client.get("/api/projects/caps/timeline").json()["durations"]

        changed = client.patch("/api/projects/caps", json={"formats": ["9:16", "16:9", "9:16"]})
        assert changed.json()["formats"] == ["9:16", "16:9"]
        assert client.patch("/api/projects/caps", json={"formats": []}).status_code == 422
    finally:
        app.dependency_overrides.clear()
