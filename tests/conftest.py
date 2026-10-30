"""Shared test helpers."""

import subprocess
from pathlib import Path

import pytest

from studio.voice import Word

SECONDS_PER_WORD = 0.4


def make_silence(path: Path, seconds: float) -> None:
    """Create a silent MP3 of the given length with ffmpeg."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error", "-f", "lavfi",
            "-i", "anullsrc=r=24000:cl=mono", "-t", str(seconds),
            "-c:a", "libmp3lame", "-b:a", "48k", str(path),
        ],
        check=True,
    )  # fmt: skip


async def fake_synthesize(
    text: str, voice: str, out_path: Path, rate: str = "+0%", pitch: str = "+0Hz"
) -> list[Word]:
    """Stands in for the real voice service: 0.4 s of silence per word."""
    words = text.split()
    make_silence(out_path, SECONDS_PER_WORD * len(words))
    return [
        Word(text=w, start=round(i * SECONDS_PER_WORD, 3), end=round((i + 1) * SECONDS_PER_WORD, 3))
        for i, w in enumerate(words)
    ]


@pytest.fixture
def silence():
    return make_silence


@pytest.fixture(autouse=True)
def _offline_and_isolated(tmp_path, monkeypatch):
    """Tests never touch the real cache folder, voice service or ElevenLabs account."""
    from studio import voice_catalog
    from studio.config import settings

    async def no_network():
        raise ConnectionError("tests run offline")

    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    monkeypatch.setattr(settings, "elevenlabs_api_key", "")
    monkeypatch.setattr(voice_catalog.edge_tts, "list_voices", no_network)


@pytest.fixture
def media_project(tmp_path, silence):
    """A real project: a wide image, a tall image, a short video clip and 4 s of audio."""
    source = tmp_path / "source"
    source.mkdir()
    lavfi = [
        ("0-00.png", "testsrc2=s=640x360:d=1", ["-frames:v", "1"]),
        ("0-01.png", "color=c=orange:s=300x600", ["-frames:v", "1"]),
        ("0-02.5.mp4", "testsrc=s=320x180:d=0.8:r=10", []),
    ]
    for name, graph, extra in lavfi:
        cmd = [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            graph,
            *extra,
            str(source / name),
        ]
        subprocess.run(cmd, check=True)
    silence(tmp_path / "voice.mp3", 4)

    from studio.projects import ProjectStore
    from studio.voiceover import import_voiceover

    store = ProjectStore(tmp_path / "projects")
    store.create("Media")
    store.import_media("media", source)
    import_voiceover(store, "media", tmp_path / "voice.mp3")
    return store
