"""Phase 17: versions (backups), the problems log, storage cleanup and updates."""

import json
import subprocess

import pytest
from fastapi.testclient import TestClient

from studio import backups
from studio.api.main import app
from studio.api.projects import get_store
from studio.models import Scene
from studio.projects import ProjectStore


@pytest.fixture
def setup(tmp_path):
    store = ProjectStore(tmp_path / "projects")
    project = store.create("Safe video", ["16:9"], "")
    project.scenes = [Scene(start=0, text="One"), Scene(start=3, text="Two")]
    store.save(project)
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app), store, tmp_path
    app.dependency_overrides.clear()


def test_every_save_keeps_the_previous_version_but_not_too_often(setup, monkeypatch):
    http, store, _ = setup
    folder = store.folder("safe-video")
    # the first save (create) had nothing before it; the second kept the empty version
    assert len(backups.versions(folder)) == 1
    project = store.load("safe-video")
    project.scenes.append(Scene(start=6, text="Three"))
    store.save(project)  # within the gap: no new version
    assert len(backups.versions(folder)) == 1
    # once the gap has passed, the next save keeps one more
    monkeypatch.setattr(backups, "MIN_GAP", 0)
    store.save(project)
    names = [v.id for v in backups.versions(folder)]
    assert len(names) == 2 and all(n.endswith("-auto.json") for n in names)
    assert backups.versions(folder)[0].scenes == 3  # newest first: the 3-scene version


def test_versions_are_listed_saved_and_restored(setup):
    http, store, _ = setup
    url = "/api/projects/safe-video/backups"
    made = http.post(url).json()
    assert made[0]["reason"] == "manual" and made[0]["scenes"] == 2
    project = store.load("safe-video")
    project.scenes = project.scenes[:1]
    project.title = "Changed"
    store.save(project)
    assert (
        store.load("safe-video").scenes[0].text == "One"
        and len(store.load("safe-video").scenes) == 1
    )

    restored = http.post(f"{url}/{made[0]['id']}/restore")
    assert restored.status_code == 200
    assert len(restored.json()["scenes"]) == 2 and restored.json()["title"] == "Safe video"
    reasons = [v["reason"] for v in http.get(url).json()]
    assert "before-restore" in reasons  # what was there before coming back is kept too
    # refusals: made-up names, path tricks
    assert http.post(f"{url}/nope.json/restore").status_code == 400
    assert http.post(f"{url}/..%2Fproject.json/restore").status_code in (400, 404, 405)
    assert http.get("/api/projects/missing/backups").status_code == 404


def test_old_versions_are_pruned(setup):
    _, store, _ = setup
    folder = store.folder("safe-video")
    for _ in range(backups.KEEP + 6):
        backups.snapshot(folder, "manual")
    assert len(backups.versions(folder)) == backups.KEEP


def test_a_damaged_version_is_refused(setup):
    _, store, _ = setup
    folder = store.folder("safe-video")
    path = backups.snapshot(folder, "manual")
    path.write_text("{ not json", encoding="utf-8")
    with pytest.raises(backups.BackupError, match="can't be read"):
        backups.restore(folder, path.name)
    assert json.loads((folder / "project.json").read_text(encoding="utf-8"))["slug"] == "safe-video"


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def test_the_problems_log_hides_keys(tmp_path, monkeypatch):
    import logging

    from studio import logs
    from studio.config import settings

    monkeypatch.setattr(settings, "logs_dir", tmp_path / "logs")
    monkeypatch.setattr(settings, "groq_api_key", "gsk_realsecret1234567890")
    logger = logging.getLogger("studio")
    for h in [h for h in logger.handlers if getattr(h, "_studio_log", False)]:
        logger.removeHandler(h)
    logs.setup()
    logs.setup()  # twice is fine
    try:
        raise RuntimeError("boom with gsk_realsecret1234567890 inside")
    except RuntimeError:
        logger.exception(
            "Failed calling https://x.example/v1?key=AIzaSyABCDEFGHIJKLMNOP&a=1 "
            "using Bearer abcdefgh12345678"
        )
    for h in logger.handlers:
        h.flush()
    text = logs.tail(50)
    assert "boom with" in text and "RuntimeError" in text
    for secret in ("gsk_realsecret1234567890", "AIzaSyABCDEFGHIJKLMNOP", "abcdefgh12345678"):
        assert secret not in text
    assert "[hidden key]" in text and "&a=1" in text
    http = TestClient(app)
    assert "boom with" in http.get("/api/logs").json()["text"]
    assert http.get("/api/logs/download").status_code == 200
    assert http.delete("/api/logs").json()["text"] == ""
    assert http.get("/api/logs/download").status_code == 404
    for h in [h for h in logger.handlers if getattr(h, "_studio_log", False)]:
        logger.removeHandler(h)
        h.close()


def test_storage_report_and_safe_cleanup(setup, monkeypatch):
    http, store, tmp = setup
    from studio.config import settings

    monkeypatch.setattr(settings, "projects_dir", store.root)
    monkeypatch.setattr(settings, "cache_dir", tmp / "cache")
    folder = store.folder("safe-video")
    (folder / "renders").mkdir(exist_ok=True)
    (folder / "renders" / "preview_16x9.mp4").write_bytes(b"p" * 1000)
    (folder / "renders" / "video_16x9.mp4").write_bytes(b"v" * 5000)  # a finished video
    ai = folder / "images" / "ai"
    ai.mkdir(parents=True)
    (ai / "scene-001-used.png").write_bytes(b"u" * 300)
    (ai / "scene-001-spare.png").write_bytes(b"s" * 400)
    project = store.load("safe-video")
    project.scenes[0].media = "images/ai/scene-001-used.png"
    store.save(project)
    (tmp / "cache").mkdir()
    (tmp / "cache" / "sample.mp3").write_bytes(b"c" * 200)

    usage = http.get("/api/storage").json()
    assert usage["previews"] == 1000 and usage["videos"] == 5000
    assert usage["candidates"] == 400 and usage["cache"] == 200 and usage["free"] > 0
    assert http.post("/api/storage/cleanup", json={}).status_code == 400

    freed = http.post("/api/storage/cleanup", json={"previews": True, "candidates": True}).json()
    assert freed == {"bytes": 1400, "files": 2}
    assert not (folder / "renders" / "preview_16x9.mp4").exists()
    assert (folder / "renders" / "video_16x9.mp4").exists()  # finished videos are never touched
    assert (ai / "scene-001-used.png").exists() and not (ai / "scene-001-spare.png").exists()
    assert (tmp / "cache" / "sample.mp3").exists()  # cache wasn't asked for
    assert http.post("/api/storage/cleanup", json={"cache": True}).json()["files"] == 1


def test_updates_from_a_repository(tmp_path, monkeypatch):
    from studio import updater

    for key in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(key, "t")
    for key in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(key, "t@x.example")
    origin, app_dir, dev = tmp_path / "origin.git", tmp_path / "app", tmp_path / "dev"
    git("init", "--bare", "-b", "main", str(origin), cwd=tmp_path)
    git("clone", str(origin), str(dev), cwd=tmp_path)
    (dev / "notes.txt").write_text("one")
    (dev / "frontend").mkdir()
    (dev / "frontend" / "package-lock.json").write_text("{}")
    git("add", ".", cwd=dev)
    git("commit", "-m", "First", cwd=dev)
    git("push", "-u", "origin", "HEAD:main", cwd=dev)
    git("clone", str(origin), str(app_dir), cwd=tmp_path)

    assert updater.info(tmp_path / "nowhere").git is False  # not a checkout: a plain message
    now = updater.info(app_dir, fetch=True)
    assert now.git and now.behind == 0 and now.branch == "main" and not now.dirty

    (dev / "notes.txt").write_text("two")
    git("commit", "-am", "Add the second note", cwd=dev)
    git("push", cwd=dev)
    found = updater.info(app_dir, fetch=True)
    assert found.behind == 1 and found.changes[0].title == "Add the second note"

    # npm rewriting its own lock file is not "your edit": it neither blocks nor breaks the update
    (app_dir / "frontend" / "package-lock.json").write_text('{"npm": "rewrote me"}')
    assert updater.info(app_dir).dirty is False
    (app_dir / "notes.txt").write_text("my own edit")  # your own changes: refused
    with pytest.raises(updater.UpdateError, match="changed files"):
        updater.apply(app_dir)
    git("checkout", "--", "notes.txt", cwd=app_dir)
    said = []
    done = updater.apply(app_dir, said.append)
    assert (app_dir / "notes.txt").read_text() == "two" and done.behind == 0
    assert said[0].startswith("Downloading 1 change") and "Updated" in said[-1]
    assert updater.apply(app_dir, said.append).behind == 0 and said[-1] == "Already up to date."


def test_the_update_and_log_endpoints_are_local_only(setup):
    http, _, _ = setup
    assert http.get("/api/update").status_code == 200
    assert http.get("/api/update/progress").json()["state"] == "idle"
    remote = TestClient(app, client=("203.0.113.9", 5000))
    for method, path in [
        ("get", "/api/logs"),
        ("get", "/api/storage"),
        ("post", "/api/update/start"),
    ]:
        assert getattr(remote, method)(path).status_code == 403
