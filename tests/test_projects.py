import pytest

from studio.models import Project, Scene
from studio.projects import SUBFOLDERS, ProjectNotFound, ProjectStore, slugify


@pytest.fixture
def store(tmp_path):
    return ProjectStore(tmp_path / "projects")


def test_slugify():
    assert slugify("Why Ancient Humans Saw Colors!") == "why-ancient-humans-saw-colors"
    assert slugify("  ???  ") == "project"


def test_create_makes_folders_and_unique_slugs(store):
    first = store.create("My Video", ["16:9", "9:16"])
    second = store.create("My Video")

    assert first.slug == "my-video"
    assert second.slug == "my-video-2"
    for sub in SUBFOLDERS:
        assert (store.root / "my-video" / sub).is_dir()


def test_project_survives_save_and_load(store):
    project = store.create("Round Trip")
    project.voice = "ur-PK-AsadNeural"
    project.scenes = [Scene(start=6, text="Second"), Scene(start=0, text="First")]
    store.save(project)

    loaded = store.load("round-trip")
    assert loaded.voice == "ur-PK-AsadNeural"
    assert [s.text for s in loaded.scenes] == ["First", "Second"]  # sorted by time


def test_list_all_and_missing(store):
    assert store.list_all() == []
    store.create("One")
    store.create("Two")
    assert {p.slug for p in store.list_all()} == {"one", "two"}
    with pytest.raises(ProjectNotFound):
        store.load("nope")
    with pytest.raises(ProjectNotFound):
        store.load("../secrets")  # can't escape the projects folder


def test_scene_durations():
    project = Project(slug="x", title="x", scenes=[Scene(start=0), Scene(start=6), Scene(start=13)])
    assert project.scene_durations(20) == [6, 7, 7]
    with pytest.raises(ValueError):
        project.scene_durations(10)


def test_scenes_cannot_share_a_start_time():
    with pytest.raises(ValueError):
        Project(slug="x", title="x", scenes=[Scene(start=3), Scene(start=3)])


def test_import_media(store, tmp_path):
    source = tmp_path / "Batch 7"
    source.mkdir()
    for name in ["0-00.png", "0-06.PNG", "1-13.jpg", "0-06.jpg", "notes.txt", "cover.png"]:
        (source / name).write_bytes(b"fake")

    store.create("Imported")
    project, skipped = store.import_media("imported", source)

    assert [s.start for s in project.scenes] == [0, 6, 73]
    # "0-06.jpg" comes before "0-06.PNG" alphabetically (ignoring case), so it wins
    assert [s.media for s in project.scenes] == [
        "images/0-00.png",
        "images/0-06.jpg",
        "images/1-13.jpg",
    ]
    assert sorted(skipped) == ["0-06.PNG", "cover.png", "notes.txt"]
    assert (store.root / "imported" / "images" / "1-13.jpg").is_file()
    assert store.load("imported").scenes == project.scenes  # saved to disk
