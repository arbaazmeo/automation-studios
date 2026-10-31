"""Phase 12: Image Studio, with a fake Gemini that returns real (tiny) pictures."""

import base64
import io
import subprocess
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from studio import image_studio
from studio.api.main import app
from studio.api.projects import get_store
from studio.config import settings
from studio.models import Scene
from studio.projects import ProjectStore


def tiny_png(color="red") -> bytes:
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=32x18",
         "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip


class FakeGemini:
    def __init__(self, answer=None):
        self.calls = []
        self.answer = answer

    def __call__(self, model, body):
        self.calls.append((model, body))
        if self.answer:
            return self.answer(model, body)
        data = base64.b64encode(tiny_png()).decode()
        return {
            "candidates": [
                {"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": data}}]}}
            ]
        }


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "library_dir", tmp_path / "library")
    monkeypatch.setattr(settings, "gemini_api_key", "g-test")
    fake = FakeGemini()
    monkeypatch.setattr(image_studio, "call_gemini", fake)
    monkeypatch.setattr(settings, "free_only", False)
    monkeypatch.setattr(settings, "cloudflare_api_key", "")
    monkeypatch.setattr(image_studio, "sleep", lambda seconds: None)  # never really wait
    monkeypatch.setattr(image_studio, "fetch", lambda request, service: (_ for _ in ()).throw(
        image_studio.ImageError(f"{service} offline in tests")))  # fmt: skip
    store = ProjectStore(tmp_path / "projects")
    project = store.create("Pictures", ["9:16"])
    project.scenes = [
        Scene(start=0, text="Romans ate mice.", image_prompt="Roman feast with dormice"),
        Scene(start=3, text="They kept them in jars."),
    ]
    store.save(project)
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app), store, fake
    app.dependency_overrides.clear()


def test_library_look_generate_and_approve(setup):
    http, store, fake = setup
    assert http.get("/api/image-studio/status").json()["ready"] is True

    def upload(file, color, **form):
        files = {"file": (f"{file}.png", tiny_png(color), "image/png")}
        return http.post("/api/library/refs", data=form, files=files).json()

    hero = upload("marcus", "blue", kind="subject", name="Marcus", notes="red cloak")
    style = upload("oil", "green", kind="style", name="Oil paint")
    assert http.get(f"/api/library/files/{hero['file']}").status_code == 200
    bad = http.post(
        "/api/library/refs", data={"kind": "style"}, files={"file": ("x.gif", b"GIF", "image/gif")}
    )
    assert bad.status_code == 400

    look = {"subjects": [hero["id"]], "style": style["id"], "style_text": "warm oil painting"}
    assert http.put("/api/projects/pictures/image-studio/look", json=look).status_code == 200
    assert (
        http.put("/api/projects/pictures/image-studio/look", json={"style": "nope"}).status_code
        == 400
    )

    made = http.post(
        "/api/projects/pictures/image-studio/generate", json={"index": 0, "count": 2}
    ).json()
    assert len(made["made"]) == 2 and len(made["candidates"]) == 2
    model, body = fake.calls[0]
    assert model == settings.image_model
    config = body["generationConfig"]
    assert (
        config["responseModalities"] == ["IMAGE"] and config["imageConfig"]["aspectRatio"] == "9:16"
    )
    parts = body["contents"][0]["parts"]
    texts = " ".join(p.get("text", "") for p in parts)
    assert sum("inlineData" in p for p in parts) == 2  # the character and the style
    assert (
        "Roman feast with dormice" in texts and "warm oil painting" in texts and "Marcus" in texts
    )
    assert "No text" in texts

    # scene 2 has no picture prompt: its narration is used
    http.post("/api/projects/pictures/image-studio/generate", json={"index": 1})
    assert "They kept them in jars." in fake.calls[-1][1]["contents"][0]["parts"][-1]["text"]

    picked = made["made"][1]
    project = http.post(
        "/api/projects/pictures/image-studio/approve", json={"index": 0, "path": picked}
    ).json()
    assert project["scenes"][0]["media"] == picked
    outside = http.post(
        "/api/projects/pictures/image-studio/approve", json={"index": 0, "path": "../../x.png"}
    )
    assert outside.status_code == 400

    # restyle: the current picture goes along to be redrawn
    http.post("/api/projects/pictures/image-studio/generate", json={"index": 0, "restyle": True})
    assert sum("inlineData" in p for p in fake.calls[-1][1]["contents"][0]["parts"]) == 3

    view = http.get("/api/projects/pictures/image-studio").json()
    assert view["aspect"] == "9:16" and view["scenes"][0]["media"] == picked
    assert (
        http.put(
            "/api/projects/pictures/image-studio/prompt", json={"index": 1, "prompt": "Clay jars"}
        ).status_code
        == 200
    )
    assert store.load("pictures").scenes[1].image_prompt == "Clay jars"

    pictures = http.get("/api/projects/pictures/image-studio/zip")
    assert pictures.status_code == 200
    assert zipfile.ZipFile(io.BytesIO(pictures.content)).namelist() == ["scene-001.png"]

    assert http.delete(f"/api/library/refs/{hero['id']}").status_code == 200
    assert [r["name"] for r in http.get("/api/library/refs").json()] == ["Oil paint"]


def test_refusals_and_backup_model(setup, monkeypatch):
    http, store, fake = setup
    fake.answer = lambda model, body: {"promptFeedback": {"blockReason": "SAFETY"}}
    refused = http.post("/api/projects/pictures/image-studio/generate", json={"index": 0})
    assert refused.status_code == 400 and "safety" in refused.json()["detail"]

    def missing_then_ok(model, body):
        if model != image_studio.BACKUP_MODEL:
            raise image_studio.ModelMissing("not found")
        data = base64.b64encode(tiny_png()).decode()
        return {
            "candidates": [
                {"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": data}}]}}
            ]
        }

    fake.answer = missing_then_ok
    assert (
        http.post("/api/projects/pictures/image-studio/generate", json={"index": 0}).status_code
        == 200
    )
    assert [m for m, _ in fake.calls[-2:]] == [settings.image_model, image_studio.BACKUP_MODEL]

    monkeypatch.setattr(settings, "gemini_api_key", "")
    failed = http.post("/api/projects/pictures/image-studio/generate", json={"index": 0})
    assert failed.status_code == 400 and "Pollinations" in failed.json()["detail"]


def test_make_all(setup):
    http, store, fake = setup
    started = http.post("/api/projects/pictures/image-studio/bulk", json={"only_missing": True})
    assert started.status_code == 202 and started.json()["total"] == 2
    for _ in range(100):
        status = http.get("/api/projects/pictures/image-studio/bulk").json()
        if status["state"] != "running":
            break
        time.sleep(0.1)
    assert status["state"] == "done" and status["done"] == 2 and not status["failed"]
    assert all(s.media for s in store.load("pictures").scenes)
    # everything has a picture now: nothing left to do
    assert http.post("/api/projects/pictures/image-studio/bulk", json={}).json()["total"] == 0


def test_free_services(setup, monkeypatch):
    """Free mode never uses Gemini's paid picture model: Cloudflare, then Pollinations."""
    http, store, fake = setup
    sent = []

    def free_fetch(request, service):
        sent.append((service, request.full_url, request.data))
        if service == "Cloudflare":
            raise image_studio.ImageError("free limit used up")
        return tiny_png("purple") * 50, "image/png"  # (big enough to count as a picture)

    monkeypatch.setattr(image_studio, "fetch", free_fetch)
    monkeypatch.setattr(settings, "free_only", True)
    monkeypatch.setattr(settings, "cloudflare_api_key", "cf-token")
    monkeypatch.setattr(settings, "cloudflare_account_id", "acc123")
    monkeypatch.setattr(image_studio, "sleep", lambda seconds: None)
    status = http.get("/api/image-studio/status").json()
    assert status["services"] == ["Cloudflare", "Pollinations"] and status["free_only"]

    made = http.post("/api/projects/pictures/image-studio/generate", json={"index": 0})
    assert made.status_code == 200, made.text
    assert fake.calls == []  # Gemini never asked
    (cf, cf_url, cf_body), (pol, pol_url, _) = sent
    assert (
        cf == "Cloudflare"
        and "/accounts/acc123/ai/run/@cf/black-forest-labs/flux-1-schnell" in cf_url
    )
    assert b'"width": 768' in cf_body and b'"height": 1344' in cf_body  # 9:16
    assert (
        pol == "Pollinations" and "width=768&height=1344" in pol_url and "Roman%20feast" in pol_url
    )

    approved = http.post("/api/projects/pictures/image-studio/approve",
                         json={"index": 0, "path": made.json()["made"][0]})  # fmt: skip
    restyle = http.post(
        "/api/projects/pictures/image-studio/generate", json={"index": 0, "restyle": True}
    )
    assert approved.status_code == 200 and restyle.status_code == 400
    assert "free mode" in restyle.json()["detail"]


def test_gemini_without_picture_allowance_says_so(setup):
    """A key on Gemini's free tier gets "limit: 0" for picture models: say what to do,
    not "wait a minute"."""
    from studio.image_studio import NO_QUOTA, quota_message

    free_tier = (
        '{"error": {"code": 429, "message": "Quota exceeded for metric: '
        'generate_content_free_tier_requests, limit: 0"}}'
    )
    assert quota_message(free_tier) == NO_QUOTA and "billing" in NO_QUOTA
    assert "wait a minute" in quota_message('{"error": {"message": "Resource exhausted"}}')


def test_pollinations_waits_its_turn(setup, monkeypatch):
    """Without a key Pollinations allows 1 picture / 45 s per computer and answers 402
    "Retry after 45s": the app waits that long and tries again, instead of failing."""
    http, store, fake = setup
    monkeypatch.setattr(settings, "free_only", True)
    monkeypatch.setattr(settings, "pollinations_api_key", "")
    waited, answers = [], iter(["busy", "ok", "ok"])

    def busy_then_ok(request, service):
        if next(answers) == "busy":
            raise image_studio.ServiceError("Pollinations is busy", 402, wait=45.0)
        return tiny_png() * 50, "image/png"

    monkeypatch.setattr(image_studio, "fetch", busy_then_ok)
    monkeypatch.setattr(image_studio, "sleep", waited.append)
    assert http.get("/api/image-studio/status").json()["seconds_per_picture"] == 46
    first = http.post("/api/projects/pictures/image-studio/generate", json={"index": 0})
    assert first.status_code == 200, first.text
    assert 46 in waited  # waited what it asked (+1 s), then got the picture
    http.post("/api/projects/pictures/image-studio/generate", json={"index": 1})
    assert waited[-1] > 40  # and kept the free pace before the next picture
    assert image_studio.retry_after("Free limit reached. Retry after 44s, or get a key", None) == 44


def test_pollinations_key_without_budget_falls_back_to_free(setup, monkeypatch):
    """A key whose own budget is 0 answers 402 (no "retry after"): the free keyless
    address is used instead, so pictures still get drawn."""
    http, store, fake = setup
    monkeypatch.setattr(settings, "free_only", True)
    monkeypatch.setattr(settings, "pollinations_api_key", "sk_test")
    monkeypatch.setattr(image_studio, "_key_without_budget", [False])
    urls = []

    def fetch(request, service):
        urls.append(request.full_url)
        if "gen.pollinations.ai" in request.full_url:
            raise image_studio.ServiceError("API key budget too low", 402)
        return tiny_png() * 50, "image/png"

    monkeypatch.setattr(image_studio, "fetch", fetch)
    made = http.post("/api/projects/pictures/image-studio/generate", json={"index": 0})
    assert made.status_code == 200, made.text
    assert "gen.pollinations.ai" in urls[0] and "image.pollinations.ai" in urls[1]
    http.post("/api/projects/pictures/image-studio/generate", json={"index": 1})
    assert "image.pollinations.ai" in urls[2]  # remembered: no more paid tries
