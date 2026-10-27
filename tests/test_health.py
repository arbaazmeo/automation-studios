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
    assert set(data["keys"]) == {"anthropic", "gemini", "groq", "youtube"}
    assert all(isinstance(v, bool) for v in data["keys"].values())


def test_health_warns_about_env_txt(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env.txt").write_text("GROQ_API_KEY=x")
    warnings = client.get("/api/health").json()["warnings"]
    assert any(".env.txt" in w for w in warnings)
    assert any("No .env file" in w for w in warnings)
