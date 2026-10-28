"""The editor's picture controls change the rendered video the way they should."""

import subprocess

import pytest

from studio.models import Adjust, ChromaKey, Overlay, Project, Scene, Visual
from studio.render import RenderError, plan_render, render_project
from tests.conftest import make_silence

W, H = 160, 90


def solid(path, color, size=f"{W}x{H}"):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s={size}",
         "-frames:v", "1", str(path)],
        check=True,
    )  # fmt: skip


def clip(path, color, seconds=3):
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s={W}x{H}:r=10",
         "-t", str(seconds), "-pix_fmt", "yuv420p", str(path)],
        check=True,
    )  # fmt: skip


@pytest.fixture
def folder(tmp_path):
    solid(tmp_path / "images" / "red.png", "red")
    solid(tmp_path / "images" / "gray.png", "0x808080")
    solid(tmp_path / "images" / "green.png", "0x00FF00", "80x45")
    solid(tmp_path / "images" / "white.png", "white", "80x45")
    clip(tmp_path / "images" / "blue.mp4", "blue")
    make_silence(tmp_path / "audio" / "v.mp3", 3)
    return tmp_path


def render(folder, scenes, overlays=()):
    project = Project(
        slug="p", title="p", audio="audio/v.mp3", audio_duration=3.0,
        scenes=scenes, overlays=list(overlays),
    )  # fmt: skip
    return render_project(project, folder, "16:9", "preview", size=(W, H), fps=10, encoder="x264")


def pixel(video, second, x=0.5, y=0.5):
    """(r, g, b) of one pixel of the frame at `second`."""
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(video), "-frames:v", "1",
         "-vf", f"crop=4:4:{int(W * x) - 2}:{int(H * y) - 2},scale=1:1",
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    return tuple(out[:3])


def scene(media="images/gray.png", **visual):
    return Scene(start=0, media=media, motion="none", visual=Visual(**visual))


def test_untouched_scene_keeps_its_colour(folder):
    r, g, b = pixel(render(folder, [scene()]), 1)
    assert all(abs(c - 128) < 12 for c in (r, g, b))


@pytest.mark.parametrize(
    ("adjust", "check"),
    [
        ({"brightness": 80}, lambda c: sum(c) > 128 * 3 + 60),
        ({"brightness": -80}, lambda c: sum(c) < 128 * 3 - 60),
        ({"exposure": 60}, lambda c: sum(c) > 128 * 3 + 40),
        ({"temperature": 100}, lambda c: c[0] > c[2] + 10),  # warmer: more red than blue
        ({"temperature": -100}, lambda c: c[2] > c[0] + 10),  # cooler: more blue
        ({"saturation": -100}, lambda c: max(c) - min(c) < 8),
    ],
)
def test_adjustments(folder, adjust, check):
    assert check(pixel(render(folder, [scene(adjust=Adjust(**adjust))]), 1))


def test_vignette_darkens_the_corners(folder):
    video = render(folder, [scene(adjust=Adjust(vignette=100))])
    assert sum(pixel(video, 1, 0.05, 0.08)) < sum(pixel(video, 1)) - 60


def test_scale_and_move_leave_black_around_the_picture(folder):
    small = render(folder, [scene(scale_x=0.5, scale_y=0.5)])
    assert sum(pixel(small, 1)) > 300 and sum(pixel(small, 1, 0.05, 0.08)) < 40
    moved = render(folder, [scene(x=0.5)])  # half a frame to the right
    assert sum(pixel(moved, 1, 0.25)) < 40 and sum(pixel(moved, 1, 0.8)) > 300


def test_opacity_and_rotation(folder):
    assert sum(pixel(render(folder, [scene(opacity=0.5)]), 1)) < 128 * 3 - 120
    turned = render(folder, [scene(rotate=45)])
    assert sum(pixel(turned, 1)) > 300 and sum(pixel(turned, 1, 0.03, 0.05)) < 40


@pytest.mark.parametrize(
    "visual",
    [
        {"stabilize": 60},
        {"deflicker": True},
        {"denoise": 70},
        {"motion_blur": 80},
        {"enhance": True},
        {"fit": "fit"},
        {"fit": "blur"},
        {"fit": "fill"},
    ],
    ids=str,
)
def test_clean_up_and_framing_render_for_images_and_clips(folder, visual):
    for media in ("images/gray.png", "images/blue.mp4"):
        assert render(folder, [scene(media, **visual)]).is_file()


def test_overlay_shows_only_during_its_time(folder):
    layer = Overlay(media="images/white.png", start=1.0, duration=1.0)
    video = render(folder, [scene("images/red.png")], [layer])
    assert pixel(video, 0.5)[1] < 60  # red only
    assert min(pixel(video, 1.5)) > 200  # white overlay in the middle
    assert pixel(video, 2.5)[1] < 60
    small = layer.model_copy(update={"visual": Visual(scale_x=0.5, scale_y=0.5)})
    corner = pixel(render(folder, [scene("images/red.png")], [small]), 1.5, 0.05, 0.08)
    assert corner[1] < 60  # a smaller overlay leaves the scene visible around it


def test_chroma_key_removes_the_green(folder):
    green = Overlay(media="images/green.png", start=0, duration=3, visual=Visual(fit="fill"))
    assert pixel(render(folder, [scene("images/red.png")], [green]), 1)[1] > 200
    keyed = green.model_copy(
        update={"visual": Visual(fit="fill", chroma=ChromaKey(enabled=True, color="#00FF00"))}
    )
    r, g, _ = pixel(render(folder, [scene("images/red.png")], [keyed]), 1)
    assert r > 200 and g < 60  # the red scene shows through


def test_blend_modes(folder):
    white = Overlay(media="images/white.png", start=0, duration=3, visual=Visual(fit="fill"))
    multiply = white.model_copy(update={"visual": Visual(fit="fill", blend="multiply")})
    assert pixel(render(folder, [scene()], [multiply]), 1) == pytest.approx((128, 128, 128), abs=12)
    screen = white.model_copy(update={"visual": Visual(fit="fill", blend="screen")})
    assert min(pixel(render(folder, [scene()], [screen]), 1)) > 230


def test_overlay_layers_and_video_clips(folder):
    under = Overlay(
        media="images/white.png", start=0, duration=3, layer=0, visual=Visual(fit="fill")
    )
    over = Overlay(media="images/blue.mp4", start=0.5, duration=2, offset=1, layer=1,
                   visual=Visual(fit="fill"))  # fmt: skip
    r, g, b = pixel(render(folder, [scene()], [over, under]), 1.5)
    assert b > 200 and r < 60  # the higher layer wins, whatever the list order


def test_missing_overlay_is_reported(folder):
    project = Project(
        slug="p", title="p", audio="audio/v.mp3", audio_duration=3.0, scenes=[scene()],
        overlays=[Overlay(media="images/nope.png")],
    )  # fmt: skip
    with pytest.raises(RenderError, match="Missing overlay"):
        plan_render(project, folder, "16:9", "preview")
