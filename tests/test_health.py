from fastapi.testclient import TestClient

from studio.api.main import app

client = TestClient(app)


def test_health_says_ok():
    response = client.get("/api/health")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert "ffmpeg" in data
    # Keys are reported only as present/missing, never the actual secret
    assert set(data["keys"]) == {"anthropic", "gemini", "groq", "youtube", "elevenlabs"}
    assert all(isinstance(v, bool) for v in data["keys"].values())


def test_health_warns_about_env_txt(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env.txt").write_text("GROQ_API_KEY=x")
    warnings = client.get("/api/health").json()["warnings"]
    assert any(".env.txt" in w for w in warnings)
    assert any("No API keys yet" in w for w in warnings)


def test_env_file_mistakes_are_explained(tmp_path):
    from studio.config import check_env_file

    env = tmp_path / ".env"
    env.write_text(
        "YOUTUBE_API_KEY=abc123GROQ_API_KEY=gsk_secret\n"
        "GROQ API KEY=gsk_secret2\n"
        "just some words\n"
        "# a comment is fine\n"
        "GEMINI_API_KEY=ok\n",
        encoding="utf-8",
    )
    problems = check_env_file(env)
    assert any("same line" in p and "GROQ_API_KEY" in p for p in problems)
    assert any("line 2" in p and "Did you mean GROQ_API_KEY" in p for p in problems)
    assert any("line 3" in p and "no '='" in p for p in problems)
    assert not any("line 5" in p for p in problems)
    assert not any("secret" in p for p in problems)  # never show the keys themselves


def test_keys_are_read_again_without_restart(tmp_path, monkeypatch):
    from studio.config import settings

    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    (tmp_path / ".env").write_text("GROQ_API_KEY=gsk_new\n", encoding="utf-8-sig")
    keys = client.get("/api/health").json()["keys"]
    assert keys["groq"] is True
    assert settings.groq_api_key == "gsk_new"
    (tmp_path / ".env").write_text("", encoding="utf-8")
    client.get("/api/health")  # leave the shared settings empty again for other tests
