"""Create, save, load and list projects on disk.

Each project is a folder:

    projects/<slug>/
        project.json   ← the Project data (source of truth)
        audio/  images/  captions/  renders/  meta/
"""

import os
import re
import shutil
from datetime import UTC, datetime
from pathlib import Path

from studio.models import AspectRatio, Project, Scene
from studio.timecode import format_timecode, timecode_from_filename

SUBFOLDERS = ("audio", "images", "captions", "renders", "meta")
MEDIA_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".mov", ".mkv", ".webm"}
_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


class ProjectNotFound(Exception):
    pass


def slugify(title: str) -> str:
    """'Why Ancient Humans Saw Colors!' → 'why-ancient-humans-saw-colors'."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return slug[:60].rstrip("-") or "project"


class ProjectStore:
    """All projects inside one root folder (normally ./projects)."""

    def __init__(self, root: str | Path):
        self.root = Path(root)

    def folder(self, slug: str) -> Path:
        # Only allow simple slugs, so a request can never reach outside the root folder
        if not _SLUG.match(slug):
            raise ProjectNotFound(slug)
        return self.root / slug

    def create(self, title: str, formats: list[AspectRatio] | None = None) -> Project:
        base = slugify(title)
        slug, n = base, 2
        while (self.root / slug).exists():
            slug, n = f"{base}-{n}", n + 1

        project = Project(slug=slug, title=title.strip(), formats=formats or ["16:9"])
        for sub in SUBFOLDERS:
            (self.root / slug / sub).mkdir(parents=True, exist_ok=True)
        self.save(project)
        return project

    def save(self, project: Project) -> None:
        project.updated_at = datetime.now(UTC)
        path = self.folder(project.slug) / "project.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        # Write to a temporary file first, then swap it in, so a crash mid-save
        # can never leave a half-written project.json behind
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(project.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, path)

    def load(self, slug: str) -> Project:
        path = self.folder(slug) / "project.json"
        if not path.is_file():
            raise ProjectNotFound(slug)
        return Project.model_validate_json(path.read_text(encoding="utf-8"))

    def list_all(self) -> list[Project]:
        if not self.root.is_dir():
            return []
        projects = [
            self.load(p.parent.name)
            for p in self.root.glob("*/project.json")
            if _SLUG.match(p.parent.name)
        ]
        return sorted(projects, key=lambda p: p.updated_at, reverse=True)

    def import_media(self, slug: str, source_folder: str | Path) -> tuple[Project, list[str]]:
        """Copy timecode-named images/clips (0-00.png, 0-06.png, ...) into the project.

        Each file becomes a scene starting at its timecode. Existing scenes at the same
        time get the new media; their text and prompts are kept. Returns the updated
        project and the names of files that were skipped.
        """
        source = Path(source_folder)
        if not source.is_dir():
            raise FileNotFoundError(f"Folder not found: {source}")

        project = self.load(slug)
        images_dir = self.folder(slug) / "images"
        images_dir.mkdir(exist_ok=True)
        scenes = {s.start: s for s in project.scenes}
        skipped: list[str] = []
        imported: set[float] = set()

        # Sort by lowercase name so the order is the same on Windows and Linux
        for file in sorted(source.iterdir(), key=lambda f: (f.name.lower(), f.name)):
            start = timecode_from_filename(file)
            is_media = file.is_file() and file.suffix.lower() in MEDIA_EXTENSIONS
            # Skip non-media files, names without a timecode, and a second file for the same time
            if not is_media or start is None or start in imported:
                skipped.append(file.name)
                continue
            imported.add(start)
            target = images_dir / f"{format_timecode(start)}{file.suffix.lower()}"
            shutil.copy2(file, target)
            media = target.relative_to(self.folder(slug)).as_posix()
            if start in scenes:
                scenes[start].media = media
            else:
                scenes[start] = Scene(start=start, media=media)

        project.scenes = list(scenes.values())
        project = Project.model_validate(project.model_dump())  # re-sort and re-check scenes
        self.save(project)
        return project, skipped
