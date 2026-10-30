"""Saving videos in a folder you choose, and plain-words errors when the drive is full."""

import errno
import time

import pytest
from fastapi.testclient import TestClient

from studio import render_jobs, storage
from studio.api.main import app
from studio.api.projects import get_store
from studio.storage import NotEnoughSpace, clean_file_name, estimate_bytes, is_disk_full


@pytest.fixture
def client(media_project):
    app.dependency_overrides[get_store] = lambda: media_project
    yield TestClient(app)
    app.dependency_overrides.clear()


def wait(client):
    for _ in range(240):
        status = client.get("/api/projects/media/render").json()
        if status["state"] in ("done", "error"):
            return status
        time.sleep(0.25)
    raise AssertionError("render did not finish")


def test_disk_full_is_recognised():
    assert is_disk_full(OSError(errno.ENOSPC, "No space left on device"))
    assert is_disk_full("[out#0/mp4] Error writing trailer: No space left on device")
    assert is_disk_full(NotEnoughSpace(storage.Path("/x"), 10, 20))
    assert not is_disk_full("Invalid data found when processing input")
    assert "1.5 GB" in str(NotEnoughSpace(storage.Path("/x"), 1_500_000_000))


def test_file_names_and_estimates():
    assert clean_file_name('my: "video"?.mp4', "x") == "my video.mp4"
    assert clean_file_name("../../evil", "x") == "evil.mp4"
    assert clean_file_name("  ", "video_16x9") == "video_16x9.mp4"
    one_minute = estimate_bytes(60, "final", 1920, 1080)
    assert 150_000_000 < one_minute < 300_000_000
    assert estimate_bytes(60, "preview", 854, 480) < one_minute / 2


def test_export_to_a_chosen_folder(client, tmp_path):
    target = tmp_path / "My Videos" / "Shorts"  # created when missing
    info = client.get(
        "/api/projects/media/export-info",
        params={"folder": str(target), "file_name": "My first video", "aspect": "16:9"},
    ).json()
    assert info["file_name"] == "My first video.mp4"
    assert info["needed_bytes"] > 0 and info["free_bytes"] > 0
    assert info["default_folder"].endswith("renders")

    started = client.post(
        "/api/projects/media/render",
        json={"aspect": "16:9", "folder": str(target), "file_name": "My first video"},
    )
    assert started.status_code == 202, started.text
    status = wait(client)
    assert status["state"] == "done", status["error"]
    video = target / "My first video.mp4"
    assert video.is_file() and status["output_full"] == str(video.resolve())
    assert not list(target.glob(".work_*")) and not list(target.glob("*.tmp.mp4"))

    renders = client.get("/api/projects/media/renders").json()
    assert renders[0]["external"] and renders[0]["full_path"] == str(video.resolve())
    assert client.get(renders[0]["url"]).status_code == 200
    # only this project's own videos can be fetched or deleted
    stranger = tmp_path / "other.mp4"
    stranger.write_bytes(b"x")
    outside = {"path": str(stranger)}
    assert client.get("/api/projects/media/exports/file", params=outside).status_code == 404
    assert client.delete("/api/projects/media/renders", params=outside).status_code == 404
    left = client.delete("/api/projects/media/renders", params={"path": str(video)}).json()
    assert not video.exists() and left == [] and stranger.exists()


def test_bad_folders(client, tmp_path):
    relative = client.post("/api/projects/media/render", json={"folder": "videos"})
    assert relative.status_code == 400 and "full folder address" in relative.json()["detail"]
    a_file = tmp_path / "file.txt"
    a_file.write_text("x")
    response = client.post("/api/projects/media/render", json={"folder": str(a_file)})
    assert response.status_code == 400


def test_not_enough_space_stops_before_rendering(client, tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "free_space", lambda path: 5_000_000)
    response = client.post("/api/projects/media/render", json={"folder": str(tmp_path)})
    assert response.status_code == 507
    assert "Not enough free space" in response.json()["detail"]
    assert client.get("/api/projects/media/render").json()["state"] not in ("queued", "running")


def test_a_drive_filling_up_mid_render_is_explained(client, monkeypatch):
    def full(*args, **kwargs):
        raise RuntimeError("FFmpeg failed:\nError writing trailer: No space left on device")

    monkeypatch.setattr(render_jobs, "render_project", full)
    monkeypatch.setattr(render_jobs, "free_space", lambda path: 1234)
    client.post("/api/projects/media/render", json={})
    status = wait(client)
    assert status["state"] == "error" and status["error_kind"] == "disk_full"
    assert status["free_bytes"] == 1234 and "is full" in status["error"]


def test_folder_picker(client, tmp_path):
    (tmp_path / "Clips").mkdir()
    (tmp_path / "note.txt").write_text("x")
    (tmp_path / ".hidden").mkdir()
    listing = client.get("/api/system/folders", params={"path": str(tmp_path)}).json()
    names = [f["name"] for f in listing["folders"]]
    assert "Clips" in names and "note.txt" not in names and ".hidden" not in names
    assert listing["parent"] and listing["free_bytes"] > 0
    assert any(p["name"] == "Home" for p in client.get("/api/system/folders").json()["places"])

    made = client.post("/api/system/folders", json={"parent": str(tmp_path), "name": "Exports"})
    assert made.status_code == 201 and (tmp_path / "Exports").is_dir()
    bad = client.post("/api/system/folders", json={"parent": str(tmp_path), "name": "a/b"})
    assert bad.status_code == 400


def test_folder_picker_is_local_only(media_project):
    remote = TestClient(app, client=("203.0.113.9", 5000))
    assert remote.get("/api/system/folders").status_code == 403
