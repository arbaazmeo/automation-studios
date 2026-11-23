"""Phase 15: publishing to YouTube, with a pretend Google (no network)."""

import base64
import hashlib
import json
import os
import time
import urllib.parse
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from studio import publish, youtube
from studio.api.main import app
from studio.api.projects import get_store
from studio.config import settings
from studio.models import AudioClip, Scene
from studio.projects import ProjectStore
from studio.youtube import Response


class Google:
    """Answers YouTube's and Google's addresses the way they do (the parts we use)."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict, bytes | None]] = []
        self.token_expired = False
        self.upload_failures = 0  # PUTs answered 503 before things work
        self.reject_synthetic = False
        self.received = 0
        self.video_id = "vid12345678"
        self.thumbnail_status = 200

    def __call__(self, method, url, headers=None, data=None, timeout=0):
        headers = headers or {}
        self.calls.append((method, url, headers, data))
        if url.startswith(youtube.TOKEN_URL):
            form = dict(urllib.parse.parse_qsl((data or b"").decode()))
            if form["grant_type"] == "refresh_token" and self.token_expired:
                return Response(400, {}, b'{"error": "invalid_grant"}')
            body = {"access_token": "at-" + str(len(self.calls)), "expires_in": 3600}
            if form["grant_type"] == "authorization_code":
                body["refresh_token"] = "rt-secret"
            return Response(200, {}, json.dumps(body).encode())
        if url.startswith(youtube.REVOKE_URL):
            return Response(200, {}, b"{}")
        if "/channels?" in url:
            return Response(
                200, {}, b'{"items": [{"id": "UC1", "snippet": {"title": "My Channel"}}]}'
            )
        if "uploadType=resumable" in url and method == "POST":
            body = json.loads(data)
            if self.reject_synthetic and "containsSyntheticMedia" in body["status"]:
                return Response(
                    400, {}, b'{"error": {"message": "Unknown name containsSyntheticMedia"}}'
                )
            return Response(200, {"location": "https://upload.example/session1"}, b"")
        if url == "https://upload.example/session1":
            total = int(headers["Content-Range"].rsplit("/", 1)[1])
            if headers["Content-Range"].startswith("bytes */"):  # "where did you get to?"
                return (
                    Response(308, {"range": f"bytes=0-{self.received - 1}"}, b"")
                    if self.received
                    else Response(308, {}, b"")
                )
            if self.upload_failures:
                self.upload_failures -= 1
                return Response(503, {}, b"")
            self.received += len(data)
            if self.received >= total:
                return Response(200, {}, json.dumps({"id": self.video_id}).encode())
            return Response(308, {"range": f"bytes=0-{self.received - 1}"}, b"")
        if "thumbnails/set" in url:
            return Response(
                self.thumbnail_status,
                {},
                b'{"error": {"message": "not verified"}}'
                if self.thumbnail_status != 200
                else b"{}",
            )
        raise AssertionError(f"unexpected request {method} {url}")


@pytest.fixture
def world(tmp_path, monkeypatch):
    google = Google()
    monkeypatch.setattr(youtube, "request", google)
    monkeypatch.setattr(youtube.time, "sleep", lambda s: None)
    monkeypatch.setattr(youtube, "CHUNK", 262144)
    monkeypatch.setattr(settings, "library_dir", tmp_path / "library")
    monkeypatch.setattr(settings, "youtube_client_id", "cid.apps.example")
    monkeypatch.setattr(settings, "youtube_client_secret", "csecret")
    store = ProjectStore(tmp_path / "projects")
    project = store.create("A video", ["16:9"], "")
    project.scenes = [Scene(start=0, text="One")]
    project.audio_clips = [
        AudioClip(path="audio/m.mp3", name="Calm", credit='"Calm" by Ann, CC BY 4.0')
    ]
    store.save(project)
    video = store.folder("a-video") / "renders" / "video.mp4"
    video.parent.mkdir(exist_ok=True)
    video.write_bytes(b"v" * 700_000)
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app), store, google, tmp_path
    app.dependency_overrides.clear()


def connect(http):
    url = http.post("/api/publish/connect").json()["url"]
    query = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
    return query, http.get(
        "/api/publish/oauth/callback", params={"code": "the-code", "state": query["state"]}
    )


def test_signing_in_uses_pkce_and_keeps_only_the_refresh_token(world):
    http, store, google, tmp = world
    assert http.get("/api/publish/status").json() == {
        "configured": True, "connected": False, "channel": None, "problem": None,
        "redirect_uri": f"http://127.0.0.1:{settings.port}/api/publish/oauth/callback",
    }  # fmt: skip
    query, done = connect(http)
    assert done.status_code == 200 and "YouTube is connected" in done.text
    assert query["code_challenge_method"] == "S256" and "youtube.upload" in query["scope"]
    assert query["access_type"] == "offline" and query["client_id"] == "cid.apps.example"
    sent = dict(urllib.parse.parse_qsl(google.calls[0][3].decode()))
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(sent["code_verifier"].encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    assert challenge == query["code_challenge"] and sent["code"] == "the-code"
    token_file = tmp / "library" / "youtube-token.json"
    assert json.loads(token_file.read_text())["refresh_token"] == "rt-secret"
    if os.name != "nt":
        assert token_file.stat().st_mode & 0o777 == 0o600
    status = http.get("/api/publish/status").json()
    assert status["connected"] and status["channel"] == "My Channel"
    # the link is single-use, and a made-up state is refused
    again = http.get("/api/publish/oauth/callback", params={"code": "x", "state": query["state"]})
    assert again.status_code == 400 and "expired" in again.text
    assert (
        http.get("/api/publish/oauth/callback", params={"error": "access_denied"}).status_code
        == 400
    )
    assert http.post("/api/publish/disconnect").json()["connected"] is False
    assert not token_file.exists()


def test_a_connection_that_ends_is_explained(world):
    http, _, google, _ = world
    connect(http)
    token = youtube._load()
    token["expires_at"] = 0
    youtube._save(token)
    google.token_expired = True
    with pytest.raises(youtube.YouTubeError, match="ended the connection"):
        youtube.access_token()
    assert not youtube.connected()  # forgotten: Connect shows again


def test_rules_are_checked_before_anything_is_sent():
    now = datetime(2026, 12, 1, 12, tzinfo=UTC)
    ok = publish.PublishMeta(title="Fine", description="Words", tags=["a", "b"])
    assert publish.problems(ok, ok.description, now) == []
    bad = publish.PublishMeta(
        title="x" * 101, tags=["t" * 300, "u" * 300], publish_at="2026-12-01T12:05:00Z"
    )
    found = " ".join(publish.problems(bad, "é" * 3000 + "<", now))
    for words in ("101 characters", "5000 bytes", "can't contain", "500 characters", "15 minutes"):
        assert words in found
    assert "Write a title" in " ".join(publish.problems(publish.PublishMeta(), "", now))
    soon = publish.PublishMeta(
        title="T", publish_at=(now + timedelta(hours=2)).isoformat().replace("+00:00", "Z")
    )
    assert publish.problems(soon, "", now) == []
    assert publish.tidy_tags([" #Rome", "rome", "Mice ", "", "#"]) == ["Rome", "Mice"]


def test_the_description_gets_music_credits_once_and_shorts(world, monkeypatch):
    _, store, _, _ = world
    project = store.load("a-video")
    meta = publish.PublishMeta(title="T", description="Hello")
    text = publish.final_description(project, meta)
    assert text.count("CC BY 4.0") == 1 and text.startswith("Hello")
    meta.description = text
    assert publish.final_description(project, meta).count("CC BY 4.0") == 1  # not twice
    meta.append_credits = False
    meta.description = "Hello"
    assert "Calm" not in publish.final_description(project, meta)
    short = publish.VideoInfo(width=1080, height=1920, seconds=40, vertical=True, short=True)
    assert publish.final_description(project, meta, short).endswith("#Shorts")
    meta.shorts = False
    assert "#Shorts" not in publish.final_description(project, meta, short)
    assert "#Shorts" not in publish.final_description(
        project, publish.PublishMeta(), publish.VideoInfo()
    )


def upload(http, meta, video="renders/video.mp4"):
    started = http.post("/api/publish/a-video/upload", json={"meta": meta, "video": video})
    for _ in range(100):
        status = http.get("/api/publish/a-video/upload").json()
        if status["state"] != "running":
            return started, status
        time.sleep(0.05)
    raise AssertionError("still running")


def test_a_video_is_uploaded_in_pieces_and_remembered(world, monkeypatch, tmp_path):
    http, store, google, _ = world
    monkeypatch.setattr(publish, "make_thumbnail", lambda project, folder: tmp_path / "t.jpg")
    (tmp_path / "t.jpg").write_bytes(b"jpg")
    connect(http)
    meta = {
        "title": "Why Romans ate mice",
        "description": "Dormice.",
        "tags": ["rome"],
        "privacy": "unlisted",
    }
    started, status = upload(http, meta)
    assert started.status_code == 202 and status["state"] == "done"
    assert (
        status["url"] == "https://youtu.be/vid12345678"
        and status["sent"] == status["total"] == 700_000
    )
    init = next(c for c in google.calls if "uploadType=resumable" in c[1])
    body = json.loads(init[3])
    assert (
        body["snippet"]["title"] == "Why Romans ate mice"
        and "CC BY 4.0" in body["snippet"]["description"]
    )
    assert body["status"] == {
        "privacyStatus": "unlisted",
        "selfDeclaredMadeForKids": False,
        "containsSyntheticMedia": True,
    }
    assert init[2]["X-Upload-Content-Length"] == "700000" and init[2]["Authorization"].startswith(
        "Bearer "
    )
    ranges = [
        c[2]["Content-Range"] for c in google.calls if c[1] == "https://upload.example/session1"
    ]
    assert ranges == [
        "bytes 0-262143/700000",
        "bytes 262144-524287/700000",
        "bytes 524288-699999/700000",
    ]
    assert any("thumbnails/set?videoId=vid12345678" in c[1] for c in google.calls)
    history = http.get("/api/publish/a-video").json()["history"]
    assert history[0]["video_id"] == "vid12345678" and history[0]["privacy"] == "unlisted"
    saved = http.get("/api/publish/a-video").json()["meta"]  # what you wrote is kept for next time
    assert saved["title"] == "Why Romans ate mice" and saved["tags"] == ["rome"]


def test_a_schedule_keeps_it_private_until_then(world, monkeypatch):
    http, _, google, _ = world
    monkeypatch.setattr(
        publish,
        "make_thumbnail",
        lambda project, folder: (_ for _ in ()).throw(publish.MediaError("no ffmpeg")),
    )
    connect(http)
    when = (datetime.now(UTC) + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _, status = upload(http, {"title": "Later", "privacy": "public", "publish_at": when})
    init = json.loads(next(c for c in google.calls if "uploadType=resumable" in c[1])[3])
    assert init["status"]["privacyStatus"] == "private" and init["status"]["publishAt"] == when
    assert (
        status["state"] == "done" and "thumbnail wasn't set" in status["note"]
    )  # the video still went up
    saved = http.get("/api/publish/a-video").json()["meta"]
    assert saved["publish_at"] is None  # a schedule is for one upload only


def test_hiccups_are_survived_and_refusals_explained(world, monkeypatch):
    http, _, google, _ = world
    monkeypatch.setattr(
        publish,
        "make_thumbnail",
        lambda project, folder: (_ for _ in ()).throw(publish.MediaError("x")),
    )
    connect(http)
    google.upload_failures = 2  # the connection drops twice, then it resumes
    google.reject_synthetic = True  # an older API that doesn't know the AI-content flag
    _, status = upload(http, {"title": "Resilient"})
    assert status["state"] == "done"
    inits = [json.loads(c[3]) for c in google.calls if "uploadType=resumable" in c[1]]
    assert len(inits) == 2 and "containsSyntheticMedia" not in inits[1]["status"]
    # nothing is sent when the rules say no, or you aren't connected
    assert (
        http.post(
            "/api/publish/a-video/upload",
            json={"meta": {"title": ""}, "video": "renders/video.mp4"},
        ).status_code
        == 400
    )
    http.post("/api/publish/disconnect")
    refused = http.post(
        "/api/publish/a-video/upload", json={"meta": {"title": "T"}, "video": "renders/video.mp4"}
    )
    assert refused.status_code == 400 and "isn't connected" in refused.json()["detail"]
    assert (
        http.post(
            "/api/publish/a-video/upload", json={"meta": {"title": "T"}, "video": "../project.json"}
        ).status_code
        == 404
    )


def test_check_edit_and_local_only(world):
    http, store, _, _ = world
    checked = http.post(
        "/api/publish/a-video/check", json={"meta": {"title": "T", "description": "D"}, "video": ""}
    ).json()
    assert "CC BY 4.0" in checked["description"] and checked["problems"] == []
    assert http.put(
        "/api/publish/a-video", json={"title": "Mine", "tags": ["#x", "x", "y"]}
    ).json()["tags"] == ["x", "y"]
    assert http.get("/api/publish/a-video").json()["meta"]["title"] == "Mine"
    assert http.get("/api/publish/missing").status_code == 404
    remote = TestClient(app, client=("203.0.113.9", 5000))
    assert remote.get("/api/publish/status").status_code == 403
    assert remote.post("/api/publish/connect").status_code == 403
    assert http.post("/api/publish/connect").status_code == 200
    settings.youtube_client_id = ""
    assert http.post("/api/publish/connect").status_code == 400
