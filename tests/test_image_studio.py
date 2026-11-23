"""Phase 12: Image Studio, with a fake Gemini that returns real (tiny) pictures."""

import base64
import io
import json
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


def test_instructions_and_the_voice_go_into_every_picture(setup):
    http, store, fake = setup
    look = {"instructions": "Same boy in a blue hoodie in every picture", "follow_voice": True}
    http.put("/api/projects/pictures/image-studio/look", json=look)
    http.post("/api/projects/pictures/image-studio/generate", json={"index": 1})
    text = fake.calls[-1][1]["contents"][0]["parts"][-1]["text"]
    assert "Same boy in a blue hoodie" in text and "picture 2 of 2" in text
    assert "Romans ate mice." in text  # what the narrator said just before
    # switched off: no story context
    http.put("/api/projects/pictures/image-studio/look", json={**look, "follow_voice": False})
    http.post("/api/projects/pictures/image-studio/generate", json={"index": 1})
    text = fake.calls[-1][1]["contents"][0]["parts"][-1]["text"]
    assert "picture 2 of 2" not in text and "Same boy" in text


def test_copy_all_prompts(setup):
    http, store, fake = setup
    look = {"style_text": "warm oil painting", "instructions": "Keep the same feast hall"}
    http.put("/api/projects/pictures/image-studio/look", json=look)
    sheet = http.get("/api/projects/pictures/image-studio/prompts").json()
    assert len(sheet["prompts"]) == 2
    first = sheet["prompts"][0]
    assert first.startswith("Roman feast with dormice.") and "warm oil painting" in first
    assert "Keep the same feast hall" in first and "Tall 9:16" in first
    assert "An illustration of: They kept them in jars." in sheet["prompts"][1]
    text = sheet["text"]
    assert text.index("--- Scene 1 (0:00) ---") < text.index("--- Scene 2 (0:03) ---")
    assert "Voice: “Romans ate mice.”" in text and "1.png" in text


def test_import_pictures_in_order(setup):
    http, store, fake = setup
    url = "/api/projects/pictures/image-studio/import"

    def send(names, first=0, data=None):
        files = [("files", (n, data or tiny_png(c), "image/png")) for n, c in names]
        return http.post(url, files=files, data={"first": str(first)})

    done = send([("1.png", "red"), ("2.png", "blue")])
    assert done.status_code == 200 and done.json() == {"scenes": [0, 1]}
    scenes = store.load("pictures").scenes
    assert all(s.media and "-mine-" in s.media for s in scenes)
    folder = store.folder("pictures")
    assert (folder / scenes[0].media).read_bytes() == tiny_png("red")
    # kept as candidates too
    view = http.get("/api/projects/pictures/image-studio").json()
    assert view["scenes"][1]["candidates"] == [scenes[1].media]
    # start at scene 2
    assert send([("x.png", "green")], first=1).json() == {"scenes": [1]}
    assert (folder / store.load("pictures").scenes[1].media).read_bytes() == tiny_png("green")
    # refusals: too many, not a picture, no such scene
    assert "only 1 scenes" in send([("a.png", "red"), ("b.png", "red")], first=1).json()["detail"]
    assert send([("a.png", "red")], data=b"<html>").status_code == 400
    assert send([("a.gif", "red")]).status_code == 400
    assert send([("a.png", "red")], first=5).status_code == 400


def test_match_prompts_to_the_voice(setup, monkeypatch):
    http, store, fake = setup
    from studio import script_writer

    asked = []

    def ask(system, prompt, schema):
        asked.append(prompt)
        return schema(prompts=["A Roman feast hall, dormice on silver plates", "Clay jars"]), "Groq"

    monkeypatch.setattr(script_writer, "_ask", ask)
    http.put("/api/projects/pictures/image-studio/look", json={"instructions": "Night scenes"})
    done = http.post("/api/projects/pictures/image-studio/match-prompts").json()
    assert done["provider"] == "Groq" and done["prompts"][1] == "Clay jars"
    assert store.load("pictures").scenes[0].image_prompt.startswith("A Roman feast hall")
    assert "Night scenes" in asked[0] and "2. Narration: They kept them in jars." in asked[0]

    def fails(system, prompt, schema):
        raise script_writer.ScriptError("Add a Groq key")

    monkeypatch.setattr(script_writer, "_ask", fails)
    assert http.post("/api/projects/pictures/image-studio/match-prompts").status_code == 400


def test_make_all_works_without_gemini(setup, monkeypatch):
    """Free services can draw everything: "Draw all" doesn't need a Gemini key."""
    http, store, fake = setup
    monkeypatch.setattr(settings, "gemini_api_key", "")
    started = http.post("/api/projects/pictures/image-studio/bulk", json={})
    assert started.status_code == 202
    for _ in range(100):
        if http.get("/api/projects/pictures/image-studio/bulk").json()["state"] != "running":
            break
        time.sleep(0.1)


def test_long_videos_are_planned_in_parts(setup, monkeypatch):
    http, store, fake = setup
    from studio import script_writer

    project = store.load("pictures")
    project.scenes = [Scene(start=i * 4, text=f"Line {i + 1}.") for i in range(65)]
    store.save(project)
    asked = []

    def ask(system, prompt, schema):
        asked.append(prompt)
        n = prompt.count("Narration:")
        return schema(prompts=[f"Picture {len(asked)}-{k}" for k in range(n)]), "Groq"

    monkeypatch.setattr(script_writer, "_ask", ask)
    image_studio.match_prompts(store, "pictures")
    assert len(asked) == 3 and "scenes 61-65" in asked[2]
    assert "Prompts already written" in asked[1] and "30. Picture 1-29" in asked[1]
    prompts = [s.image_prompt for s in store.load("pictures").scenes]
    assert prompts[0] == "Picture 1-0" and prompts[64] == "Picture 3-4"


def test_house_rules_and_the_block_list(setup):
    http, store, fake = setup
    from studio import rules

    saved = http.put(
        "/api/rules",
        json={"instructions": " Same hero. ", "blocked": ["Gore", " blood ", "gore", ""]},
    ).json()
    assert saved["house"] == {"instructions": "Same hero.", "blocked": ["blood", "Gore"]}
    assert "no nudity" in saved["safe_rules"]
    assert http.get("/api/rules").json()["house"]["instructions"] == "Same hero."
    assert rules.clean_prompt("A goreish Gore scene with BLOOD, ok") == "A goreish scene with , ok"
    assert rules.found_blocked("some blood here") == ["blood"]
    # a new project starts with the house rules; the box can be changed per project
    new = http.post("/api/projects", json={"title": "Rules test", "formats": ["16:9"]}).json()
    assert new["instructions"] == "Same hero."
    changed = http.patch(f"/api/projects/{new['slug']}", json={"instructions": "Night only."})
    assert changed.json()["instructions"] == "Night only."

    # blocked words never reach a picture prompt; the project's rules and safety do
    project = store.load("pictures")
    project.instructions = "Always at night."
    store.save(project)
    http.put(
        "/api/projects/pictures/image-studio/prompt", json={"index": 0, "prompt": "Gore feast"}
    )
    http.post("/api/projects/pictures/image-studio/generate", json={"index": 0})
    text = fake.calls[-1][1]["contents"][0]["parts"][-1]["text"]
    assert "Gore" not in text and "feast" in text
    assert "Always at night." in text and "no nudity" in text
    sheet = http.get("/api/projects/pictures/image-studio/prompts").json()["prompts"][0]
    assert "Always at night." in sheet and "Safe for all audiences" in sheet and "Gore" not in sheet


def test_prompt_lists_pasted_from_a_chat(setup):
    http, store, fake = setup
    parse = image_studio.parse_prompt_list
    chat = (
        "Here are your prompts:\n\n**1. Prompt:** A Roman feast, dormice on silver plates,\n"
        "warm candle light\n2) “A clay jar in a dark kitchen”\n\nScene 3 - A party\n"
    )
    assert parse(chat) == [
        (1, "A Roman feast, dormice on silver plates, warm candle light"),
        (2, "A clay jar in a dark kitchen"),
        (3, "A party"),
    ]
    assert parse("First picture\n\nSecond picture") == [
        (None, "First picture"),
        (None, "Second picture"),
    ]
    assert parse("one\ntwo\nthree") == [(None, "one"), (None, "two"), (None, "three")]
    assert parse("   \n") == []

    url = "/api/projects/pictures/image-studio/prompts"
    done = http.put(url, json={"text": "1. Feast\n2. Jars"}).json()
    assert done["applied"] == [0, 1] and done["warnings"] == []
    assert [s.image_prompt for s in store.load("pictures").scenes] == ["Feast", "Jars"]
    # numbers are the scenes: prompt 2 only changes scene 2
    http.put(url, json={"text": "2. Only the second"})
    assert [s.image_prompt for s in store.load("pictures").scenes] == ["Feast", "Only the second"]
    # no numbers: from the chosen scene on; a warning for scenes left without one
    http.put(url, json={"text": "Alpha\n\nBeta", "first": 0})
    assert [s.image_prompt for s in store.load("pictures").scenes] == ["Alpha", "Beta"]
    short = http.put(url, json={"text": "Gamma"}).json()
    assert "1 scene(s) have no prompt" in short["warnings"][0]
    # refusals
    too_many = http.put(url, json={"text": "1. a\n2. b\n3. c"})
    assert too_many.status_code == 400 and "no scene 3" in too_many.json()["detail"]
    assert http.put(url, json={"text": "1. a\n1. b"}).status_code == 400
    assert http.put(url, json={"text": " "}).status_code == 400
    http.put("/api/rules", json={"blocked": ["nude"]})
    warned = http.put(url, json={"text": "1. A nude statue"}).json()
    assert "blocked word" in warned["warnings"][0]


def test_gateway_pictures_and_settings(setup, monkeypatch, tmp_path):
    """An OpenAI-compatible gateway can draw the pictures; Settings stores where it is."""
    from studio.api import settings_api

    http, store, fake = setup
    monkeypatch.setattr(settings_api, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(settings_api, "reload_settings", lambda: None)
    for name, value in [
        ("gateway_url", "http://localhost:20128/v1"), ("gateway_images", True),
        ("gateway_image_model", "flux/schnell"), ("gateway_api_key", "sk-test"),
    ]:  # fmt: skip
        monkeypatch.setattr(settings, name, value)
    assert image_studio.services()[0] == "Gateway"
    assert image_studio.services(needs_picture_input=True) == [
        "Gemini"
    ]  # (restyle: not the gateway)

    asked = []

    def fetch(request, service):
        asked.append((request.full_url, request.headers, request.data))
        data = base64.b64encode(tiny_png()).decode()
        return json.dumps({"data": [{"b64_json": data}]}).encode(), "application/json"

    monkeypatch.setattr(image_studio, "fetch", fetch)
    made = http.post("/api/projects/pictures/image-studio/generate", json={"index": 0}).json()
    assert len(made["made"]) == 1 and not fake.calls  # Gemini wasn't needed
    url, headers, body = asked[0]
    assert url == "http://localhost:20128/v1/images/generations"
    assert headers["Authorization"] == "Bearer sk-test"
    sent = json.loads(body)
    assert sent["model"] == "flux/schnell" and sent["size"] == "768x1344"

    # a picture address instead of the picture itself
    def by_address(request, service):
        if request.full_url.endswith("/images/generations"):
            return json.dumps({"data": [{"url": "http://x/y.png"}]}).encode(), "application/json"
        return tiny_png(), "image/png"

    monkeypatch.setattr(image_studio, "fetch", by_address)
    assert (
        http.post("/api/projects/pictures/image-studio/generate", json={"index": 1}).status_code
        == 200
    )

    # settings
    body = {"url": "http://localhost:20128/v1/", "model": "auto", "images": True}
    saved = http.put("/api/settings/gateway", json={**body, "image_model": "flux/schnell"}).json()
    assert saved["url"] == "http://localhost:20128/v1" and saved["key_set"] is True
    env = (tmp_path / ".env").read_text()
    assert "STUDIO_GATEWAY_URL=http://localhost:20128/v1" in env and "sk-test" not in env
    assert http.put("/api/settings/gateway", json={"url": "ftp://x"}).status_code == 400
    assert http.put("/api/settings/gateway", json={"model": "a b"}).status_code == 400
