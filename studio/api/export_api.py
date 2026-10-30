"""The export window (CapCut-style) and the video's cover."""

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from studio.api.projects import Store, _load
from studio.cover import CoverError, cover_preview
from studio.export import (
    ExportError,
    ExportSettings,
    RightsItem,
    available_codecs,
    copyright_report,
    estimate_bytes,
    output_names,
)
from studio.media import MediaError
from studio.models import AspectRatio, Cover, Project
from studio.render import RenderError, plan_render
from studio.render_jobs import RenderStatus, cancel_job, start_export
from studio.storage import (
    ExportFolderError,
    NotEnoughSpace,
    check_folder,
    check_space,
    free_space,
)

router = APIRouter(prefix="/api", tags=["export"])


class ExportOptions(BaseModel):
    codecs: dict[str, bool]  # which codecs this computer's FFmpeg can make


class ExportEstimate(BaseModel):
    seconds: float
    bytes: int
    folder: str
    default_folder: str
    free_bytes: int
    files: dict[str, str]  # kind → file name
    existing: list[str]  # files that are already there (they will be replaced)


class CoverPreview(BaseModel):
    cover: Cover
    aspect: AspectRatio = "16:9"


@router.get("/export-options")
def export_options() -> ExportOptions:
    return ExportOptions(codecs=available_codecs())


def _folder(store, slug: str, settings: ExportSettings) -> Path:
    if not settings.folder:
        return store.folder(slug).resolve() / "renders"
    return Path(settings.folder).expanduser()


@router.post("/projects/{slug}/export/estimate")
def estimate(slug: str, settings: ExportSettings, store: Store) -> ExportEstimate:
    """Duration, roughly how big the files will be and the free space where they go."""
    project = _load(store, slug)
    folder = _folder(store, slug, settings)
    if not folder.is_absolute():
        folder = store.folder(slug).resolve() / "renders"
    try:
        files = output_names(settings, folder)
    except ExportError:
        files = {}
    seconds = project.video_duration or 0
    return ExportEstimate(
        seconds=seconds, bytes=estimate_bytes(settings, seconds), folder=str(folder),
        default_folder=str(store.folder(slug).resolve() / "renders"), free_bytes=free_space(folder),
        files={k: v.name for k, v in files.items()},
        existing=[v.name for v in files.values() if v.is_file()],
    )  # fmt: skip


@router.post("/projects/{slug}/export", status_code=202)
def export(slug: str, settings: ExportSettings, store: Store) -> RenderStatus:
    """Start exporting in the background; follow it with GET /projects/{slug}/render."""
    project = _load(store, slug)
    try:
        output_names(settings, Path("."))
        if settings.video.enabled or settings.gif.enabled:
            plan_render(project, store.folder(slug), settings.aspect, "final")
        folder = (
            check_folder(settings.folder) if settings.folder else _folder(store, slug, settings)
        )
        folder.mkdir(parents=True, exist_ok=True)
        seconds = project.video_duration or 0
        check_space(folder, estimate_bytes(settings, seconds) * 2 + 80_000_000)
        return start_export(store, slug, settings, folder)
    except (RenderError, ExportError, ExportFolderError) as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    except NotEnoughSpace as err:
        raise HTTPException(status_code=507, detail=str(err)) from None
    except RuntimeError as err:
        raise HTTPException(status_code=409, detail=str(err)) from None


@router.post("/projects/{slug}/render/cancel")
def cancel(slug: str, store: Store) -> RenderStatus:
    """Stop the export (or render) that is running; its half-made files are deleted."""
    _load(store, slug)
    return cancel_job(slug)


@router.get("/projects/{slug}/copyright")
def check_copyright(slug: str, store: Store) -> list[RightsItem]:
    """Where each sound and sticker comes from and what it may be used for."""
    return copyright_report(_load(store, slug))


# ---------------------------------------------------------------- cover


def _cover_file(store, slug: str, project: Project, cover: Cover, aspect: AspectRatio) -> Path:
    try:
        return cover_preview(project, store.folder(slug), aspect, cover)
    except CoverError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    except MediaError as err:
        raise HTTPException(status_code=500, detail=str(err)) from None


@router.get("/projects/{slug}/cover.png")
def cover_image(slug: str, store: Store, aspect: AspectRatio = "16:9") -> FileResponse:
    """The saved cover, as a picture (the editor's cover box, the export window)."""
    project = _load(store, slug)
    return FileResponse(_cover_file(store, slug, project, project.cover, aspect))


@router.post("/projects/{slug}/cover/preview")
def preview_cover(slug: str, body: CoverPreview, store: Store) -> dict:
    """A cover that isn't saved yet, while you edit it. Returns its address."""
    project = _load(store, slug)
    path = _cover_file(store, slug, project, body.cover, body.aspect)
    return {"url": f"/api/projects/{slug}/files/.previews/{path.name}"}


@router.put("/projects/{slug}/cover")
def save_cover(slug: str, cover: Cover, store: Store) -> Project:
    project = _load(store, slug)
    if cover.source == "image" and (
        not cover.image
        or not (store.folder(slug) / cover.image)
        .resolve()
        .is_relative_to(store.folder(slug).resolve())
    ):
        raise HTTPException(status_code=400, detail="Choose a picture from this project")
    project.cover = cover
    store.save(project)
    return project
