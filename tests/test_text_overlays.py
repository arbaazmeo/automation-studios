"""Phase 10: text, stickers, masks, overlay animations and clip speed."""

import subprocess

import pytest
from fastapi.testclient import TestClient

from studio.api.main import app
from studio.api.projects import get_store
from studio.mixing import credits_text
from studio.models import CaptionLook, ChromaKey, Mask, Overlay, Project, Scene, TextClip, Visual
from studio.render import render_project
from studio.text_styles import TEXT_STYLES, text_look
from studio.timeline import TimelineEdit, apply_edit
from tests.conftest import make_silence
from tests.test_captions import project_store  # noqa: F401  (fixture)
from tests.test_visuals import H, W, pixel, solid


@pytest.fixture
def folder(tmp_path):
    solid(tmp_path / "images" / "red.png", "red")
    solid(tmp_path / "images" / "white.png", "white")
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         f"color=c=red:s={W}x{H}:r=10:d=1[a];color=c=blue:s={W}x{H}:r=10:d=1[b];[a][b]concat",
         "-pix_fmt", "yuv420p", str(tmp_path / "images" / "redblue.mp4")],
        check=True,
    )  # fmt: skip
    make_silence(tmp_path / "audio" / "v.mp3", 3)
    return tmp_path


def render(folder, **changes):
    base = {"scenes": [Scene(start=0, media="images/red.png", motion="none")]}
    project = Project(
        slug="p", title="p", audio="audio/v.mp3", audio_duration=3.0, **{**base, **changes}
    )
    return render_project(project, folder, "16:9", "preview", size=(W, H), fps=10, encoder="x264")


def white(**visual):
    return Overlay(
        media="images/white.png", start=0, duration=3, visual=Visual(fit="fill", **visual)
    )


def test_text_is_drawn_only_while_it_is_on(folder):
    label = TextClip(text="HI", start=1, duration=1, template="label", look=CaptionLook(size=200))
    video = render(folder, texts=[label])
    r, g, b = pixel(video, 1.5, 0.5, 0.28)  # above the letters
    assert r > 200 and g > 170 and b < 80  # the yellow label box
    assert pixel(video, 0.5)[1] < 60 and pixel(video, 2.5)[1] < 60  # plain red around it
    hidden = render(folder, texts=[label], hidden_tracks=["text"])
    assert pixel(hidden, 1.5)[1] < 60


def test_text_templates_and_changes():
    assert len(TEXT_STYLES) >= 12
    style, extras = text_look(
        TextClip(text="x", template="lower-third", look=CaptionLook(color="#00FF00", pos_y=0.3))
    )
    assert style.box and style.color == "#00FF00"
    assert extras["pos_x"] == 0.3 and extras["pos_y"] == 0.3 and extras["anim_in"] == "slide-up"


@pytest.mark.parametrize("template", [s.name for s in TEXT_STYLES])
def test_every_text_template_renders(folder, template):
    text = TextClip(text="Line one\nLine two", start=0.2, duration=2, template=template,
                    look=CaptionLook(anim_out="zoom", anim_loop="pulse"))  # fmt: skip
    assert render(folder, texts=[text]).is_file()


def test_masks_on_overlays_and_scenes(folder):
    circle = render(folder, overlays=[white(mask=Mask(shape="circle", size=0.5, feather=0))])
    assert min(pixel(circle, 1)) > 200  # white in the middle
    assert pixel(circle, 1, 0.05, 0.08)[1] < 60  # red outside the circle
    inverted = render(folder, overlays=[white(mask=Mask(shape="circle", size=0.5, invert=True))])
    assert pixel(inverted, 1)[1] < 60 and min(pixel(inverted, 1, 0.05, 0.08)) > 200
    scene = Scene(start=0, media="images/white.png", motion="none",
                  visual=Visual(mask=Mask(shape="heart", size=0.6)))  # fmt: skip
    video = render(folder, scenes=[scene])
    assert min(pixel(video, 1)) > 200 and sum(pixel(video, 1, 0.05, 0.08)) < 40
    keyed = white(mask=Mask(shape="star"), chroma=ChromaKey(enabled=True, color="#FFFFFF"))
    assert render(folder, overlays=[keyed]).is_file()  # mask + chroma key together


def test_overlay_animations(folder):
    slide = Overlay(media="images/white.png", start=1, duration=2, anim_in="slide-left",
                    anim_in_duration=1, visual=Visual(fit="fill"))  # fmt: skip
    video = render(folder, overlays=[slide])
    assert pixel(video, 1.2, 0.15)[1] < 60  # still coming in from the right
    assert min(pixel(video, 2.5, 0.15)) > 200  # arrived
    fade = slide.model_copy(update={"anim_in": "fade", "anim_out": "fade"})
    faded = render(folder, overlays=[fade])
    assert 60 < pixel(faded, 1.5)[1] < 230  # half-way through the fade
    for anim in ("zoom", "pop", "slide-up", "slide-down", "slide-right"):
        both = slide.model_copy(update={"anim_in": anim, "anim_out": anim})
        assert render(folder, overlays=[both]).is_file()


def test_clip_speed(folder):
    clip = Overlay(
        media="images/redblue.mp4", start=0, duration=1, speed=2, visual=Visual(fit="fill")
    )
    fast = render(folder, overlays=[clip])
    assert pixel(fast, 0.75)[2] > 200  # 0.75 s at double speed = 1.5 s into the clip: blue
    slow = render(folder, overlays=[clip.model_copy(update={"speed": 0.5, "duration": 3})])
    assert pixel(slow, 1.5)[0] > 200  # 1.5 s at half speed = 0.75 s in: still red


def test_stickers_and_their_credit(project_store):  # noqa: F811
    app.dependency_overrides[get_store] = lambda: project_store
    client = TestClient(app)
    try:
        listed = client.get("/api/stickers").json()
        assert len(listed) >= 100 and {"id", "name", "category", "file"} <= set(listed[0])
        # the app's own animated stickers come first, the emoji last
        assert listed[0]["animated"] and listed[-1]["category"] == "Emoji"
        assert len({s["category"] for s in listed if s.get("animated")}) >= 5
        shown = client.get(f"/api/sticker-files/{listed[0]['file']}")
        assert shown.status_code == 200 and shown.headers["content-type"] == "image/apng"
        own = client.post(f"/api/projects/caps/stickers/{listed[0]['id']}").json()
        assert own["path"].endswith(".apng")
        assert (project_store.folder("caps") / own["path"]).is_file()
        added = client.post(f"/api/projects/caps/stickers/{listed[-1]['id']}").json()
        assert (project_store.folder("caps") / added["path"]).is_file()
        assert client.post("/api/projects/caps/stickers/../../x").status_code in (404, 405)
        assert client.post("/api/projects/caps/stickers/zzz").status_code == 404
        styles = client.get("/api/text-styles").json()
        assert "anim_in" in styles[0] and "font" in styles[0]
    finally:
        app.dependency_overrides.clear()
    project = project_store.load("caps")
    project.overlays = [Overlay(media=own["path"])]
    assert "Twemoji" not in credits_text(project)  # made by the app: no credit needed
    project.overlays = [Overlay(media=added["path"])]
    assert "Twemoji" in credits_text(project)
    texts = [TextClip(text="Hello", start=0.5)]
    edit = TimelineEdit(scenes=project.scenes, overlays=project.overlays, texts=texts)
    saved = apply_edit(project_store, "caps", edit)
    assert saved.texts[0].text == "Hello"


def test_animated_stickers_loop_in_the_render(folder):
    """An .apng sticker keeps playing its loop for as long as it is on screen."""
    import shutil

    from studio.api.timeline import STICKERS

    shutil.copyfile(STICKERS / "live.apng", folder / "images" / "sticker-live.apng")
    fitted = Visual(fit="fit")
    on_top = Overlay(media="images/sticker-live.apng", start=0, duration=3, visual=fitted)
    video = render(folder, overlays=[on_top])
    corner = pixel(video, 1.5, 0.03, 0.5)
    assert corner[0] > 200 and corner[1] < 60  # see-through around the badge: red shows

    # the white dot blinks: frames differ (an animation, not one still picture)
    def frame(second):
        return subprocess.run(
            ["ffmpeg", "-v", "error", "-ss", str(second), "-i", str(video), "-frames:v", "1",
             "-f", "rawvideo", "-pix_fmt", "gray", "-"],
            capture_output=True, check=True,
        ).stdout  # fmt: skip

    frames = [frame(s) for s in (0.5, 0.8, 2.3, 2.6)]
    assert len(set(frames)) >= 3
