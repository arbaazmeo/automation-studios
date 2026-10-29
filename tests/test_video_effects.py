"""Phase 9: video effects on part of the video, and the app's own transitions."""

import subprocess

import pytest

from studio.effects import TRANSITIONS, available_transitions, xfade_name
from studio.models import EffectClip, Project, Scene
from studio.render import render_project
from studio.video_effects import CUSTOM_TRANSITIONS, EFFECTS_BY_ID, VIDEO_EFFECTS
from tests.conftest import make_silence
from tests.test_captions import project_store  # noqa: F401  (fixture)
from tests.test_visuals import H, W, pixel, solid


@pytest.fixture
def folder(tmp_path):
    solid(tmp_path / "images" / "red.png", "red")
    solid(tmp_path / "images" / "gray.png", "0x808080")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"color=c=red:s={W // 2}x{H}[l];color=c=blue:s={W // 2}x{H}[r];[l][r]hstack",
         "-frames:v", "1", str(tmp_path / "images" / "halves.png")],
        check=True,
    )  # fmt: skip
    make_silence(tmp_path / "audio" / "v.mp3", 4)
    return tmp_path


def render(folder, effects, media="images/gray.png", scenes=None):
    project = Project(
        slug="p", title="p", audio="audio/v.mp3", audio_duration=4.0,
        scenes=scenes or [Scene(start=0, media=media, motion="none")], effects=effects,
    )  # fmt: skip
    return render_project(project, folder, "16:9", "preview", size=(W, H), fps=10, encoder="x264")


def fx(kind, start=1.0, duration=2.0, intensity=100):
    return EffectClip(kind=kind, start=start, duration=duration, intensity=intensity)


@pytest.mark.parametrize("effect", VIDEO_EFFECTS, ids=lambda e: e.id)
def test_every_effect_renders_only_in_its_time(folder, effect):
    video = render(folder, [fx(effect.id)], media="images/red.png")
    before = pixel(video, 0.4)
    assert before[0] > 200 and before[1] < 60  # untouched red before the effect starts


def test_fades_flash_and_colour_effects_change_the_picture(folder):
    out_black = render(folder, [fx("fade-out-black")])
    assert sum(pixel(out_black, 2.85)) < 60 and sum(pixel(out_black, 0.5)) > 300
    in_black = render(folder, [fx("fade-in-black")])
    assert sum(pixel(in_black, 1.05)) < 80 and sum(pixel(in_black, 2.9)) > 300
    flash = render(folder, [fx("flash")])
    assert min(pixel(flash, 1.05)) > 200
    gray = render(folder, [fx("black-white")], media="images/red.png")
    r, g, b = pixel(gray, 2)
    assert max(r, g, b) - min(r, g, b) < 20
    inverted = render(folder, [fx("invert")], media="images/red.png")
    r, g, b = pixel(inverted, 2)
    assert r < 60 and g > 200 and b > 200  # red → cyan


def test_mirror_and_movement(folder):
    mirrored = render(folder, [fx("mirror")], media="images/halves.png")
    assert pixel(mirrored, 2, 0.2)[2] > 200 and pixel(mirrored, 0.5, 0.2)[0] > 200
    zoomed = render(folder, [fx("zoom-in", duration=3)], media="images/halves.png")
    assert pixel(zoomed, 3.8, 0.12)[0] > 200  # still the red half: zooming keeps the centre


def test_effects_cross_scene_cuts_and_transitions(folder):
    scenes = [
        Scene(start=0, media="images/red.png", motion="none"),
        Scene(start=2, media="images/gray.png", motion="none", transition="spin"),
    ]
    video = render(
        folder,
        [fx("static", start=1, duration=2), fx("vignette", start=0, duration=4)],
        scenes=scenes,
    )
    assert video.is_file()


def test_custom_transitions_are_offered_and_kept():
    names = available_transitions()
    for name in CUSTOM_TRANSITIONS:
        assert name in names and TRANSITIONS[name] == f"@{name}"
        assert xfade_name(name) == f"@{name}"


def test_catalogue():
    assert len(VIDEO_EFFECTS) >= 25
    assert {"static", "glitch", "light-leak", "film-burn", "vhs", "shake", "flash"} <= set(
        EFFECTS_BY_ID
    )


def test_effect_api_previews_and_saving(project_store):  # noqa: F811
    from fastapi.testclient import TestClient

    from studio.api.main import app
    from studio.api.projects import get_store
    from studio.timeline import TimelineEdit, TimelineError, apply_edit

    app.dependency_overrides[get_store] = lambda: project_store
    client = TestClient(app)
    try:
        listed = client.get("/api/effects").json()
        assert {"id", "name", "category", "description"} <= set(listed[0])

        first = client.post("/api/projects/caps/effects/preview", json={"kind": "glitch", "at": 2})
        assert first.status_code == 200, first.text
        again = client.post("/api/projects/caps/effects/preview", json={"kind": "glitch", "at": 2})
        assert again.json() == first.json()  # reused
        assert client.get(first.json()["url"]).status_code == 200
        assert (
            client.post("/api/projects/caps/effects/preview", json={"kind": "nope"}).status_code
            == 400
        )

        tr = client.post(
            "/api/projects/caps/transitions/preview", json={"name": "spin", "aspect": "9:16"}
        )
        assert tr.status_code == 200, tr.text
        assert (
            client.post("/api/projects/caps/transitions/preview", json={"name": "x"}).status_code
            == 400
        )
    finally:
        app.dependency_overrides.clear()

    project = project_store.load("caps")
    edit = TimelineEdit(scenes=project.scenes, effects=[fx("vhs", start=0.5, duration=1)])
    assert apply_edit(project_store, "caps", edit).effects[0].kind == "vhs"
    assert apply_edit(project_store, "caps", TimelineEdit(scenes=project.scenes)).effects  # kept
    with pytest.raises(TimelineError, match="unknown effect"):
        apply_edit(project_store, "caps", TimelineEdit(scenes=project.scenes, effects=[fx("nope")]))
