"""Small helpers around the ffmpeg / ffprobe programs."""

import functools
import os
import subprocess
import tempfile
from pathlib import Path


class MediaError(Exception):
    """ffmpeg or ffprobe failed."""


def _run(args: list[str]) -> str:
    try:
        result = subprocess.run(
            args, capture_output=True, text=True, encoding="utf-8", errors="replace", check=False
        )
    except FileNotFoundError:
        raise MediaError(f"{args[0]} is not installed or not on PATH") from None
    if result.returncode != 0:
        last_lines = "\n".join(result.stderr.strip().splitlines()[-5:])
        raise MediaError(f"{args[0]} failed:\n{last_lines}")
    return result.stdout


def probe_duration(path: str | Path) -> float:
    """Length of an audio or video file in seconds."""
    out = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration",
            "-of",
            "default=noprint_wrappers=1:nokey=1",
            str(path),
        ]
    )
    try:
        return float(out.strip())
    except ValueError:
        raise MediaError(f"Could not read the duration of {path}") from None


def to_wav(source: str | Path, output: Path, sample_rate: int = 44100) -> None:
    """Decode any audio file to uncompressed mono WAV.

    MP3 files hide a few milliseconds of padding, so their measured lengths don't
    add up exactly when joined. WAV lengths are exact to the sample, so we measure
    and join WAVs to keep long videos in sync.
    """
    output.parent.mkdir(parents=True, exist_ok=True)
    _run(
        [
            "ffmpeg", "-y", "-v", "error", "-i", str(source),
            "-ac", "1", "-ar", str(sample_rate), "-c:a", "pcm_s16le", str(output),
        ]
    )  # fmt: skip


def concat_audio(inputs: list[Path], output: Path) -> None:
    """Join audio files end to end into one MP3."""
    if not inputs:
        raise MediaError("Nothing to join")
    # ffmpeg's concat format: one "file '<path>'" line per input
    lines = []
    for path in inputs:
        safe = Path(path).resolve().as_posix().replace("'", r"'\''")
        lines.append(f"file '{safe}'")

    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("\n".join(lines))
        list_file = f.name
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        _run(
            [
                "ffmpeg",
                "-y",
                "-v",
                "error",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                list_file,
                "-c:a",
                "libmp3lame",
                "-b:a",
                "192k",
                str(output),
            ]
        )
    finally:
        Path(list_file).unlink(missing_ok=True)


def probe_size(path: str | Path) -> tuple[int, int]:
    """Width and height of an image or video."""
    out = _run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height", "-of", "csv=p=0:s=x", str(path),
        ]
    )  # fmt: skip
    try:
        width, height = out.strip().splitlines()[0].split("x")[:2]
        return int(width), int(height)
    except (ValueError, IndexError):
        raise MediaError(f"Could not read the size of {path}") from None


@functools.cache
def detect_encoder() -> str:
    """'qsv' if this computer's Intel graphics can encode H.264 (fast), else 'x264' (CPU).

    Set STUDIO_VIDEO_ENCODER=x264 or =qsv in .env to choose yourself.
    """
    choice = os.environ.get("STUDIO_VIDEO_ENCODER", "auto").lower()
    if choice in ("qsv", "x264"):
        return choice
    try:
        _run(
            [
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=s=256x256:d=0.2",
                "-c:v", "h264_qsv", "-f", "null", "-",
            ]
        )  # fmt: skip
        return "qsv"
    except MediaError:
        return "x264"
