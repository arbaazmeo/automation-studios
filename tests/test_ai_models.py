"""Groq and Gemini model settings, the fallbacks, and the "what can my key use" check.

Nothing here talks to the real services: every request is pretended."""

import io
import json
import logging
import urllib.error
import urllib.request

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from studio import ai_models, script_writer
from studio.api import settings_api
from studio.api.main import app
from studio.config import Settings, settings
from studio.script_writer import Gemini, Groq, ScriptError

GROQ_KEY = "gsk_SECRETKEY1234567890"
GEMINI_KEY = "AIzaSECRETKEY1234567890"


class Ping(BaseModel):
    ok: bool


def http_error(code: int, body: str = "") -> urllib.error.HTTPError:
    return urllib.error.HTTPError("u", code, "x", {}, io.BytesIO(body.encode()))


def error_body(message: str) -> str:
    return json.dumps({"error": {"message": message}})


# ---------------------------------------------------------------- where the model ids live
def test_defaults_and_overrides(monkeypatch):
    for name in ("STUDIO_GROQ_MODEL", "STUDIO_GROQ_BACKUP_MODEL", "STUDIO_GEMINI_MODEL",
                 "STUDIO_GEMINI_BACKUP_MODEL"):  # fmt: skip
        monkeypatch.delenv(name, raising=False)
    fresh = Settings(_env_file=None)
    assert (fresh.groq_model, fresh.groq_backup_model) == (
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
    )
    assert (fresh.gemini_model, fresh.gemini_backup_model) == (
        "gemini-3.8-flash",
        "gemini-2.5-flash",
    )
    monkeypatch.setenv("STUDIO_GROQ_MODEL", "my/model")
    monkeypatch.setenv("STUDIO_GEMINI_BACKUP_MODEL", "")
    custom = Settings(_env_file=None)
    assert custom.groq_model == "my/model" and custom.gemini_backup_model == ""


def test_the_providers_read_the_models_from_settings(monkeypatch):
    monkeypatch.setattr(settings, "free_only", True)
    monkeypatch.setattr(settings, "groq_api_key", GROQ_KEY)
    monkeypatch.setattr(settings, "gemini_api_key", GEMINI_KEY)
    monkeypatch.setattr(settings, "groq_model", "g/main")
    monkeypatch.setattr(settings, "groq_backup_model", "g/backup")
    monkeypatch.setattr(settings, "gemini_model", "gem-main")
    monkeypatch.setattr(settings, "gemini_backup_model", "gem-backup")
    groq, gemini = script_writer.providers()
    assert (groq.model, groq.BACKUP_MODEL) == ("g/main", "g/backup")
    assert (gemini.model, gemini.backup) == ("gem-main", "gem-backup")


# ---------------------------------------------------------------- Groq: nothing is hidden
def test_groq_reports_every_models_reason(monkeypatch):
    tried = []

    def post(body):
        tried.append(body["model"])
        raise http_error(404, error_body(f"The model `{body['model']}` does not exist"))

    groq = Groq(GROQ_KEY, "main-model", "backup-model")
    monkeypatch.setattr(groq, "_post", post)
    with pytest.raises(ScriptError) as err:
        groq.ask("s", "p", Ping)
    text = str(err.value)
    assert "main-model" in text and "backup-model" in text and text.count("404") == 2
    assert "any model" in text and GROQ_KEY not in text
    assert tried == ["main-model", "backup-model"]


def test_groq_no_backup_and_one_model_keep_the_plain_message(monkeypatch):
    monkeypatch.setattr(Groq, "_post", lambda self, body: (_ for _ in ()).throw(
        http_error(404, error_body("no such model"))))  # fmt: skip
    with pytest.raises(ScriptError) as err:
        Groq(GROQ_KEY, "main-model", "").ask("s", "p", Ping)
    assert str(err.value) == "Groq error (404): no such model"  # (as before)


def test_groq_uses_the_backup_when_the_main_model_is_gone(monkeypatch):
    def post(body):
        if body["model"] == "main-model":
            raise http_error(404, error_body("gone"))
        return {"choices": [{"message": {"content": '{"ok": true}'}}]}

    groq = Groq(GROQ_KEY, "main-model", "backup-model")
    monkeypatch.setattr(groq, "_post", post)
    assert groq.ask("s", "p", Ping) == Ping(ok=True)


def test_groq_keeps_the_first_failure_when_the_backup_answers_badly(monkeypatch):
    def post(body):
        if body["model"] == "main-model":
            raise http_error(404, error_body("gone"))
        return {"choices": [{"message": {"content": "not json"}}]}

    groq = Groq(GROQ_KEY, "main-model", "backup-model")
    monkeypatch.setattr(groq, "_post", post)
    with pytest.raises(ScriptError) as err:
        groq.ask("s", "p", Ping)
    assert "main-model" in str(err.value) and "gone" in str(err.value)


# ---------------------------------------------------------------- Gemini
def gemini_urlopen(monkeypatch, behave):
    seen = []

    def urlopen(request, timeout=None):
        seen.append((request.full_url, dict(request.header_items())))
        return behave(request.full_url)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return seen


class Reply:
    def __init__(self, text):
        self.text = text

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def read(self):
        return json.dumps({"candidates": [{"content": {"parts": [{"text": self.text}]}}]}).encode()


def test_gemini_tries_the_backup_on_404_and_never_puts_the_key_in_the_address(monkeypatch):
    def behave(url):
        if "gem-main" in url:
            raise http_error(404, error_body("no longer available to new users"))
        return Reply('{"ok": true}')

    seen = gemini_urlopen(monkeypatch, behave)
    assert Gemini(GEMINI_KEY, "gem-main", "gem-backup").ask("s", "p", Ping) == Ping(ok=True)
    assert [u.split("/models/")[1].split(":")[0] for u, _ in seen] == ["gem-main", "gem-backup"]
    assert all(GEMINI_KEY not in url for url, _ in seen)  # (it travels in a header)


def test_gemini_says_why_every_model_failed(monkeypatch):
    gemini_urlopen(
        monkeypatch, lambda url: (_ for _ in ()).throw(http_error(404, error_body("gone")))
    )
    with pytest.raises(ScriptError) as err:
        Gemini(GEMINI_KEY, "gem-main", "gem-backup").ask("s", "p", Ping)
    assert "gem-main" in str(err.value) and "gem-backup" in str(err.value)
    with pytest.raises(ScriptError) as one:
        Gemini(GEMINI_KEY, "gem-main", "").ask("s", "p", Ping)
    assert str(one.value) == "Gemini error (404): gone"


def test_gemini_does_not_hide_other_errors_behind_the_backup(monkeypatch):
    seen = gemini_urlopen(monkeypatch, lambda url: (_ for _ in ()).throw(
        http_error(429, error_body("quota"))))  # fmt: skip
    with pytest.raises(ScriptError, match="429"):
        Gemini(GEMINI_KEY, "gem-main", "gem-backup").ask("s", "p", Ping)
    assert len(seen) == 1  # a used-up limit is reported, not papered over
    gemini_urlopen(monkeypatch, lambda url: (_ for _ in ()).throw(
        http_error(400, "API_KEY_INVALID")))  # fmt: skip
    with pytest.raises(ScriptError, match="didn't accept your API key"):
        Gemini(GEMINI_KEY, "gem-main", "gem-backup").ask("s", "p", Ping)


def test_keys_never_reach_the_log(monkeypatch, caplog):
    caplog.set_level(logging.DEBUG)
    gemini_urlopen(monkeypatch, lambda url: (_ for _ in ()).throw(
        http_error(404, error_body("gone"))))  # fmt: skip
    with pytest.raises(ScriptError):
        Gemini(GEMINI_KEY, "a", "b").ask("s", "p", Ping)
    assert GEMINI_KEY not in caplog.text


# ---------------------------------------------------------------- "what can my key use"
def listed(name: str, methods: list[str] | None = None) -> dict:
    return {"name": f"models/{name}", "supportedGenerationMethods": methods or ["generateContent"]}


class Provider:
    """A pretend Groq/Gemini: answers the model list and the tiny test requests."""

    def __init__(self):
        self.calls = []
        self.key_ok = True
        self.groq_ids = ["openai/gpt-oss-120b", "openai/gpt-oss-20b", "whisper-large-v3"]
        self.dead = set()  # model ids that answer 404
        self.down = False

    def __call__(self, method, url, headers, body=None):
        self.calls.append((method, url, headers, body))
        if self.down:
            raise ai_models.Unreachable
        if not self.key_ok:
            return 401, json.dumps({"error": {"message": f"bad key {GROQ_KEY}"}}).encode()
        if url.endswith("/openai/v1/models"):
            return 200, json.dumps({"data": [{"id": i} for i in self.groq_ids]}).encode()
        if "/openai/v1/chat/completions" in url:
            if body["model"] in self.dead:
                return 404, error_body(f"The model `{body['model']}` does not exist").encode()
            return 200, b"{}"
        if "/v1beta/models?" in url:
            if "pageToken=p2" in url:
                page = {"models": [listed("gemini-3.8-flash")]}
            else:
                page = {
                    "models": [
                        listed("gemini-2.5-pro"),
                        listed("text-embedding-9", ["embedContent"]),
                        listed("gemini-3.8-flash-image"),
                    ],
                    "nextPageToken": "p2",
                }
            return 200, json.dumps(page).encode()
        if ":generateContent" in url:
            model = url.split("/models/")[1].split(":")[0]
            if model in self.dead:
                return 404, error_body("no longer available to new users").encode()
            return 200, b"{}"
        raise AssertionError(url)


@pytest.fixture
def world(monkeypatch, tmp_path):
    fake = Provider()
    monkeypatch.setattr(ai_models, "_http", fake)
    monkeypatch.setattr(settings, "groq_api_key", GROQ_KEY)
    monkeypatch.setattr(settings, "gemini_api_key", GEMINI_KEY)
    monkeypatch.setattr(settings, "groq_model", "openai/gpt-oss-120b")
    monkeypatch.setattr(settings, "groq_backup_model", "llama-3.3-70b-versatile")
    monkeypatch.setattr(settings, "gemini_model", "gemini-3.8-flash")
    monkeypatch.setattr(settings, "gemini_backup_model", "gemini-2.5-flash")
    monkeypatch.setattr(settings_api, "ENV_FILE", tmp_path / ".env")
    monkeypatch.setattr(settings_api, "reload_settings", lambda: None)
    return fake


def test_the_check_tells_which_models_work(world):
    world.dead = {"llama-3.3-70b-versatile"}
    result = ai_models.check("groq")
    assert result["key_ok"] is True and result["problem"] == ""
    main, backup = result["models"]
    assert (main["model"], main["role"], main["listed"], main["works"]) == (
        "openai/gpt-oss-120b",
        "main",
        True,
        True,
    )
    assert (backup["listed"], backup["works"]) == (False, False)
    assert "does not exist" in backup["detail"]
    assert result["available"] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]  # no whisper
    before = len(world.calls)
    no_probe = ai_models.check("groq", probe=False)
    assert all(m["works"] is None for m in no_probe["models"])
    assert not any("chat/completions" in c[1] for c in world.calls[before:])


def test_gemini_check_follows_pages_and_filters(world):
    result = ai_models.check("gemini")
    assert result["available"] == ["gemini-2.5-pro", "gemini-3.8-flash"]  # no embedding, no image
    assert [m["works"] for m in result["models"]] == [True, True]
    assert result["models"][0]["listed"] is True and result["models"][1]["listed"] is False
    assert all(GEMINI_KEY not in c[1] for c in world.calls)  # never in an address
    assert any(c[2].get("x-goog-api-key") == GEMINI_KEY for c in world.calls)


def test_the_check_explains_problems_in_plain_words(world, monkeypatch):
    world.key_ok = False
    bad = ai_models.check("groq")
    assert bad["key_ok"] is False and "didn't accept" in bad["problem"] and bad["models"] == []
    assert GROQ_KEY not in json.dumps(bad)
    world.key_ok, world.down = True, True
    assert "Can't reach" in ai_models.check("groq")["problem"]
    monkeypatch.setattr(settings, "groq_api_key", "")
    nokey = ai_models.check("groq")
    assert nokey["key_set"] is False and "No key" in nokey["problem"]


def test_a_backup_equal_or_empty_is_not_tested_twice(world, monkeypatch):
    monkeypatch.setattr(settings, "groq_backup_model", "openai/gpt-oss-120b")
    assert len(ai_models.check("groq")["models"]) == 1
    monkeypatch.setattr(settings, "groq_backup_model", "")
    assert len(ai_models.check("groq")["models"]) == 1


def test_the_settings_api(world, tmp_path):
    http = TestClient(app)
    got = http.get("/api/settings/ai-models").json()
    assert (
        got["groq"]["model"] == "openai/gpt-oss-120b"
        and got["gemini"]["model"] == "gemini-3.8-flash"
    )
    gem = {"model": "gemini-3.8-flash", "backup": ""}
    for bad in (" has space", "semi;colon", "x" * 101, ""):
        body = {"groq": {"model": bad, "backup": ""}, "gemini": gem}
        res = http.put("/api/settings/ai-models", json=body)
        assert res.status_code in (400, 422)
    ok = http.put("/api/settings/ai-models", json={
        "groq": {"model": "openai/gpt-oss-120b", "backup": ""},
        "gemini": {"model": "gemini-3.8-flash", "backup": "gemini-2.5-flash"}})  # fmt: skip
    assert ok.status_code == 200
    text = (tmp_path / ".env").read_text()
    assert "STUDIO_GROQ_MODEL=openai/gpt-oss-120b" in text and "STUDIO_GROQ_BACKUP_MODEL=" in text
    assert GROQ_KEY not in text
    tested = http.post("/api/settings/ai-models/test", json={"provider": "groq"})
    assert tested.status_code == 200 and tested.json()["key_ok"] is True
    assert GROQ_KEY not in tested.text and GEMINI_KEY not in tested.text
    assert http.post("/api/settings/ai-models/test", json={"provider": "other"}).status_code == 422


def test_only_this_computer_may_use_it(world):
    remote = TestClient(app, client=("203.0.113.9", 5000))
    assert remote.get("/api/settings/ai-models").status_code == 403
    assert remote.post("/api/settings/ai-models/test", json={"provider": "groq"}).status_code == 403
    assert remote.put("/api/settings/ai-models", json={}).status_code in (403, 422)
