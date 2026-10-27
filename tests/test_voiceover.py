import asyncio
import json

import pytest

from studio.media import MediaError, probe_duration
from studio.models import Scene
from studio.projects import ProjectStore
from studio.voiceover import generate_voiceover, import_voiceover, set_script, split_script
from tests.conftest import SECONDS_PER_WORD, fake_synthesize

SCRIPT = """Long ago people lived in caves.

They told stories by the fire.

Those stories became our history."""


@pytest.fixture
def store(tmp_path):
    store = ProjectStore(tmp_path / "projects")
    store.create("Voice Test")
    return store


def test_split_script():
    assert split_script(SCRIPT) == [
        "Long ago people lived in caves.",
        "They told stories by the fire.",
        "Those stories became our history.",
    ]
    assert split_script("  \n\n  ") == []


def test_split_script_one_line_per_scene():
    assert split_script("First line.\nSecond line.\n\n") == ["First line.", "Second line."]
    # with blank lines, a paragraph may span several lines
    assert split_script("A\nB\n\nC") == ["A\nB", "C"]


def test_set_script_keeps_images_and_adds_scenes(store):
    project = store.load("voice-test")
    project.scenes = [
        Scene(start=0, media="images/0-00.png"),
        Scene(start=5, media="images/0-05.png"),
    ]
    store.save(project)

    project = set_script(store, "voice-test", SCRIPT)

    assert [s.text for s in project.scenes] == split_script(SCRIPT)
    assert [s.media for s in project.scenes] == ["images/0-00.png", "images/0-05.png", None]
    assert [s.start for s in project.scenes] == [0, 5, 6]


def test_set_script_removes_extra_scenes_without_images(store):
    set_script(store, "voice-test", SCRIPT)
    project = set_script(store, "voice-test", "Just one scene now.")
    assert len(project.scenes) == 1


def test_set_script_never_drops_images(store):
    project = store.load("voice-test")
    project.scenes = [Scene(start=t, media=f"images/{t}.png") for t in range(11)]
    store.save(project)

    with pytest.raises(ValueError, match="1 scenes but the project has 11"):
        set_script(store, "voice-test", "Everything in one paragraph.")
    assert len(store.load("voice-test").scenes) == 11  # nothing was lost


def test_set_script_rejects_empty(store):
    with pytest.raises(ValueError):
        set_script(store, "voice-test", "   ")


def test_generate_voiceover_times_every_scene(store):
    set_script(store, "voice-test", SCRIPT)

    project = asyncio.run(
        generate_voiceover(
            store, "voice-test", voice="ur-PK-AsadNeural", rate="+10%", synth=fake_synthesize
        )
    )

    # Each scene has 6, 6 and 5 words → 2.4 s, 2.4 s, 2.0 s of audio
    starts = [s.start for s in project.scenes]
    assert starts[0] == 0
    assert starts[1] == pytest.approx(2.4, abs=0.08)
    assert starts[2] == pytest.approx(4.8, abs=0.15)
    assert project.audio == "audio/voice.mp3"
    assert project.audio_duration == pytest.approx(6.8, abs=0.2)
    assert project.voice == "ur-PK-AsadNeural"
    assert project.voice_rate == "+10%"

    folder = store.folder("voice-test")
    assert probe_duration(folder / "audio" / "voice.mp3") == pytest.approx(6.8, abs=0.2)
    words = json.loads((folder / "audio" / "words.json").read_text(encoding="utf-8"))
    assert len(words) == 17
    first_of_scene_2 = next(w for w in words if w["scene"] == 2)
    assert first_of_scene_2["text"] == "They"
    assert first_of_scene_2["start"] == pytest.approx(starts[1])
    assert words[-1]["end"] == pytest.approx(starts[2] + 5 * SECONDS_PER_WORD)

    assert store.load("voice-test").scenes == project.scenes  # saved


def test_long_voiceover_does_not_drift(store):
    """60 scenes: the joined file must end where the last scene's audio ends."""
    script = "\n\n".join(f"Scene number {i} is here." for i in range(60))
    set_script(store, "voice-test", script)

    project = asyncio.run(generate_voiceover(store, "voice-test", synth=fake_synthesize))

    scene_dir = store.folder("voice-test") / "audio" / "scenes"
    last_clip = probe_duration(scene_dir / "scene_060.wav")
    expected_end = project.scenes[-1].start + last_clip
    assert project.audio_duration == pytest.approx(expected_end, abs=0.06)


def test_generate_voiceover_needs_narration(store):
    with pytest.raises(ValueError, match="no scenes"):
        asyncio.run(generate_voiceover(store, "voice-test", synth=fake_synthesize))

    project = store.load("voice-test")
    project.scenes = [Scene(start=0, text="Hi"), Scene(start=3, text="")]
    store.save(project)
    with pytest.raises(ValueError, match="Scene 2"):
        asyncio.run(generate_voiceover(store, "voice-test", synth=fake_synthesize))


def test_generate_voiceover_rejects_bad_rate(store):
    set_script(store, "voice-test", SCRIPT)
    with pytest.raises(ValueError):
        asyncio.run(generate_voiceover(store, "voice-test", rate="fast", synth=fake_synthesize))


def test_import_voiceover(store, tmp_path, silence):
    mp3 = tmp_path / "my voice.mp3"
    silence(mp3, 3)

    project = import_voiceover(store, "voice-test", mp3)

    assert project.audio == "audio/voiceover.mp3"
    assert project.audio_duration == pytest.approx(3, abs=0.1)
    assert (store.folder("voice-test") / "audio" / "voiceover.mp3").is_file()


def test_import_voiceover_errors(store, tmp_path, silence):
    with pytest.raises(FileNotFoundError):
        import_voiceover(store, "voice-test", tmp_path / "missing.mp3")

    notes = tmp_path / "notes.txt"
    notes.write_text("hi")
    with pytest.raises(ValueError, match="Not an audio file"):
        import_voiceover(store, "voice-test", notes)

    broken = tmp_path / "broken.mp3"
    broken.write_bytes(b"not really audio")
    with pytest.raises(MediaError):
        import_voiceover(store, "voice-test", broken)

    project = store.load("voice-test")
    project.scenes = [Scene(start=0), Scene(start=10)]
    store.save(project)
    short = tmp_path / "short.mp3"
    silence(short, 3)
    with pytest.raises(ValueError, match="last scene starts"):
        import_voiceover(store, "voice-test", short)
