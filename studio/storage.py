"""Disk space and the export folder: where a finished video is saved, and whether it fits.

A render needs room for the video twice for a moment (the pieces, then the joined
video), so before starting we compare a rough size estimate with the free space and
explain the problem in plain words instead of failing halfway with an FFmpeg error.
"""

import errno
import os
import re
import shutil
import string
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel

# Roughly how many bytes one second of video takes at 1920x1080 (the render uses
# crf 20 for final videos and crf 28 for previews; busy pictures need more)
BYTES_PER_SECOND = {"final": 1_500_000, "preview": 350_000}
SAFETY = 80_000_000  # audio, caption files and some room to breathe


class NotEnoughSpace(Exception):
    """The drive the video is written to is (or would become) full."""

    def __init__(self, folder: Path, free: int, needed: int | None = None):
        self.folder, self.free, self.needed = folder, free, needed
        need = f" This video needs about {nice_size(needed)}." if needed else ""
        super().__init__(
            f"Not enough free space on the drive of {folder}: {nice_size(free)} free.{need} "
            "Choose a folder on another drive, or free up space (delete old renders, "
            "empty the Recycle Bin) and try again."
        )


def nice_size(n: int | None) -> str:
    if n is None:
        return "?"
    for unit, size in (("GB", 1e9), ("MB", 1e6), ("KB", 1e3)):
        if n >= size:
            return f"{n / size:.1f} {unit}"
    return f"{n} bytes"


def free_space(path: Path) -> int:
    """Free bytes on the drive of `path` (which may not exist yet)."""
    path = Path(path)
    while not path.exists() and path.parent != path:
        path = path.parent
    return shutil.disk_usage(path).free


def estimate_bytes(seconds: float, quality: str, width: int, height: int) -> int:
    pixels = (width * height) / (1920 * 1080)
    per_second = BYTES_PER_SECOND.get(quality, BYTES_PER_SECOND["final"]) * max(0.15, pixels)
    return int(seconds * per_second * 2 + SAFETY)  # pieces + joined video


def check_space(folder: Path, needed: int) -> None:
    free = free_space(folder)
    if free < needed:
        raise NotEnoughSpace(folder, free, needed)


_FULL = re.compile(r"no space left on device|disk (is )?full|not enough space", re.IGNORECASE)


def is_disk_full(err: BaseException | str) -> bool:
    """True for "No space left on device" (Python's own errors or FFmpeg's messages)."""
    if isinstance(err, NotEnoughSpace):
        return True
    if isinstance(err, OSError) and err.errno in (errno.ENOSPC, getattr(errno, "EDQUOT", -1)):
        return True
    return bool(_FULL.search(str(err)))


# ---------------------------------------------------------------- choosing a folder

BAD_NAME = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def clean_file_name(name: str, fallback: str) -> str:
    """A safe .mp4 file name: no folders, no characters Windows refuses."""
    name = BAD_NAME.sub("", Path(name or "").name).strip(" .")
    if name.lower().endswith(".mp4"):
        name = name[:-4].rstrip(" .")
    return f"{(name or fallback)[:120]}.mp4"


class ExportFolderError(ValueError):
    """The chosen export folder can't be used."""


def check_folder(text: str) -> Path:
    """The export folder the user typed: absolute, created if needed, and writable."""
    text = (text or "").strip().strip('"')
    if not text:
        raise ExportFolderError("Choose a folder to save the video in.")
    folder = Path(os.path.expandvars(os.path.expanduser(text)))
    if not folder.is_absolute():
        raise ExportFolderError(
            f"Use a full folder address, like C:\\Users\\you\\Videos (not {text})."
        )
    if folder.exists() and not folder.is_dir():
        raise ExportFolderError(f"{folder} is a file, not a folder.")
    try:
        folder.mkdir(parents=True, exist_ok=True)
        probe = folder / ".automation-studios-write-test"
        probe.write_bytes(b"ok")
        probe.unlink()
    except OSError as err:
        if is_disk_full(err):
            raise NotEnoughSpace(folder, free_space(folder)) from None
        raise ExportFolderError(f"Can't save in {folder}: {err.strerror or err}.") from None
    return folder


class FolderEntry(BaseModel):
    name: str
    path: str


class FolderListing(BaseModel):
    path: str | None  # None = the list of drives / starting places
    parent: str | None
    folders: list[FolderEntry]
    free_bytes: int | None = None
    places: list[FolderEntry]  # quick links: Videos, Desktop, drives...


def places() -> list[FolderEntry]:
    home = Path.home()
    out = [FolderEntry(name="Home", path=str(home))]
    for name in ("Videos", "Movies", "Desktop", "Documents", "Downloads"):
        if (home / name).is_dir():
            out.append(FolderEntry(name=name, path=str(home / name)))
    if sys.platform == "win32":
        for letter in string.ascii_uppercase:
            drive = Path(f"{letter}:\\")
            if drive.exists():
                out.append(FolderEntry(name=f"{letter}: drive", path=str(drive)))
    else:
        out.append(FolderEntry(name="Computer (/)", path="/"))
        for mount in (Path("/media"), Path("/mnt"), Path("/Volumes")):
            if mount.is_dir():
                out.append(FolderEntry(name=str(mount), path=str(mount)))
    return out


def list_folders(path: str | None) -> FolderListing:
    """The folders inside `path` (never files), for the folder picker."""
    if not path:
        return FolderListing(path=None, parent=None, folders=[], places=places())
    folder = Path(path).expanduser()
    if not folder.is_dir():
        raise ExportFolderError(f"{folder} is not a folder.")
    try:
        children = sorted(
            (c for c in folder.iterdir() if c.is_dir() and not c.name.startswith((".", "$"))),
            key=lambda c: c.name.lower(),
        )
    except OSError as err:
        raise ExportFolderError(f"Can't open {folder}: {err.strerror or err}.") from None
    parent = folder.parent if folder.parent != folder else None
    return FolderListing(
        path=str(folder),
        parent=str(parent) if parent else None,
        folders=[FolderEntry(name=c.name, path=str(c)) for c in children[:500]],
        free_bytes=free_space(folder),
        places=places(),
    )


def reveal(path: Path) -> None:
    """Open the file's folder in Explorer / Finder, with the file selected where possible."""
    if sys.platform == "win32":
        subprocess.Popen(["explorer", "/select,", str(path)])  # noqa: S603, S607
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", str(path)])  # noqa: S603, S607
    else:
        subprocess.Popen(["xdg-open", str(path.parent)])  # noqa: S603, S607
