"""Render a tiny clip with every transition, motion, FX and template.

If FFmpeg rejects any of them, this catches it before you see it in the app.
"""

import subprocess

import pytest

from studio.effects import FX, MOTIONS, TEMPLATES, TRANSITIONS, available_transitions, fx_filter
from studio.models import Project, Scene
from studio.render import piece_command, plan_render


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    folder = tmp_path_factory.mktemp("fx")
    (folder / "images").mkdir()
    for name, color in [("a.png", "red"), ("b.png", "blue")]:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=96x54",
             "-frames:v", "1", str(folder / "images" / name)],
            check=True,
        )  # fmt: skip
    return folder


def render_tiny(folder, tmp_path, transition="fade", motion="auto", fx=()):
    project = Project(
        slug="fx", title="fx", audio="audio/v.mp3", audio_duration=1.2, fx=list(fx),
        scenes=[
            Scene(start=0, media="images/a.png", motion=motion),
            Scene(start=0.6, media="images/b.png", transition=transition, motion=motion),
        ],
    )  # fmt: skip
    plan = plan_render(project, folder, "16:9", "preview", size=(64, 36), fps=10)
    for n, piece in enumerate(plan.pieces):
        output = tmp_path / f"piece{n}.mp4"
        command = piece_command(plan, piece, output, "x264", "preview")
        result = subprocess.run(command, capture_output=True, text=True, check=False)
        assert result.returncode == 0, result.stderr[-500:]
        assert output.stat().st_size > 0


def test_library_size():
    # what you asked for: 50+ looks to choose from
    assert len(TRANSITIONS) + len(MOTIONS) + len(FX) + len(TEMPLATES) >= 100
    assert len(TRANSITIONS) >= 50


@pytest.mark.parametrize("transition", available_transitions())
def test_every_transition_renders(folder, tmp_path, transition):
    render_tiny(folder, tmp_path, transition=transition)


@pytest.mark.parametrize("motion", MOTIONS)
def test_every_motion_renders(folder, tmp_path, motion):
    render_tiny(folder, tmp_path, motion=motion)


@pytest.mark.parametrize("fx", list(FX))
def test_every_fx_renders(folder, tmp_path, fx):
    render_tiny(folder, tmp_path, fx=[fx])


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda t: t.name)
def test_every_template_renders(folder, tmp_path, template):
    assert template.transition in TRANSITIONS
    assert template.motion in MOTIONS
    assert all(name in FX for name in template.fx)
    render_tiny(folder, tmp_path, template.transition, template.motion, template.fx)


def test_fx_combine_and_ignore_unknown():
    assert fx_filter([]) is None
    assert fx_filter(["nonsense"]) is None
    combined = fx_filter(["grain", "dreamy", "soft-glow", "warm"])
    assert combined.startswith("split=2")  # the blend goes first
    assert combined.count("split=") == 1  # only one blend at a time
