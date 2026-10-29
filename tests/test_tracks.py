"""Timeline freedom: hidden / muted tracks, a voiceover you can move, lanes."""

import pytest

from studio.models import AudioClip, EffectClip, Overlay, Project, Scene
from studio.render import render_project
from studio.timeline import TimelineEdit, apply_edit
from tests.test_audio import band_level, tone
from tests.test_captions import project_store  # noqa: F401  (fixture)
from tests.test_visuals import H, W, pixel, solid


@pytest.fixture
def folder(tmp_path):
    solid(tmp_path / "images" / "red.png", "red")
    solid(tmp_path / "images" / "white.png", "white")
    (tmp_path / "audio").mkdir()
    tone(tmp_path / "audio" / "voice.wav", 2, freq=440)
    tone(tmp_path / "audio" / "music.wav", 4, freq=1000)
    return tmp_path


def project(**changes):
    base = dict(
        slug="p", title="p", audio="audio/voice.wav", audio_duration=2.0,
        scenes=[Scene(start=0, media="images/red.png", motion="none")],
        overlays=[Overlay(media="images/white.png", start=0, duration=2)],
        audio_clips=[AudioClip(path="audio/music.wav", kind="music", volume=1, duck=False,
                               fade_in=0, fade_out=0)],
    )  # fmt: skip
    return Project(**{**base, **changes})


def render(folder, p):
    return render_project(p, folder, "16:9", "preview", size=(W, H), fps=10, encoder="x264")


def test_hidden_picture_overlay_and_effects_are_left_out(folder):
    shown = render(folder, project())
    assert min(pixel(shown, 1)) > 200  # the white overlay
    no_overlay = render(folder, project(hidden_tracks=["overlays"]))
    assert pixel(no_overlay, 1)[0] > 200 and pixel(no_overlay, 1)[1] < 60  # red picture
    nothing = render(folder, project(hidden_tracks=["overlays", "picture"]))
    assert sum(pixel(nothing, 1)) < 40  # black
    fx = [EffectClip(kind="invert", start=0, duration=2)]
    assert sum(pixel(render(folder, project(effects=fx, hidden_tracks=["overlays"])), 1)) > 400
    hidden_fx = project(effects=fx, hidden_tracks=["overlays", "effects"])
    assert pixel(render(folder, hidden_fx), 1)[0] > 200


def test_muted_voice_and_music(folder):
    both = render(folder, project())
    assert band_level(both, 0.5, 1.5, 440) > -30 and band_level(both, 0.5, 1.5, 1000) > -30
    muted = render(folder, project(hidden_tracks=["voice", "music"]))
    assert band_level(muted, 0.5, 1.5, 440) < -50 and band_level(muted, 0.5, 1.5, 1000) < -50


def test_moved_voiceover_makes_the_video_longer(folder):
    p = project(voice_start=1.5, audio_clips=[])
    assert p.video_duration == 3.5
    video = render(folder, p)
    from studio.media import probe_duration

    assert abs(probe_duration(video) - 3.5) < 0.15
    assert band_level(video, 0.2, 1.3, 440) < -50  # silent before the voice starts
    assert band_level(video, 1.8, 3.2, 440) > -30


def test_timeline_saves_voice_start_hidden_tracks_and_lanes(project_store):  # noqa: F811
    p = project_store.load("caps")
    clip_dir = project_store.folder("caps") / "audio"
    tone(clip_dir / "m.wav", 1)
    edit = TimelineEdit(
        scenes=p.scenes, voice_start=0.5, hidden_tracks=["music", "captions", "music"],
        audio_clips=[AudioClip(path="audio/m.wav", lane=2)],
        effects=[EffectClip(kind="vhs", start=0, duration=1, lane=1)],
    )  # fmt: skip
    saved = apply_edit(project_store, "caps", edit)
    assert saved.voice_start == 0.5 and saved.hidden_tracks == ["captions", "music"]
    assert saved.audio_clips[0].lane == 2 and saved.effects[0].lane == 1
    assert saved.video_duration == pytest.approx(saved.audio_duration + 0.5)
    with pytest.raises(ValueError):
        TimelineEdit(scenes=p.scenes, hidden_tracks=["nonsense"])
