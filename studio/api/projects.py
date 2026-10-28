"""API endpoints for video projects."""

import shutil
import uuid
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from studio.config import settings
from studio.effects import FX, MOTIONS, TEMPLATES, TRANSITIONS
from studio.media import MediaError
from studio.models import AspectRatio, Project
from studio.projects import ProjectNotFound, ProjectStore
from studio.render import Quality, RenderError, plan_render
from studio.render_jobs import RenderStatus, get_status, start_render
from studio.voiceover import generate_voiceover, import_voiceover, set_script

router = APIRouter(prefix="/api/projects", tags=["projects"])


def get_store() -> ProjectStore:
    return ProjectStore(settings.projects_dir)


Store = Annotated[ProjectStore, Depends(get_store)]


class NewProject(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    formats: list[AspectRatio] = Field(default_factory=lambda: ["16:9"], min_length=1)


Timing = Literal["auto", "filename", "order"]


class ImportRequest(BaseModel):
    folder: str = Field(description="Folder on this computer with 0-00.png, 0-06.png, ...")
    timing: Timing = "auto"


class ProjectChanges(BaseModel):
    title: str | None = Field(None, min_length=1, max_length=200)
    formats: list[AspectRatio] | None = Field(None, min_length=1)


class TimingsRequest(BaseModel):
    times: list[str | float] = Field(description='One start time per scene, e.g. ["0:00", "0:06"]')


class ScriptRequest(BaseModel):
    text: str = Field(description="Narration; one paragraph per scene, separated by blank lines")


class VoiceoverRequest(BaseModel):
    voice: str | None = None
    rate: str | None = Field(None, pattern=r"^[+-]\d{1,3}%$", examples=["+10%"])
    pitch: str | None = Field(None, pattern=r"^[+-]\d{1,3}Hz$", examples=["-10Hz"])


class ImportVoiceoverRequest(BaseModel):
    path: str = Field(description="An MP3/WAV/M4A file on this computer")


class StyleRequest(BaseModel):
    template: str | None = Field(None, description="Apply a ready-made style first")
    transition: str | None = Field(None, description="Transition for every scene")
    motion: str | None = Field(None, description="Camera motion for every scene")
    fx: list[str] | None = Field(None, description="Atmosphere FX for the whole video")


class SceneStyleRequest(BaseModel):
    transition: str | None = Field(None, description="Transition into this scene")
    motion: str | None = None


def _check_style(transition: str | None, motion: str | None, fx: list[str] | None = None) -> None:
    if transition is not None and transition not in TRANSITIONS:
        raise HTTPException(status_code=400, detail=f"Unknown transition '{transition}'")
    if motion is not None and motion not in MOTIONS:
        raise HTTPException(status_code=400, detail=f"Unknown motion '{motion}'")
    unknown = [name for name in fx or [] if name not in FX]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Unknown FX: {', '.join(unknown)}")


class RenderRequest(BaseModel):
    aspect: AspectRatio = "16:9"
    quality: Quality = "preview"


class RenderFile(BaseModel):
    path: str
    size_mb: float
    modified: float


class ImportResult(BaseModel):
    project: Project
    skipped: list[str]


def _load(store: ProjectStore, slug: str) -> Project:
    try:
        return store.load(slug)
    except ProjectNotFound:
        raise HTTPException(status_code=404, detail=f"Project '{slug}' not found") from None


@router.get("")
def list_projects(store: Store) -> list[Project]:
    return store.list_all()


@router.post("", status_code=201)
def create_project(body: NewProject, store: Store) -> Project:
    return store.create(body.title, body.formats)


@router.get("/{slug}")
def get_project(slug: str, store: Store) -> Project:
    return _load(store, slug)


@router.patch("/{slug}")
def change_project(slug: str, body: ProjectChanges, store: Store) -> Project:
    """Rename a project or change which shapes (16:9, 9:16, 1:1) it is made in."""
    project = _load(store, slug)
    if body.title is not None:
        project.title = body.title
    if body.formats is not None:
        project.formats = list(dict.fromkeys(body.formats))
    store.save(project)
    return project


@router.post("/{slug}/import-media")
def import_media(slug: str, body: ImportRequest, store: Store) -> ImportResult:
    _load(store, slug)  # 404 if the project doesn't exist
    try:
        project, skipped = store.import_media(slug, body.folder, body.timing)
    except (FileNotFoundError, ValueError) as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return ImportResult(project=project, skipped=skipped)


def _save_uploads(store: ProjectStore, slug: str, files: list[UploadFile]) -> Path:
    """Save uploaded files into a temporary folder inside the project."""
    folder = store.folder(slug) / ".uploads" / uuid.uuid4().hex
    folder.mkdir(parents=True)
    for upload in files:
        # A folder upload sends names like "Batch 7/0-06.png"; keep just the file name
        name = Path((upload.filename or "file").replace("\\", "/")).name
        if name in ("", ".", ".."):
            continue
        with open(folder / name, "wb") as out:
            shutil.copyfileobj(upload.file, out)
    return folder


@router.post("/{slug}/upload-media")
def upload_media(
    slug: str,
    store: Store,
    files: Annotated[list[UploadFile], File(description="Images or video clips")],
    timing: Annotated[Timing, Form()] = "auto",
) -> ImportResult:
    """Like import-media, but the files come from the browser (Browse / drag & drop)."""
    _load(store, slug)
    temp = _save_uploads(store, slug, files)
    try:
        project, skipped = store.import_media(slug, temp, timing)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    finally:
        shutil.rmtree(temp.parent, ignore_errors=True)
    return ImportResult(project=project, skipped=skipped)


@router.post("/{slug}/upload-voiceover")
def upload_voiceover(
    slug: str, store: Store, file: Annotated[UploadFile, File(description="MP3/WAV/M4A")]
) -> Project:
    _load(store, slug)
    temp = _save_uploads(store, slug, [file])
    try:
        return import_voiceover(store, slug, next(temp.iterdir()))
    except (ValueError, MediaError) as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    finally:
        shutil.rmtree(temp.parent, ignore_errors=True)


@router.put("/{slug}/timings")
def update_timings(slug: str, body: TimingsRequest, store: Store) -> Project:
    """Set when each scene starts, e.g. ["0:00", "0:06", "1:13"]."""
    _load(store, slug)
    try:
        return store.set_timings(slug, body.times)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None


@router.delete("/{slug}/scenes")
def delete_all_scenes(slug: str, store: Store) -> Project:
    _load(store, slug)
    return store.delete_scenes(slug)


@router.delete("/{slug}/scenes/{index}")
def delete_scene(slug: str, index: int, store: Store) -> Project:
    """Remove one scene. index starts at 0 for the first scene."""
    _load(store, slug)
    try:
        return store.delete_scenes(slug, index)
    except IndexError as err:
        raise HTTPException(status_code=404, detail=str(err)) from None


@router.put("/{slug}/script")
def update_script(slug: str, body: ScriptRequest, store: Store) -> Project:
    _load(store, slug)
    try:
        return set_script(store, slug, body.text)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None


@router.post("/{slug}/voiceover")
async def create_voiceover(slug: str, body: VoiceoverRequest, store: Store) -> Project:
    _load(store, slug)
    try:
        return await generate_voiceover(
            store, slug, voice=body.voice, rate=body.rate, pitch=body.pitch
        )
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    except MediaError as err:
        raise HTTPException(status_code=500, detail=str(err)) from None
    except Exception as err:  # network problems, unknown voice, service down...
        raise HTTPException(status_code=502, detail=f"Voice service error: {err}") from None


@router.post("/{slug}/import-voiceover")
def attach_voiceover(slug: str, body: ImportVoiceoverRequest, store: Store) -> Project:
    _load(store, slug)
    try:
        return import_voiceover(store, slug, body.path)
    except (FileNotFoundError, ValueError, MediaError) as err:
        raise HTTPException(status_code=400, detail=str(err)) from None


@router.get("/{slug}/files/{file_path:path}")
def get_file(slug: str, file_path: str, store: Store) -> FileResponse:
    """Send a file from inside the project folder (audio, images, renders)."""
    _load(store, slug)
    folder = store.folder(slug).resolve()
    target = (folder / file_path).resolve()
    # Refuse anything outside the project folder, e.g. "../../.env"
    if not target.is_relative_to(folder) or not target.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(target)


@router.patch("/{slug}/style")
def update_style(slug: str, body: StyleRequest, store: Store) -> Project:
    """Set the look of the whole video: a template and/or transition, motion and FX."""
    project = _load(store, slug)
    transition, motion, fx = body.transition, body.motion, body.fx
    if body.template is not None:
        template = next((t for t in TEMPLATES if t.name == body.template), None)
        if template is None:
            raise HTTPException(status_code=400, detail=f"Unknown template '{body.template}'")
        # Anything you chose yourself wins over the template
        transition = transition or template.transition
        motion = motion or template.motion
        fx = template.fx if fx is None else fx
        project.style_preset = template.name
    _check_style(transition, motion, fx)

    changes = {k: v for k, v in {"transition": transition, "motion": motion}.items() if v}
    project.scenes = [scene.model_copy(update=changes) for scene in project.scenes]
    if fx is not None:
        project.fx = fx
    store.save(project)
    return project


@router.patch("/{slug}/scenes/{index}")
def update_scene_style(slug: str, index: int, body: SceneStyleRequest, store: Store) -> Project:
    """Give one scene its own transition or camera motion. index starts at 0."""
    project = _load(store, slug)
    if not 0 <= index < len(project.scenes):
        raise HTTPException(status_code=404, detail=f"There is no scene {index + 1}")
    _check_style(body.transition, body.motion)
    changes = body.model_dump(exclude_none=True)
    project.scenes[index] = project.scenes[index].model_copy(update=changes)
    store.save(project)
    return project


@router.post("/{slug}/render", status_code=202)
def render(slug: str, body: RenderRequest, store: Store) -> RenderStatus:
    """Start rendering in the background. Check progress with GET /render."""
    project = _load(store, slug)
    try:
        plan_render(project, store.folder(slug), body.aspect, body.quality)  # quick checks
        return start_render(store, slug, body.aspect, body.quality)
    except RenderError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    except RuntimeError as err:
        raise HTTPException(status_code=409, detail=str(err)) from None


@router.get("/{slug}/render")
def render_status(slug: str, store: Store) -> RenderStatus:
    _load(store, slug)
    return get_status(slug)


@router.get("/{slug}/renders")
def list_renders(slug: str, store: Store) -> list[RenderFile]:
    _load(store, slug)
    folder = store.folder(slug)
    files = sorted(
        (folder / "renders").glob("*.mp4"), key=lambda f: f.stat().st_mtime, reverse=True
    )
    return [
        RenderFile(
            path=f.relative_to(folder).as_posix(),
            size_mb=round(f.stat().st_size / 1_000_000, 1),
            modified=f.stat().st_mtime,
        )
        for f in files
        if not f.name.endswith(".tmp.mp4")
    ]
