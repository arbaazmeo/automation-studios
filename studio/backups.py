"""Automatic project versions: go back when an edit goes wrong.

Every time a project is saved, a copy of the previous project.json is kept in the
project's `.backups` folder (at most one automatic copy every few minutes, newest 30 kept).
Only the project data is versioned (scenes, timing, captions, styles): pictures, audio and
videos are never touched, so restoring is instant and cheap.
"""

import json
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel

FOLDER = ".backups"
KEEP = 30  # versions kept per project (the oldest are removed)
MIN_GAP = 300  # seconds between two automatic versions
_NAME = re.compile(r"^project-(\d{8}-\d{6}-\d{6})-(auto|manual|before-restore)\.json$")


class BackupError(Exception):
    pass


class Version(BaseModel):
    id: str  # the file name
    created: str  # ISO time (UTC)
    reason: str  # auto | manual | before-restore
    scenes: int = 0
    overlays: int = 0
    texts: int = 0
    title: str = ""
    size: int = 0


def _dir(folder: Path) -> Path:
    return folder / FOLDER


def _files(folder: Path) -> list[Path]:
    path = _dir(folder)
    if not path.is_dir():
        return []
    return sorted((p for p in path.iterdir() if _NAME.match(p.name)), key=lambda p: p.name)


def _taken(path: Path) -> datetime:
    """When a version was kept (from its name: a copy's file time is the project's)."""
    return datetime.strptime(_NAME.match(path.name).group(1), "%Y%m%d-%H%M%S-%f").replace(
        tzinfo=UTC
    )


def snapshot(folder: Path, reason: str = "auto") -> Path | None:
    """Keep a copy of the project's current project.json. Automatic copies are rate-limited.
    Returns the copy (None when skipped or when there is nothing to copy)."""
    current = folder / "project.json"
    if not current.is_file():
        return None
    files = _files(folder)
    if (
        reason == "auto"
        and files
        and (datetime.now(UTC) - _taken(files[-1])).total_seconds() < MIN_GAP
    ):
        return None
    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S-%f")
    target = _dir(folder) / f"project-{stamp}-{reason}.json"
    target.parent.mkdir(exist_ok=True)
    shutil.copyfile(current, target)
    for old in _files(folder)[:-KEEP]:
        old.unlink(missing_ok=True)
    return target


def _describe(path: Path) -> Version:
    reason = _NAME.match(path.name).group(2)
    created = _taken(path).isoformat(timespec="seconds")
    info = Version(id=path.name, created=created, reason=reason, size=path.stat().st_size)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        info.scenes = len(data.get("scenes", []))
        info.overlays = len(data.get("overlays", []))
        info.texts = len(data.get("texts", []))
        info.title = str(data.get("title", ""))
    except (OSError, ValueError):
        pass
    return info


def versions(folder: Path) -> list[Version]:
    """Newest first."""
    return [_describe(p) for p in reversed(_files(folder))]


def restore(folder: Path, version_id: str) -> None:
    """Put an older version back (the current one is kept first, as "before-restore")."""
    if not _NAME.match(version_id):
        raise BackupError("That isn't a saved version")
    source = _dir(folder) / version_id
    if not source.is_file():
        raise BackupError("That version no longer exists")
    from studio.models import Project  # (checked before anything is replaced)

    try:
        Project.model_validate_json(source.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise BackupError(f"That version can't be read: {err}") from None
    snapshot(folder, "before-restore")
    tmp = folder / "project.json.tmp"
    shutil.copyfile(source, tmp)
    tmp.replace(folder / "project.json")
