import pytest
from fastapi.testclient import TestClient

from studio.api.main import app
from studio.api.projects import get_store
from studio.projects import ProjectStore


@pytest.fixture
def client(tmp_path):
    app.dependency_overrides[get_store] = lambda: ProjectStore(tmp_path / "projects")
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_create_list_and_get(client):
    created = client.post("/api/projects", json={"title": "First Video", "formats": ["9:16"]})
    assert created.status_code == 201
    assert created.json()["slug"] == "first-video"

    listed = client.get("/api/projects").json()
    assert [p["slug"] for p in listed] == ["first-video"]

    got = client.get("/api/projects/first-video").json()
    assert got["formats"] == ["9:16"]


def test_bad_requests(client):
    assert client.get("/api/projects/missing").status_code == 404
    assert client.post("/api/projects", json={"title": ""}).status_code == 422
    assert client.post("/api/projects", json={"title": "x", "formats": ["4:3"]}).status_code == 422


def test_import_media(client, tmp_path):
    folder = tmp_path / "images"
    folder.mkdir()
    (folder / "0-00.png").write_bytes(b"fake")
    (folder / "0-04.png").write_bytes(b"fake")
    client.post("/api/projects", json={"title": "Imp"})

    result = client.post("/api/projects/imp/import-media", json={"folder": str(folder)}).json()
    assert len(result["project"]["scenes"]) == 2
    assert result["skipped"] == []

    missing = client.post("/api/projects/imp/import-media", json={"folder": str(tmp_path / "nope")})
    assert missing.status_code == 400
