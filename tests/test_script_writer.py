"""Phase 11: the AI Script Writer (Claude first, Gemini as backup), with fake services."""

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from studio import script_writer
from studio.api.main import app
from studio.api.projects import get_store
from studio.config import settings
from studio.projects import ProjectStore
from studio.script_writer import (
    Claude,
    IdeaList,
    ScriptDraft,
    ScriptError,
    ScriptRequest,
    ViralScore,
    script_prompt,
    write_script,
)

RUBRIC = ["Hook", "Curiosity", "Pacing", "Clarity", "Emotion", "Payoff"]


def score(points=(8, 7, 9, 6, 7, 8)):
    return ViralScore(
        verdict="Strong hook.", improvements=["Shorter scene 2"],
        breakdown=[
            {"name": n, "score": p, "note": "ok"} for n, p in zip(RUBRIC, points, strict=True)
        ],
    )  # fmt: skip


def scene(narration, prompt, seconds):
    return {"narration": narration, "image_prompt": prompt, "seconds": seconds}


def draft():
    return ScriptDraft(
        title="The Snack Rome Loved", hook="Romans ate mice.",
        scenes=[
            scene("Romans ate mice. On purpose.", "Roman feast, dormice on silver plates", 1),
            scene("", "empty", 3),
            scene("They fattened them in clay jars.", "Clay jar in a dark Roman kitchen", 4),
        ],
        description="Why dormice were a delicacy.", tags=["#history", "rome", " "],
        thumbnail_text="Mice for dinner?", score=score(),
    )  # fmt: skip


class Fake:
    def __init__(self, name, answer=None, error=None):
        self.name, self.answer, self.error, self.calls = name, answer, error, []

    def ask(self, system, prompt, schema):
        self.calls.append((system, prompt, schema))
        if self.error:
            raise ScriptError(self.error)
        return self.answer(schema) if callable(self.answer) else self.answer


@pytest.fixture
def client(tmp_path):
    store = ProjectStore(tmp_path / "projects")
    app.dependency_overrides[get_store] = lambda: store
    yield TestClient(app), store
    app.dependency_overrides.clear()


def test_prompt_and_clean_up(monkeypatch):
    request = ScriptRequest(
        topic="Roman snacks", seconds=60, language="Urdu", reference="Old script"
    )
    prompt = script_prompt(request)
    assert "about 150 words" in prompt and "Urdu" in prompt and "<reference>" in prompt
    claude = Fake("Claude", draft())
    monkeypatch.setattr(script_writer, "providers", lambda: [claude])
    result, used = write_script(request)
    assert used == "Claude" and claude.calls[0][2] is ScriptDraft
    assert len(result.scenes) == 2  # the empty scene is dropped
    assert result.scenes[0].seconds >= 5 / 2.5  # never shorter than its words need
    assert result.tags == ["history", "rome"]
    assert result.score.total == round(45 / 60 * 100)  # worked out here, not trusted


def test_gemini_is_the_backup(monkeypatch):
    gemini = Fake("Gemini", draft())
    monkeypatch.setattr(script_writer, "providers", lambda: [Fake("Claude", error="busy"), gemini])
    assert write_script(ScriptRequest(topic="Roman snacks"))[1] == "Gemini"
    monkeypatch.setattr(script_writer, "providers", lambda: [Fake("Claude", error="busy")])
    with pytest.raises(ScriptError, match="Claude: busy"):
        write_script(ScriptRequest(topic="Roman snacks"))
    monkeypatch.setattr(script_writer, "providers", lambda: [])
    with pytest.raises(ScriptError, match="API key"):
        write_script(ScriptRequest(topic="Roman snacks"))


def test_which_services_are_set_up(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-test")
    monkeypatch.setattr(settings, "gemini_api_key", "g-test")
    monkeypatch.setattr(settings, "groq_api_key", "gq-test")
    monkeypatch.setattr(settings, "free_only", False)
    assert [p.name for p in script_writer.providers()] == ["Claude", "Groq", "Gemini"]
    monkeypatch.setattr(settings, "free_only", True)  # free mode: never the paid Claude
    assert [p.name for p in script_writer.providers()] == ["Groq", "Gemini"]
    monkeypatch.setattr(settings, "groq_api_key", "")
    assert [p.name for p in script_writer.providers()] == ["Gemini"]


def test_groq_free_writer(monkeypatch):
    """Groq: exact JSON schema when the model can, plain JSON mode otherwise; on a used-up
    free limit (429) the backup model is tried."""
    import io
    import urllib.error

    from studio.script_writer import Groq

    calls = []

    def post(body):
        calls.append((body["model"], body["response_format"]["type"]))
        if body["model"] == "openai/gpt-oss-120b":
            raise urllib.error.HTTPError("u", 429, "limit", {}, io.BytesIO(b"rate limit"))
        if body["response_format"]["type"] == "json_schema":
            raise urllib.error.HTTPError(
                "u", 400, "bad", {}, io.BytesIO(b"json_schema unsupported")
            )
        return {"choices": [{"message": {"content": draft().model_dump_json()}}]}

    groq = Groq("gq-test", "openai/gpt-oss-120b")
    monkeypatch.setattr(groq, "_post", post)
    assert groq.ask("sys", "write", ScriptDraft).title == "The Snack Rome Loved"
    assert calls == [
        ("openai/gpt-oss-120b", "json_schema"),
        (settings.groq_backup_model, "json_schema"),
        (settings.groq_backup_model, "json_object"),
    ]

    def bad_key(body):
        raise urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(b"invalid api key"))

    monkeypatch.setattr(groq, "_post", bad_key)
    with pytest.raises(ScriptError, match="API key"):
        groq.ask("sys", "write", ScriptDraft)


def test_claude_request(monkeypatch):
    """What is sent to Claude: structured output, adaptive thinking, refusal fallback."""
    sent = {}

    def parse(**kwargs):
        sent.update(kwargs)
        return SimpleNamespace(stop_reason="end_turn", parsed_output=draft())

    claude = Claude("sk-test", "claude-opus-5-5")
    monkeypatch.setattr(claude.client.beta.messages, "parse", parse)
    assert claude.ask("sys", "write", ScriptDraft).title == "The Snack Rome Loved"
    assert sent["model"] == "claude-opus-5-5" and sent["output_format"] is ScriptDraft
    assert sent["thinking"] == {"type": "adaptive"} and sent["fallbacks"] == "default"
    assert sent["betas"] == ["server-side-fallback-2026-07-01"]

    monkeypatch.setattr(
        claude.client.beta.messages,
        "parse",
        lambda **k: SimpleNamespace(stop_reason="refusal", parsed_output=None),
    )
    with pytest.raises(ScriptError, match="declined"):
        claude.ask("sys", "write", ScriptDraft)


def test_api_write_ideas_score_and_project(client, monkeypatch):
    http, store = client

    def answer(schema):
        if schema is ScriptDraft:
            return draft()
        if schema is IdeaList:
            return IdeaList(ideas=[
                {"title": "A", "angle": "a", "hook": "h", "score": 40, "why": "w"},
                {"title": "B", "angle": "b", "hook": "h", "score": 140, "why": "w"},
            ])  # fmt: skip
        return score((10, 10, 10, 10, 10, 10))

    monkeypatch.setattr(script_writer, "providers", lambda: [Fake("Claude", answer)])
    assert http.get("/api/script/status").json() == {"providers": []}  # (no real keys in tests)

    written = http.post("/api/script/write", json={"topic": "Roman snacks", "seconds": 30})
    assert written.status_code == 200 and written.json()["provider"] == "Claude"
    ideas = http.post("/api/script/ideas", json={"niche": "ancient history"}).json()["ideas"][
        "ideas"
    ]
    assert [i["title"] for i in ideas] == ["B", "A"] and ideas[0]["score"] == 100
    scored = http.post(
        "/api/script/score",
        json={"title": "x", "scenes": [{"narration": "Hi", "image_prompt": "p", "seconds": 2}]},
    )
    assert scored.json()["score"]["total"] == 100
    assert http.post("/api/script/write", json={"topic": "x"}).status_code == 422  # too short

    made = http.post(
        "/api/script/to-project", json={"draft": written.json()["draft"], "formats": ["9:16"]}
    )
    assert made.status_code == 201, made.text
    project = made.json()
    assert project["title"] == "The Snack Rome Loved" and project["formats"] == ["9:16"]
    assert [s["text"] for s in project["scenes"]] == [
        "Romans ate mice. On purpose.",
        "They fattened them in clay jars.",
    ]
    assert project["scenes"][1]["image_prompt"].startswith("Clay jar")
    assert project["cover"]["text"] == "MICE FOR DINNER?"
    publish = json.loads((store.folder(project["slug"]) / "meta" / "publish.json").read_text())
    assert publish["tags"] == ["history", "rome"] and publish["viral_score"] == 75

    # into an existing project: its scenes are replaced
    again = http.post(
        "/api/script/to-project", json={"draft": written.json()["draft"], "slug": project["slug"]}
    )
    assert again.status_code == 201 and again.json()["slug"] == project["slug"]

    monkeypatch.setattr(script_writer, "providers", lambda: [])
    failed = http.post("/api/script/write", json={"topic": "Roman snacks"})
    assert failed.status_code == 400 and "API key" in failed.json()["detail"]


def test_requests_say_who_they_are_and_errors_explain(monkeypatch):
    """Cloudflare (in front of Groq, Pollinations...) answers 403 to Python's default
    "Python-urllib" signature: every request names the app, and errors show why."""
    import io
    import urllib.error
    import urllib.request

    from studio.net import error_detail
    from studio.script_writer import Groq

    seen = []

    def urlopen(request, timeout=None):
        seen.append(request)
        body = b'{"error": {"message": "Access denied. Please check your network settings."}}'
        raise urllib.error.HTTPError(request.full_url, 403, "Forbidden", {}, io.BytesIO(body))

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(ScriptError, match="403.*Access denied"):
        Groq("gq-test", "openai/gpt-oss-120b").ask("sys", "write", ScriptDraft)
    assert seen[0].get_header("User-agent").startswith("AutomationStudios/")
    assert error_detail(b"error code: 1010") == "error code: 1010"
    assert (
        error_detail('{"errors": [{"message": "Authentication error"}]}') == "Authentication error"
    )
