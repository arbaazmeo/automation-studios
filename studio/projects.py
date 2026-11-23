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

from studio import backups
from studio.models import AspectRatio, Project, Scene
from studio.rules import house_rules
from studio.timecode import format_timecode, parse_timecode, timecode_from_filename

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
        # Always a full path (like C:/Users/...), so paths inside a project compare correctly
        self.root = Path(root).resolve()

    def folder(self, slug: str) -> Path:
        # Only allow simple slugs, so a request can never reach outside the root folder
        if not _SLUG.match(slug):
            raise ProjectNotFound(slug)
        return self.root / slug

    def create(
        self, title: str, formats: list[AspectRatio] | None = None, instructions: str | None = None
    ) -> Project:
        """A new project; its instructions start as a copy of the house rules."""
        base = slugify(title)
        slug, n = base, 2
        while (self.root / slug).exists():
            slug, n = f"{base}-{n}", n + 1

        if instructions is None:
            instructions = house_rules().instructions
        project = Project(
            slug=slug, title=title.strip(), formats=formats or ["16:9"], instructions=instructions
        )
        for sub in SUBFOLDERS:
            (self.root / slug / sub).mkdir(parents=True, exist_ok=True)
        self.save(project)
        return project

    def save(self, project: Project) -> None:
        project.updated_at = datetime.now(UTC)
        path = self.folder(project.slug) / "project.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.is_file():
            try:  # keep the previous version (rate-limited): a failed backup never blocks a save
                backups.snapshot(path.parent, "auto")
            except OSError:
                pass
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

    def import_media(
        self, slug: str, source_folder: str | Path, timing: str = "auto"
    ) -> tuple[Project, list[str]]:
        """Copy images/clips from a folder into the project as scenes.

        timing="filename": each file's name is its start time (0-00.png, 0-06.png, ...).
        timing="order": files are used in name order (1.png, 2.png, ...). Scene 1 gets
            the first file, scene 2 the second, and so on. If there are more files than
            scenes, all scenes are spread evenly over the voiceover; adjust them later.
        timing="auto": "filename" if any file has a time in its name, else "order".

        Returns the updated project and the names of files that were skipped.
        """
        source = Path(source_folder)
        if not source.is_dir():
            raise FileNotFoundError(f"Folder not found: {source}")
        if timing not in ("auto", "filename", "order"):
            raise ValueError(f"Unknown timing {timing!r}")

        files = sorted(
            (f for f in source.iterdir() if f.is_file()), key=lambda f: natural_key(f.name)
        )
        media = [f for f in files if f.suffix.lower() in MEDIA_EXTENSIONS]
        skipped = [f.name for f in files if f not in media]
        if not media:
            raise ValueError("No images or video clips found (png, jpg, webp, mp4, mov...)")

        if timing == "auto":
            any_named = any(timecode_from_filename(f) is not None for f in media)
            timing = "filename" if any_named else "order"

        if timing == "filename":
            project, more_skipped = self._import_by_filename(slug, media)
        else:
            project, more_skipped = self._import_in_order(slug, media)
        project = Project.model_validate(project.model_dump())  # re-sort and re-check scenes
        self.save(project)
        return project, skipped + more_skipped

    def _copy_in(self, slug: str, file: Path, name: str) -> str:
        images_dir = self.folder(slug) / "images"
        images_dir.mkdir(exist_ok=True)
        target = images_dir / name
        shutil.copy2(file, target)
        return target.relative_to(self.folder(slug)).as_posix()

    def _import_by_filename(self, slug: str, files: list[Path]) -> tuple[Project, list[str]]:
        project = self.load(slug)
        scenes = {s.start: s for s in project.scenes}
        skipped: list[str] = []
        imported: set[float] = set()
        for file in files:
            start = timecode_from_filename(file)
            # Skip names without a time, and a second file for the same time
            if start is None or start in imported:
                skipped.append(file.name)
                continue
            imported.add(start)
            media = self._copy_in(slug, file, f"{format_timecode(start)}{file.suffix.lower()}")
            if start in scenes:
                scenes[start].media = media
            else:
                scenes[start] = Scene(start=start, media=media)
        project.scenes = list(scenes.values())
        return project, skipped

    def _import_in_order(self, slug: str, files: list[Path]) -> tuple[Project, list[str]]:
        project = self.load(slug)
        old = project.scenes
        if len(files) > len(old):
            # Spread every scene evenly: over the voiceover if there is one, else 5 s each
            length = project.audio_duration or 5.0 * len(files)
            step = length / len(files)
            starts = [round(i * step, 3) for i in range(len(files))]
        else:
            starts = [s.start for s in old[: len(files)]]

        scenes = []
        for i, file in enumerate(files):
            base = old[i] if i < len(old) else Scene(start=starts[i])
            media = self._copy_in(slug, file, f"{i + 1:03d}{file.suffix.lower()}")
            scenes.append(base.model_copy(update={"start": starts[i], "media": media}))
        project.scenes = scenes + old[len(files) :]
        return project, []

    def set_timings(self, slug: str, times: list[str | float]) -> Project:
        """Set every scene's start time, in order. Times can be 6, "0:06" or "1-13"."""
        project = self.load(slug)
        if len(times) != len(project.scenes):
            raise ValueError(
                f"Got {len(times)} times for {len(project.scenes)} scenes; give one per scene"
            )
        starts = []
        for n, value in enumerate(times, start=1):
            try:
                starts.append(
                    float(value) if isinstance(value, int | float) else parse_timecode(value)
                )
            except ValueError:
                raise ValueError(f"Scene {n}: {value!r} is not a time like 0:06 or 1:13") from None
        for n in range(1, len(starts)):
            if starts[n] <= starts[n - 1]:
                raise ValueError(f"Scene {n + 1} must start after scene {n}")
        if project.video_duration and starts and starts[-1] >= project.video_duration:
            raise ValueError(
                f"The last scene starts at {starts[-1]:.1f}s but the voiceover is only "
                f"{project.video_duration:.1f}s long"
            )
        project.scenes = [
            scene.model_copy(update={"start": round(start, 3)})
            for scene, start in zip(project.scenes, starts, strict=True)
        ]
        project = Project.model_validate(project.model_dump())
        self.save(project)
        return project

    def delete_scenes(self, slug: str, index: int | None = None) -> Project:
        """Remove one scene (by position, starting at 0) or, with no index, all of them."""
        project = self.load(slug)
        if index is None:
            project.scenes = []
        elif 0 <= index < len(project.scenes):
            del project.scenes[index]
        else:
            raise IndexError(f"There is no scene {index + 1}")
        self.save(project)
        return project


def natural_key(name: str) -> list:
    """Sort "2.png" before "10.png" (plain sorting puts "10" first), ignoring case."""
    return [int(part) if part.isdigit() else part for part in re.split(r"(\d+)", name.lower())]
