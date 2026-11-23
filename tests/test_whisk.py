"""Google Whisk through the browser extension: the app's end of the bridge."""

import subprocess
import threading

import pytest
from fastapi.testclient import TestClient

from studio import image_studio, whisk
from studio.api import settings_api, whisk_api
from studio.api.main import app
from studio.api.projects import get_store
from studio.config import settings
from studio.models import Scene
from studio.projects import ProjectStore


def tiny_png() -> bytes:
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=32x18", "-frames:v", "1",
         "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "library_dir", tmp_path / "library")
    monkeypatch.setattr(settings, "use_whisk", True)
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "cloudflare_api_key", "")
    monkeypatch.setattr(whisk, "_last_seen", [0.0])
    monkeypatch.setattr(whisk, "_requests", {})
    store = ProjectStore(tmp_path / "projects")
    project = store.create("Whisk test", ["9:16"])
    project.scenes = [
        Scene(start=0, text="Romans ate mice.", image_prompt="Roman feast"),
        Scene(start=3, text="They kept them in jars.", image_prompt="Clay jars"),
    ]
    store.save(project)
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app), store
    app.dependency_overrides.clear()


class Extension(threading.Thread):
    """Plays the browser extension: asks for prompts, 'makes' pictures, sends them back."""

    def __init__(self, http, fail_on=None):
        super().__init__(daemon=True)
        self.http, self.fail_on, self.prompts, self.stop = http, fail_on, [], False

    def run(self):
        while not self.stop:
            got = self.http.get("/api/whisk/next?wait=1")
            if got.status_code != 200:
                continue
            job = got.json()
            self.prompts.append((job["prompt"], job["aspect"]))
            if self.fail_on and self.fail_on in job["prompt"]:
                self.http.post(f"/api/whisk/{job['id']}/error", json={"message": "Whisk said no"})
            else:
                self.http.post(f"/api/whisk/{job['id']}/result", content=tiny_png(),
                               headers={"content-type": "image/png"})  # fmt: skip


def test_pictures_are_drawn_by_the_extension_in_order(bridge):
    http, store = bridge
    assert image_studio.services() == ["Whisk"]  # nothing else is a backup
    assert image_studio.services(needs_picture_input=True) == []  # (restyle needs Gemini)
    whisk.touch()
    ext = Extension(http)
    ext.start()
    try:
        made = image_studio.generate(store, "whisk-test", 0, 1, False, "9:16")
        more = image_studio.generate(store, "whisk-test", 1, 1, False, "9:16")
    finally:
        ext.stop = True
    assert len(made) == len(more) == 1
    assert (store.folder("whisk-test") / made[0]).read_bytes() == tiny_png()
    (prompt, aspect), (second, _) = ext.prompts
    assert aspect == "portrait" and "Roman feast" in prompt and "Clay jars" in second
    assert "Make one picture" not in prompt and "/" not in prompt
    assert "Safe for all audiences" in prompt  # the safety rules go to Whisk too
    assert "narrator" not in prompt and len(prompt) < 600


def test_it_says_so_when_whisk_isnt_there(bridge):
    http, store = bridge
    with pytest.raises(image_studio.ImageError, match="extension isn't connected"):
        image_studio.generate(store, "whisk-test", 0, 1, False, "9:16")
    assert http.get("/api/whisk/status").json()["connected"] is False


def test_whisk_saying_no_and_taking_too_long(bridge, monkeypatch):
    http, store = bridge
    whisk.touch()
    ext = Extension(http, fail_on="Roman")
    ext.start()
    try:
        with pytest.raises(image_studio.ImageError, match="Whisk said no"):
            image_studio.generate(store, "whisk-test", 0, 1, False, "9:16")
    finally:
        ext.stop = True
    ext.join(timeout=10)  # (it must be really gone, or it would take the next prompt)
    whisk.touch()  # connected, but nobody takes the prompt
    monkeypatch.setattr(whisk, "PICKUP_SECONDS", 0.5)
    with pytest.raises(image_studio.ImageError, match="didn't take the prompt"):
        image_studio.generate(store, "whisk-test", 0, 1, False, "9:16")
    assert whisk.status()["pending"] == 0  # nothing is left waiting


def test_the_extension_api(bridge, tmp_path, monkeypatch):
    http, store = bridge
    assert http.get("/api/whisk/next?wait=0").status_code == 204
    assert http.get("/api/whisk/status").json()["connected"] is True  # (asking = being there)
    assert http.post("/api/whisk/nope/result", content=tiny_png()).status_code == 404
    assert http.post("/api/whisk/nope/error", json={}).status_code == 404
    request = whisk.Request(prompt="x", aspect="square")
    whisk._requests[request.id] = request
    bad = http.post(f"/api/whisk/{request.id}/result", content=b"<html>not a picture")
    assert bad.status_code == 400 and request.state == "error"
    ping = http.post("/api/whisk/ping")
    assert ping.json() == {"ok": True}
    zipped = http.get("/api/whisk/extension.zip")
    assert zipped.status_code == 200 and zipped.content[:2] == b"PK"

    monkeypatch.setattr(settings_api, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(whisk_api, "reload_settings", lambda: None)
    http.put("/api/whisk/enabled", json={"enabled": False})
    assert "STUDIO_USE_WHISK=false" in (tmp_path / ".env").read_text()


def test_the_prompt_for_whisk_is_one_clean_paragraph():
    scene = (
        "Make one picture for a scene of a video.\nScene: A/B feast\n"
        "Style: oil painting\n- No text, letters.\n- Fill the whole frame."
    )
    parts = [
        {"text": "Character reference 'Marcus'. red cloak"},
        {"inlineData": {}},
        {"text": scene},
    ]
    assert whisk.compact_prompt(parts) == (
        "A B feast Style: oil painting No text, letters. Fill the whole frame."
    )
    assert len(whisk.compact_prompt([{"text": "x " * 2000}])) <= 1200
