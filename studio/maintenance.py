"""Storage: where the disk space goes, and safe clean-ups.

Safe means: only things the app can make again (previews, voice samples) or never used
(AI picture candidates no scene points at) are removed. Final videos, your pictures, voiceovers
and project data are never touched.
"""

import shutil
from pathlib import Path

from pydantic import BaseModel

from studio.projects import ProjectStore
from studio.storage import free_space

LOW_DISK = 3 * 1024**3  # warn below 3 GB free


class Usage(BaseModel):
    projects: int = 0  # everything in the projects folder
    previews: int = 0  # quick preview renders (made again whenever you preview)
    videos: int = 0  # finished videos inside the projects
    candidates: int = 0  # AI pictures that no scene uses
    cache: int = 0  # voice samples and other re-creatable files
    versions: int = 0  # saved project versions
    free: int = 0  # free space on the drive
    low: bool = False


class Cleanup(BaseModel):
    previews: bool = False
    candidates: bool = False
    cache: bool = False


class Freed(BaseModel):
    bytes: int
    files: int


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) if path.is_dir() else 0


def _previews(folder: Path) -> list[Path]:
    renders = folder / "renders"
    return sorted(renders.glob("preview*")) if renders.is_dir() else []


def _videos(folder: Path) -> list[Path]:
    renders = folder / "renders"
    if not renders.is_dir():
        return []
    return [p for p in renders.iterdir() if p.is_file() and not p.name.startswith("preview")]


def unused_candidates(store: ProjectStore, folder: Path) -> list[Path]:
    """AI pictures (images/ai) that no scene, overlay or other part of the project mentions."""
    ai = folder / "images" / "ai"
    if not ai.is_dir():
        return []
    try:
        used = (folder / "project.json").read_text(encoding="utf-8")
    except OSError:
        return []  # no project data to compare with: keep everything
    return [p for p in sorted(ai.iterdir()) if p.is_file() and p.name not in used]


def report(store: ProjectStore, cache_dir: Path) -> Usage:
    usage = Usage()
    root = store.root
    usage.projects = _size(root)
    for slug_dir in (p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []:
        usage.previews += sum(_size(p) for p in _previews(slug_dir))
        usage.videos += sum(_size(p) for p in _videos(slug_dir))
        usage.candidates += sum(_size(p) for p in unused_candidates(store, slug_dir))
        usage.versions += _size(slug_dir / ".backups")
    usage.cache = _size(cache_dir)
    usage.free = free_space(root if root.exists() else root.parent)
    usage.low = usage.free < LOW_DISK
    return usage


def clean(store: ProjectStore, cache_dir: Path, what: Cleanup) -> Freed:
    freed = files = 0

    def remove(path: Path) -> None:
        nonlocal freed, files
        size = _size(path)
        count = 1 if path.is_file() else sum(1 for p in path.rglob("*") if p.is_file())
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)
        freed, files = freed + size, files + count

    root = store.root
    for slug_dir in (p for p in root.iterdir() if p.is_dir()) if root.is_dir() else []:
        if what.previews:
            for p in _previews(slug_dir):
                remove(p)
        if what.candidates:
            for p in unused_candidates(store, slug_dir):
                remove(p)
    if what.cache and cache_dir.is_dir():
        for p in list(cache_dir.iterdir()):
            remove(p)
    return Freed(bytes=freed, files=files)
