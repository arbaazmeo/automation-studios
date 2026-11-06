import pytest
from fastapi.testclient import TestClient

from studio.api.main import app
from studio.api.projects import get_store
from studio.models import Scene
from studio.projects import ProjectStore, natural_key


@pytest.fixture
def store(tmp_path):
    store = ProjectStore(tmp_path / "projects")
    store.create("Edit")
    return store


def make_folder(path, names):
    path.mkdir()
    for name in names:
        (path / name).write_bytes(b"fake")
    return path


def test_natural_sort():
    names = ["10.png", "2.png", "1.png", "Scene 3.JPG"]
    assert sorted(names, key=natural_key) == ["1.png", "2.png", "10.png", "Scene 3.JPG"]


def test_plain_names_are_spread_over_the_voiceover(store, tmp_path):
    project = store.load("edit")
    project.audio, project.audio_duration = "audio/v.mp3", 40.0
    store.save(project)

    folder = make_folder(tmp_path / "pics", ["10.png", "2.png", "1.png", "3.png"])
    project, skipped = store.import_media("edit", folder)

    assert [s.start for s in project.scenes] == [0, 10, 20, 30]
    assert [s.media for s in project.scenes] == [
        "images/001.png",  # 1.png
        "images/002.png",  # 2.png
        "images/003.png",  # 3.png
        "images/004.png",  # 10.png
    ]
    assert skipped == []


def test_plain_names_fill_existing_scenes_in_order(store, tmp_path):
    project = store.load("edit")
    project.scenes = [Scene(start=0, text="A"), Scene(start=4, text="B"), Scene(start=9, text="C")]
    store.save(project)

    folder = make_folder(tmp_path / "pics", ["b.jpg", "a.jpg"])
    project, _ = store.import_media("edit", folder)

    # starts and text are kept; images go to the first scenes in order
    assert [(s.start, s.text, s.media) for s in project.scenes] == [
        (0, "A", "images/001.jpg"),
        (4, "B", "images/002.jpg"),
        (9, "C", None),
    ]


def test_import_needs_media(store, tmp_path):
    folder = make_folder(tmp_path / "docs", ["notes.txt"])
    with pytest.raises(ValueError, match="No images"):
        store.import_media("edit", folder)


def test_set_timings(store, tmp_path):
    folder = make_folder(tmp_path / "pics", ["a.png", "b.png", "c.png"])
    store.import_media("edit", folder)

    project = store.set_timings("edit", ["0:00", "0:06.5", "1-13"])
    assert [s.start for s in project.scenes] == [0, 6.5, 73]
    assert [s.media for s in project.scenes] == [
        "images/001.png",
        "images/002.png",
        "images/003.png",
    ]

    with pytest.raises(ValueError, match="one per scene"):
        store.set_timings("edit", ["0:00"])
    with pytest.raises(ValueError, match="must start after"):
        store.set_timings("edit", ["0:00", "0:10", "0:05"])
    with pytest.raises(ValueError, match="Scene 2"):
        store.set_timings("edit", ["0:00", "soon", "0:20"])


def test_set_timings_must_fit_the_voiceover(store, tmp_path):
    store.import_media("edit", make_folder(tmp_path / "pics", ["a.png", "b.png"]))
    project = store.load("edit")
    project.audio, project.audio_duration = "audio/v.mp3", 30.0
    store.save(project)
    with pytest.raises(ValueError, match="only 30.0s long"):
        store.set_timings("edit", ["0:00", "0:45"])


def test_delete_scenes(store, tmp_path):
    store.import_media("edit", make_folder(tmp_path / "pics", ["a.png", "b.png", "c.png"]))
    project = store.delete_scenes("edit", 1)
    assert [s.media for s in project.scenes] == ["images/001.png", "images/003.png"]
    with pytest.raises(IndexError):
        store.delete_scenes("edit", 5)
    assert store.delete_scenes("edit").scenes == []


def test_upload_api(store, silence, tmp_path):
    app.dependency_overrides[get_store] = lambda: store
    client = TestClient(app)
    try:
        silence(tmp_path / "vo.mp3", 12)
        with open(tmp_path / "vo.mp3", "rb") as f:
            voiced = client.post(
                "/api/projects/edit/upload-voiceover",
                files={"file": ("my vo.mp3", f, "audio/mpeg")},
            )
        assert voiced.status_code == 200
        assert voiced.json()["audio"] == "audio/voiceover.mp3"
        # a second voiceover: a new file (the old one may still be open in the player),
        # and the old copy is removed
        silence(tmp_path / "vo2.wav", 14)
        with open(tmp_path / "vo2.wav", "rb") as f:
            again = client.post(
                "/api/projects/edit/upload-voiceover", files={"file": ("vo2.wav", f, "audio/wav")}
            ).json()
        assert again["audio"] == "audio/voiceover.wav" and again["audio_duration"] > 13
        assert sorted(p.name for p in (store.folder("edit") / "audio").iterdir()) == [
            "voiceover.wav"
        ]
        with open(tmp_path / "vo.mp3", "rb") as f:
            third = client.post(
                "/api/projects/edit/upload-voiceover", files={"file": ("x.mp3", f, "audio/mpeg")}
            ).json()
        assert third["audio"] == "audio/voiceover.mp3"
        with open(tmp_path / "vo.mp3", "rb") as f:
            fourth = client.post(
                "/api/projects/edit/upload-voiceover", files={"file": ("x.mp3", f, "audio/mpeg")}
            ).json()
        assert fourth["audio"].startswith("audio/voiceover-")
        assert [p.name for p in (store.folder("edit") / "audio").iterdir()] == [
            fourth["audio"].split("/")[1]
        ]

        files = [
            ("files", ("Batch 7/2.png", b"fake", "image/png")),  # folder uploads include the folder
            ("files", ("1.png", b"fake", "image/png")),
            ("files", ("3.png", b"fake", "image/png")),
            ("files", ("readme.txt", b"hi", "text/plain")),
        ]
        uploaded = client.post(
            "/api/projects/edit/upload-media", files=files, data={"timing": "order"}
        )
        assert uploaded.status_code == 200
        result = uploaded.json()
        assert [s["start"] for s in result["project"]["scenes"]] == pytest.approx(
            [0, 4, 8], abs=0.1
        )
        assert result["skipped"] == ["readme.txt"]
        assert not (store.folder("edit") / ".uploads").exists() or not any(
            (store.folder("edit") / ".uploads").iterdir()
        )

        timed = client.put("/api/projects/edit/timings", json={"times": ["0:00", "0:03", "0:09"]})
        assert [s["start"] for s in timed.json()["scenes"]] == [0, 3, 9]
        bad = client.put("/api/projects/edit/timings", json={"times": ["0:00", "0:03"]})
        assert bad.status_code == 400

        assert len(client.delete("/api/projects/edit/scenes/0").json()["scenes"]) == 2
        assert client.delete("/api/projects/edit/scenes/9").status_code == 404
        assert client.delete("/api/projects/edit/scenes").json()["scenes"] == []
    finally:
        app.dependency_overrides.clear()


def test_unexpected_errors_explain_themselves(store, monkeypatch):
    """A crash says what went wrong (not a bare "500"); a full drive says so (507)."""
    import errno

    from studio.api import projects as projects_api

    app.dependency_overrides[get_store] = lambda: store
    client = TestClient(app, raise_server_exceptions=False)
    try:

        def broken(*args):
            raise RuntimeError("ffprobe crashed")

        monkeypatch.setattr(projects_api, "import_voiceover", broken)
        files = {"file": ("vo.mp3", b"x", "audio/mpeg")}
        res = client.post("/api/projects/edit/upload-voiceover", files=files)
        assert res.status_code == 500 and "ffprobe crashed" in res.json()["detail"]

        def full(*args):
            raise OSError(errno.ENOSPC, "No space left on device")

        monkeypatch.setattr(projects_api, "import_voiceover", full)
        res = client.post("/api/projects/edit/upload-voiceover", files=files)
        assert res.status_code == 507 and "drive is full" in res.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_transition_and_motion_on_all_or_some_scenes(store):
    project = store.load("edit")
    project.scenes = [Scene(start=i * 3) for i in range(5)]
    store.save(project)
    assert {(s.transition, s.motion) for s in project.scenes} == {("cut", "none")}  # nothing added
    app.dependency_overrides[get_store] = lambda: store
    client = TestClient(app)
    try:
        url = "/api/projects/edit/scenes"
        every = client.patch(url, json={"transition": "fade"}).json()
        assert [s["transition"] for s in every["scenes"]] == ["fade"] * 5
        some = client.patch(url, json={"motion": "zoom-in", "scenes": [1, 3]}).json()
        motions = [s["motion"] for s in some["scenes"]]
        assert motions == ["none", "zoom-in", "none", "zoom-in", "none"]
        assert [s["transition"] for s in some["scenes"]] == ["fade"] * 5  # left as it was
        assert client.patch(url, json={"motion": "nope"}).status_code == 400
        assert client.patch(url, json={"motion": "pulse", "scenes": [9]}).status_code == 400
    finally:
        app.dependency_overrides.clear()
