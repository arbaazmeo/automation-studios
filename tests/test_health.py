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
