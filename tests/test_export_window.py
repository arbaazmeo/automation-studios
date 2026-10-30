"""The CapCut-style export window: resolution, bit rate, codec, format, frame rate,
audio / GIF / caption files, the cover, and the copyright check."""

import json
import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from studio.api.main import app
from studio.api.projects import get_store
from studio.export import ExportSettings, VideoExport, estimate_bytes, frame_size, only_main


@pytest.fixture
def client(media_project):
    app.dependency_overrides[get_store] = lambda: media_project
    yield TestClient(app)
    app.dependency_overrides.clear()


def wait(client):
    for _ in range(400):
        status = client.get("/api/projects/media/render").json()
        if status["state"] in ("done", "error", "cancelled"):
            return status
        time.sleep(0.25)
    raise AssertionError("export did not finish")


def probe(path, entries="stream=codec_name,width,height,r_frame_rate:stream_disposition"):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", entries, "-of", "json", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    return json.loads(out)["streams"]


def test_sizes_and_estimates():
    assert frame_size("1080p", "16:9") == (1920, 1080)
    assert frame_size("2K", "9:16") == (1440, 2560)
    assert frame_size("4K", "1:1") == (2160, 2160)

    def size(**video):
        return estimate_bytes(ExportSettings(video=VideoExport(**video)), 60)

    assert size(resolution="720p") < size() < size(resolution="2K") < size(resolution="4K")
    assert size(bitrate="lower") < size() < size(bitrate="higher")
    assert size(codec="hevc") < size() and size(codec="av1") < size(codec="hevc")
    assert size(codec="rle") > 5 * size()
    assert size(bitrate="custom", custom_kbps=20000) == pytest.approx(size() * 2, rel=0.05)
    # the cover thumbnail keeps its own encoder: options apply to the main picture only
    assert only_main(["-c:v", "libx265", "-b:v", "1k", "-tag:v", "hvc1", "-preset", "fast"]) == [
        "-c:v:0", "libx265", "-b:v:0", "1k", "-tag:v:0", "hvc1", "-preset", "fast",
    ]  # fmt: skip


def test_export_video_audio_gif_and_cover(client, media_project, tmp_path):
    assert client.get("/api/export-options").json()["codecs"]["h264"] is True
    cover = {"source": "frame", "time": 0.5, "text": "MY COVER", "template": "title"}
    saved = client.put("/api/projects/media/cover", json=cover)
    assert saved.status_code == 200 and saved.json()["cover"]["text"] == "MY COVER"
    assert client.get("/api/projects/media/cover.png?aspect=16:9").status_code == 200
    preview = client.post(
        "/api/projects/media/cover/preview", json={"cover": {**cover, "text": "B"}}
    )
    assert client.get(preview.json()["url"]).status_code == 200

    target = tmp_path / "Exports"
    settings = {
        "name": "My video", "folder": str(target), "aspect": "16:9",
        "video": {"resolution": "480p", "fps": "24", "bitrate": "lower"},
        "audio": {"enabled": True, "format": "mp3"},
        "gif": {"enabled": True, "resolution": "240p"},
        "cover_at_start": True,
    }  # fmt: skip
    est = client.post("/api/projects/media/export/estimate", json=settings).json()
    assert est["files"] == {"video": "My video.mp4", "audio": "My video.mp3", "gif": "My video.gif"}
    assert est["bytes"] > 0 and est["seconds"] == pytest.approx(4, abs=0.1)

    started = client.post("/api/projects/media/export", json=settings)
    assert started.status_code == 202, started.text
    status = wait(client)
    assert status["state"] == "done", status["error"]
    assert set(status["outputs"]) == {"video", "audio", "gif"}
    streams = probe(target / "My video.mp4")
    main = streams[0]
    assert (main["codec_name"], main["width"], main["height"]) == ("h264", 854, 480)
    assert main["r_frame_rate"] == "24/1"
    assert any(s["disposition"]["attached_pic"] for s in streams)  # the cover thumbnail
    assert probe(target / "My video.mp3")[0]["codec_name"] == "mp3"
    assert probe(target / "My video.gif")[0]["height"] == 240
    assert not list(target.glob(".export_*")) and not list(target.glob("*.tmp.*"))
    # the export is listed with the project's videos
    assert client.get("/api/projects/media/renders").json()[0]["full_path"].endswith("My video.mp4")


def test_other_codecs_formats_and_frame_rates(client, tmp_path):
    settings = {
        "name": "hevc", "folder": str(tmp_path), "aspect": "9:16", "cover_at_start": False,
        "video": {"resolution": "480p", "codec": "hevc", "format": "mov", "fps": "29.97"},
    }  # fmt: skip
    client.post("/api/projects/media/export", json=settings)
    status = wait(client)
    assert status["state"] == "done", status["error"]
    main = probe(tmp_path / "hevc.mov")[0]
    assert (main["codec_name"], main["width"], main["height"]) == ("hevc", 480, 854)
    assert main["r_frame_rate"] == "30000/1001"

    rle = {
        **settings,
        "name": "rle",
        "video": {"resolution": "480p", "codec": "rle", "format": "mp4"},
    }
    client.post("/api/projects/media/export", json=rle)
    assert wait(client)["state"] == "done"
    assert probe(tmp_path / "rle.mov")[0]["codec_name"] == "qtrle"  # RLE always goes in a .mov


def test_audio_only_captions_and_checks(client, media_project, tmp_path):
    words = [
        {"text": "Hello", "start": 0.2, "end": 0.6},
        {"text": "world.", "start": 0.6, "end": 1.1},
    ]
    (media_project.folder("media") / "captions").mkdir(exist_ok=True)
    (media_project.folder("media") / "captions" / "words.json").write_text(json.dumps(words))
    only_extras = {
        "name": "extras", "folder": str(tmp_path), "video": {"enabled": False},
        "audio": {"enabled": True, "format": "wav"}, "captions": {"enabled": True, "format": "vtt"},
    }  # fmt: skip
    client.post("/api/projects/media/export", json=only_extras)
    status = wait(client)
    assert status["state"] == "done", status["error"]
    assert probe(tmp_path / "extras.wav")[0]["codec_name"] == "pcm_s16le"
    vtt = (tmp_path / "extras.vtt").read_text()
    assert vtt.startswith("WEBVTT") and "00:00:00.200 --> 00:00:01.100" in vtt

    nothing = {"folder": str(tmp_path), "video": {"enabled": False}}
    assert client.post("/api/projects/media/export", json=nothing).status_code == 400
    bad_cover = client.put(
        "/api/projects/media/cover", json={"source": "image", "image": "../x.png"}
    )
    assert bad_cover.status_code == 400
    assert client.get("/api/projects/media/copyright").json() == []  # no music or stickers yet


def test_stopping_an_export(client, tmp_path, monkeypatch):
    """Stop export: FFmpeg is stopped, the job ends as "cancelled" and nothing is left."""
    from studio import cancel as cancel_module

    real_run = cancel_module.CancelToken.run

    def slow_run(self, args, cwd=None):  # every FFmpeg takes a while, so we can stop it
        if args[0] == "ffmpeg":
            args = ["sleep", "30"]
        return real_run(self, args, cwd)

    monkeypatch.setattr(cancel_module.CancelToken, "run", slow_run)
    out = tmp_path / "out"
    settings = {"name": "stopped", "folder": str(out), "video": {"resolution": "480p"}}
    assert client.post("/api/projects/media/export", json=settings).status_code == 202
    for _ in range(40):
        if client.get("/api/projects/media/render").json()["state"] == "running":
            break
        time.sleep(0.05)
    started = time.monotonic()
    client.post("/api/projects/media/render/cancel")
    status = wait(client)
    assert status["state"] == "cancelled" and "stopped" in status["error"]
    assert time.monotonic() - started < 5  # stopped at once, not after the 30 s
    assert list(out.iterdir()) == []  # no half-made video, no work folder
    # nothing running: cancelling again is harmless
    assert client.post("/api/projects/media/render/cancel").json()["state"] == "cancelled"


def test_themes(client, media_project):
    from studio.caption_styles import STYLES_BY_NAME
    from studio.effects import FX, MOTIONS, TEMPLATES, available_transitions
    from studio.timeline import TimelineEdit, TimelineError, apply_edit

    assert len(TEMPLATES) >= 20 and len({t.category for t in TEMPLATES}) >= 4
    for t in TEMPLATES:  # every theme only uses things that exist
        assert t.transition in available_transitions() and t.motion in MOTIONS
        assert all(f in FX for f in t.fx) and t.caption_style in STYLES_BY_NAME
        assert len(t.colors) == 2

    themed = client.patch("/api/projects/media/style", json={"template": "cinematic"}).json()
    assert themed["captions"]["style"] == "netflix" and "letterbox" in themed["fx"]
    kept = client.patch("/api/projects/media/style", json={"template": "viral", "captions": False})
    assert kept.json()["captions"]["style"] == "netflix"

    # the editor saves a theme with the timeline (undoable there)
    project = media_project.load("media")
    edit = TimelineEdit(scenes=project.scenes, fx=["vivid", "grain"], style_preset="travel")
    saved = apply_edit(media_project, "media", edit)
    assert saved.fx == ["vivid", "grain"] and saved.style_preset == "travel"
    cleared = apply_edit(
        media_project, "media", TimelineEdit(scenes=project.scenes, style_preset="")
    )
    assert cleared.style_preset is None and cleared.fx == ["vivid", "grain"]
    with pytest.raises(TimelineError, match="Unknown FX"):
        apply_edit(media_project, "media", TimelineEdit(scenes=project.scenes, fx=["glitter"]))


def test_faster_exports(client, tmp_path, monkeypatch):
    """Colour looks are split off (done once per picture), and a graphics-card encoder
    that fails mid-export falls back to the processor without the user noticing."""
    from studio import export as export_module
    from studio.effects import colour_fx_filter, frame_fx_filter

    assert colour_fx_filter(["grain", "warm", "vivid"]) == (
        "colorbalance=rs=0.08:gs=0.02:bs=-0.08,eq=saturation=1.35:contrast=1.08"
    )
    assert frame_fx_filter(["grain", "warm"]) == "noise=alls=10:allf=t+u"

    # pretend this computer has an NVIDIA card whose encoder then breaks
    monkeypatch.setattr(export_module, "gpu_encoder", lambda codec: "h264_nvenc")
    assert export_module.encoder_args(VideoExport())[1] == "h264_nvenc"
    out = tmp_path / "gpu"
    settings = {"name": "gpu", "folder": str(out), "video": {"resolution": "480p"}}
    assert client.post("/api/projects/media/export", json=settings).status_code == 202
    status = wait(client)
    assert status["state"] == "done", status["error"]
    assert probe(out / "gpu.mp4")[0]["codec_name"] == "h264"
