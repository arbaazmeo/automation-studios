"""API endpoints for video projects."""

import shutil
import uuid
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from studio import backups
from studio.config import settings
from studio.effects import FX, MOTIONS, TEMPLATES, TRANSITIONS
from studio.elevenlabs import ElevenLabsError
from studio.media import MediaError
from studio.models import AspectRatio, Project
from studio.projects import ProjectNotFound, ProjectStore
from studio.render import Quality, RenderError, plan_render
from studio.render_jobs import (
    RenderStatus,
    forget_export,
    get_status,
    recorded_exports,
    start_render,
)
from studio.storage import (
    ExportFolderError,
    NotEnoughSpace,
    check_folder,
    check_space,
    clean_file_name,
    estimate_bytes,
    free_space,
    reveal,
)
from studio.voice import VoiceError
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
    instructions: str | None = Field(None, max_length=4000)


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
    captions: bool = Field(True, description="A template also sets its caption style")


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
    folder: str | None = None  # where to save the video; default: the project's renders folder
    file_name: str | None = None


class RenderFile(BaseModel):
    path: str  # inside the project folder, or the full path for videos saved elsewhere
    size_mb: float
    modified: float
    url: str = ""  # where the browser can play / download it
    full_path: str = ""
    external: bool = False


class ExportInfo(BaseModel):
    default_folder: str
    folder: str
    file_name: str
    free_bytes: int
    needed_bytes: int
    exists: bool  # a video with this name is already there (it will be replaced)


class RevealRequest(BaseModel):
    path: str


LOCAL = {"127.0.0.1", "::1", "localhost", "testclient"}


def local_only(request: Request) -> None:
    """Things that touch the computer itself (folders, Explorer) only work on this computer."""
    if not request.client or request.client.host not in LOCAL:
        raise HTTPException(status_code=403, detail="Only works on the computer running the app")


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


@router.get("/{slug}/backups")
def list_versions(slug: str, store: Store) -> list[backups.Version]:
    """Saved versions of this project's data, newest first."""
    _load(store, slug)
    return backups.versions(store.folder(slug))


@router.post("/{slug}/backups", status_code=201)
def save_version(slug: str, store: Store) -> list[backups.Version]:
    """Keep the project as it is now (a version you can come back to)."""
    _load(store, slug)
    backups.snapshot(store.folder(slug), "manual")
    return backups.versions(store.folder(slug))


@router.post("/{slug}/backups/{version_id}/restore")
def restore_version(slug: str, version_id: str, store: Store) -> Project:
    project = _load(store, slug)
    try:
        backups.restore(store.folder(project.slug), version_id)
    except backups.BackupError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return store.load(slug)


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
    if body.instructions is not None:
        project.instructions = body.instructions.strip()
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
    except (VoiceError, ElevenLabsError) as err:  # the reason is already in plain words
        raise HTTPException(status_code=502, detail=str(err)) from None
    except Exception as err:  # anything unexpected (the type is kept: "Voice service error")
        raise HTTPException(
            status_code=502, detail=f"Voice service error: {type(err).__name__}: {err}"
        ) from None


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
        if template.caption_style and body.captions:
            project.captions.style = template.caption_style
    _check_style(transition, motion, fx)

    changes = {k: v for k, v in {"transition": transition, "motion": motion}.items() if v}
    project.scenes = [scene.model_copy(update=changes) for scene in project.scenes]
    if fx is not None:
        project.fx = fx
    store.save(project)
    return project


class BulkStyleRequest(SceneStyleRequest):
    scenes: list[int] | None = Field(
        None, description="Which scenes (0 = the first); leave out for every scene"
    )


@router.patch("/{slug}/scenes")
def update_scenes_style(slug: str, body: BulkStyleRequest, store: Store) -> Project:
    """The same transition and/or camera motion on every scene, or on the chosen ones."""
    project = _load(store, slug)
    _check_style(body.transition, body.motion)
    count = len(project.scenes)
    chosen = range(count) if body.scenes is None else sorted(set(body.scenes))
    if wrong := [i + 1 for i in chosen if not 0 <= i < count]:
        raise HTTPException(status_code=400, detail=f"There is no scene {wrong[0]}")
    changes = body.model_dump(exclude_none=True, exclude={"scenes"})
    for i in chosen:
        project.scenes[i] = project.scenes[i].model_copy(update=changes)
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


def _default_name(aspect: AspectRatio, quality: Quality) -> str:
    return f"{'video' if quality == 'final' else 'preview'}_{aspect.replace(':', 'x')}"


def _target(store: ProjectStore, slug: str, body: RenderRequest) -> tuple[Path, Path]:
    """(folder, full video path) for a render request; the folder is checked and created."""
    default = store.folder(slug).resolve() / "renders"
    try:
        folder = check_folder(body.folder) if body.folder else default
    except ExportFolderError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    except NotEnoughSpace as err:
        raise HTTPException(status_code=507, detail=str(err)) from None
    name = clean_file_name(body.file_name or "", _default_name(body.aspect, body.quality))
    return folder, folder / name


@router.get("/{slug}/export-info")
def export_info(
    slug: str, store: Store, aspect: AspectRatio = "16:9", quality: Quality = "preview",
    folder: str | None = None, file_name: str | None = None,
) -> ExportInfo:  # fmt: skip
    """Where the video would be saved, the free space there and roughly what it needs."""
    project = _load(store, slug)
    default = store.folder(slug).resolve() / "renders"
    name = clean_file_name(file_name or "", _default_name(aspect, quality))
    chosen = Path(folder).expanduser() if folder else None
    where = chosen if chosen and chosen.is_absolute() else default
    needed = 0
    try:
        plan = plan_render(project, store.folder(slug), aspect, quality)
        needed = estimate_bytes(plan.total_frames / plan.fps, quality, plan.width, plan.height)
    except RenderError:
        pass  # not ready to render yet: no estimate
    return ExportInfo(
        default_folder=str(default), folder=str(where), file_name=name,
        free_bytes=free_space(where), needed_bytes=needed, exists=(where / name).is_file(),
    )  # fmt: skip


@router.post("/{slug}/render", status_code=202)
def render(slug: str, body: RenderRequest, store: Store) -> RenderStatus:
    """Start rendering in the background. Check progress with GET /render."""
    project = _load(store, slug)
    try:
        plan = plan_render(project, store.folder(slug), body.aspect, body.quality)  # quick checks
    except RenderError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    folder, output = _target(store, slug, body)
    try:
        seconds = plan.total_frames / plan.fps
        check_space(folder, estimate_bytes(seconds, body.quality, plan.width, plan.height))
        return start_render(store, slug, body.aspect, body.quality, output)
    except NotEnoughSpace as err:
        raise HTTPException(status_code=507, detail=str(err)) from None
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
    inside = [
        f for f in (folder / "renders").glob("*")
        if f.suffix in (".mp4", ".mov") and ".tmp." not in f.name
    ]  # fmt: skip
    exports = recorded_exports(folder)
    files = sorted(inside + exports, key=lambda f: f.stat().st_mtime, reverse=True)
    out = []
    for f in files:
        stat = f.stat()
        external = f in exports
        path = str(f) if external else f.relative_to(folder).as_posix()
        url = (
            f"/api/projects/{slug}/exports/file?path={quote(str(f))}&v={stat.st_mtime}"
            if external
            else f"/api/projects/{slug}/files/{path}?v={stat.st_mtime}"
        )
        out.append(
            RenderFile(
                path=path,
                size_mb=round(stat.st_size / 1_000_000, 1),
                modified=stat.st_mtime,
                url=url,
                full_path=str(f.resolve()),
                external=external,
            )  # fmt: skip
        )
    return out


def _render_file(store: ProjectStore, slug: str, path: str) -> Path:
    """A finished video of this project: in its renders folder, or one it saved elsewhere."""
    folder = store.folder(slug).resolve()
    given = Path(path)
    if given.is_absolute() and given in recorded_exports(folder):
        return given
    target = (folder / given).resolve()  # (an absolute `given` replaces the folder)
    in_renders = target.is_relative_to(folder / "renders") and target.suffix in (".mp4", ".mov")
    if in_renders and target.is_file():
        return target
    raise HTTPException(status_code=404, detail="Video not found")


@router.get("/{slug}/exports/file")
def export_file(slug: str, path: str, store: Store) -> FileResponse:
    """Play or download a video this project saved in another folder."""
    _load(store, slug)
    return FileResponse(_render_file(store, slug, path))


@router.delete("/{slug}/renders")
def delete_render(slug: str, path: str, store: Store) -> list[RenderFile]:
    """Delete a finished video (frees space). Only this project's own videos."""
    _load(store, slug)
    target = _render_file(store, slug, path)
    target.unlink()
    forget_export(store.folder(slug), target)
    return list_renders(slug, store)


@router.post("/{slug}/reveal")
def reveal_render(slug: str, body: RevealRequest, store: Store, request: Request) -> dict:
    """Show a finished video in Explorer / Finder."""
    local_only(request)
    _load(store, slug)
    reveal(_render_file(store, slug, body.path))
    return {"ok": True}
