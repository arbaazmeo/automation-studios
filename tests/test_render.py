import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from studio.api.main import app
from studio.api.projects import get_store
from studio.media import probe_duration
from studio.models import Project, Scene
from studio.projects import ProjectStore
from studio.render import RenderError, plan_render, render_project
from studio.voiceover import import_voiceover


def make_project(scenes, duration=10.0):
    return Project(slug="p", title="p", audio="audio/v.mp3", audio_duration=duration, scenes=scenes)


def frames_of(plan):
    return [(p.start, p.end, p.scenes, p.transition) for p in plan.pieces]


def test_plan_covers_every_frame_exactly(tmp_path):
    project = make_project([Scene(start=0), Scene(start=3), Scene(start=6.5)], duration=10)
    plan = plan_render(project, tmp_path, "16:9", "preview", transition_seconds=0.5)

    assert plan.total_frames == 240  # 10 s at 24 fps
    # pieces follow each other with no gaps or overlaps, from frame 0 to the end
    assert plan.pieces[0].start == 0
    assert plan.pieces[-1].end == 240
    for before, after in zip(plan.pieces, plan.pieces[1:], strict=False):
        assert before.end == after.start
    # each transition (12 frames = 0.5 s) ends exactly when its scene starts
    assert frames_of(plan) == [
        (0, 60, (0,), None),
        (60, 72, (0, 1), "fade"),
        (72, 144, (1,), None),
        (144, 156, (1, 2), "fade"),
        (156, 240, (2,), None),
    ]


def test_plan_first_picture_starts_at_zero(tmp_path):
    project = make_project([Scene(start=2), Scene(start=5)])
    plan = plan_render(project, tmp_path, "16:9", "preview")
    assert plan.pieces[0].start == 0
    assert plan.spans[0].first == 0


def test_plan_short_scenes_get_shorter_transitions(tmp_path):
    project = make_project([Scene(start=0), Scene(start=0.5), Scene(start=5)])
    plan = plan_render(project, tmp_path, "16:9", "preview", transition_seconds=1.0)
    first_transition = next(p for p in plan.pieces if p.transition)
    assert first_transition.frames == 6  # half of the 12-frame first scene, not 24


def test_plan_cut_has_no_transition(tmp_path):
    project = make_project([Scene(start=0), Scene(start=4, transition="cut")])
    plan = plan_render(project, tmp_path, "16:9", "preview")
    assert all(p.transition is None for p in plan.pieces)


def test_plan_auto_motion_varies(tmp_path):
    project = make_project([Scene(start=i) for i in range(4)])
    plan = plan_render(project, tmp_path, "16:9", "preview")
    assert len({span.motion for span in plan.spans}) == 4


def test_plan_errors(tmp_path):
    with pytest.raises(RenderError, match="voiceover"):
        plan_render(Project(slug="p", title="p", scenes=[Scene(start=0)]), tmp_path, "16:9")
    with pytest.raises(RenderError, match="after the voiceover"):
        plan_render(make_project([Scene(start=0), Scene(start=12)]), tmp_path, "16:9")
    with pytest.raises(RenderError, match="Missing media"):
        plan_render(make_project([Scene(start=0, media="images/nope.png")]), tmp_path, "16:9")


@pytest.fixture
def media_project(tmp_path, silence):
    """A real project: a wide image, a tall image, a short video clip and 4 s of audio."""
    source = tmp_path / "source"
    source.mkdir()
    lavfi = [
        ("0-00.png", "testsrc2=s=640x360:d=1", ["-frames:v", "1"]),
        ("0-01.png", "color=c=orange:s=300x600", ["-frames:v", "1"]),
        ("0-02.5.mp4", "testsrc=s=320x180:d=0.8:r=10", []),
    ]
    for name, graph, extra in lavfi:
        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            graph,
            *extra,
            str(source / name),
        ]
        subprocess.run(cmd, check=True)
    silence(tmp_path / "voice.mp3", 4)

    store = ProjectStore(tmp_path / "projects")
    store.create("Media")
    store.import_media("media", source)
    import_voiceover(store, "media", tmp_path / "voice.mp3")
    return store


def test_render_small_video(media_project):
    store = media_project
    project = store.load("media")
    project.scenes[1].transition = "slide-left"
    store.save(project)
    steps = []

    output = render_project(
        project,
        store.folder("media"),
        "9:16",
        "preview",
        on_progress=lambda done, total: steps.append((done, total)),
        size=(90, 160),
        fps=10,
        encoder="x264",
    )

    assert output.name == "preview_9x16.mp4"
    frames = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0",
         "-show_entries", "stream=nb_read_frames,width,height", "-of", "csv=p=0", str(output)],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    total = round(project.audio_duration * 10)
    assert frames == f"90,160,{total}"  # exact frame count → no drift
    assert probe_duration(output) == pytest.approx(project.audio_duration, abs=0.15)
    assert steps[-1][0] == steps[-1][1]  # progress reached 100%
    assert not list((output.parent).glob(".work_*"))  # temporary pieces cleaned up


def test_render_api(media_project):
    app.dependency_overrides[get_store] = lambda: media_project
    client = TestClient(app)
    try:
        options = client.get("/api/render-options").json()
        assert "fade" in options["transitions"] and "zoom-in" in options["motions"]
        assert "grain" in options["fx"] and options["templates"][0]["name"] == "documentary"

        styled = client.patch(
            "/api/projects/media/style", json={"transition": "pixel-dissolve"}
        ).json()
        assert {s["transition"] for s in styled["scenes"]} == {"pixel-dissolve"}
        bad = client.patch("/api/projects/media/style", json={"transition": "explode"})
        assert bad.status_code == 400

        # a template sets transition, motion and FX; your own choices win over it
        styled = client.patch(
            "/api/projects/media/style", json={"template": "noir", "motion": "pan-left"}
        ).json()
        assert styled["style_preset"] == "noir"
        assert styled["fx"] == ["black-white", "strong-vignette", "grain"]
        assert {s["motion"] for s in styled["scenes"]} == {"pan-left"}
        assert {s["transition"] for s in styled["scenes"]} == {"fade"}
        assert (
            client.patch("/api/projects/media/style", json={"fx": ["glitter"]}).status_code == 400
        )
        assert client.patch("/api/projects/media/style", json={"template": "x"}).status_code == 400

        # one scene can have its own transition
        one = client.patch("/api/projects/media/scenes/1", json={"transition": "radial"}).json()
        assert [s["transition"] for s in one["scenes"]] == ["fade", "radial", "fade"]
        assert client.patch("/api/projects/media/scenes/7", json={}).status_code == 404

        started = client.post("/api/projects/media/render", json={"aspect": "16:9"})
        assert started.status_code == 202
        for _ in range(240):
            status = client.get("/api/projects/media/render").json()
            if status["state"] in ("done", "error"):
                break
            time.sleep(0.25)
        assert status["state"] == "done", status["error"]
        assert status["output"] == "renders/preview_16x9.mp4"

        renders = client.get("/api/projects/media/renders").json()
        assert [r["path"] for r in renders] == ["renders/preview_16x9.mp4"]
        video = client.get("/api/projects/media/files/renders/preview_16x9.mp4")
        assert video.status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_render_api_needs_voiceover(tmp_path):
    app.dependency_overrides[get_store] = lambda: ProjectStore(tmp_path / "projects")
    client = TestClient(app)
    try:
        client.post("/api/projects", json={"title": "Silent"})
        response = client.post("/api/projects/silent/render", json={})
        assert response.status_code == 400
        assert "voiceover" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_render_api_with_a_relative_projects_folder(media_project, tmp_path, monkeypatch):
    """Like on a real laptop: the app is started inside its folder and projects live in
    'projects', a short (relative) path. Rendering must still report where the video is."""
    monkeypatch.chdir(media_project.root.parent)
    relative = ProjectStore("projects")
    assert relative.root == media_project.root  # the store turns it into a full path
    app.dependency_overrides[get_store] = lambda: relative
    client = TestClient(app)
    try:
        client.post("/api/projects/media/render", json={"aspect": "16:9"})
        for _ in range(240):
            status = client.get("/api/projects/media/render").json()
            if status["state"] in ("done", "error"):
                break
            time.sleep(0.25)
        assert status["state"] == "done", status["error"]
        assert status["output"] == "renders/preview_16x9.mp4"
    finally:
        app.dependency_overrides.clear()
