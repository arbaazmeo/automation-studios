"""API endpoints for the timeline editor."""

import json
import shutil
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from studio.api.projects import Store, _load
from studio.effect_preview import PreviewError, effect_preview, transition_preview
from studio.media import MediaError, probe_duration
from studio.models import AspectRatio, Project
from studio.projects import MEDIA_EXTENSIONS
from studio.render import ANIMATED_STICKER, IMAGE_EXTENSIONS
from studio.timeline import TimelineEdit, TimelineError, apply_edit, timeline_words, waveform
from studio.voice import Word

router = APIRouter(prefix="/api/projects", tags=["timeline"])


class Timeline(BaseModel):
    project: Project
    words: list[Word]
    durations: dict[str, float]  # length in seconds of every music / sound / video file


def _timeline(store, project: Project) -> Timeline:
    folder = store.folder(project.slug)
    durations = {}
    looping = (*IMAGE_EXTENSIONS, ANIMATED_STICKER)  # pictures and stickers have no length
    videos = [m for m in [s.media for s in project.scenes] + [o.media for o in project.overlays]
              if m and Path(m).suffix.lower() not in looping]  # fmt: skip
    for path in [c.path for c in project.audio_clips] + videos:
        if path not in durations:
            try:
                durations[path] = round(probe_duration(folder / path), 3)
            except MediaError:
                durations[path] = 0.0
    return Timeline(project=project, words=timeline_words(store, project.slug), durations=durations)


@router.get("/{slug}/timeline")
def get_timeline(slug: str, store: Store) -> Timeline:
    """Everything the timeline editor shows."""
    return _timeline(store, _load(store, slug))


@router.put("/{slug}/timeline")
def save_timeline(slug: str, body: TimelineEdit, store: Store) -> Timeline:
    """Save hand edits: all of them, or (if anything is wrong) none of them."""
    _load(store, slug)
    try:
        project = apply_edit(store, slug, body)
    except TimelineError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return _timeline(store, project)


@router.get("/{slug}/waveform")
def get_waveform(slug: str, path: str, store: Store) -> dict:
    """Loudness peaks of one of the project's audio files, for drawing it."""
    _load(store, slug)
    try:
        return waveform(store.folder(slug), path)
    except TimelineError as err:
        raise HTTPException(status_code=404, detail=str(err)) from None
    except MediaError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None


@router.post("/{slug}/media-file")
def upload_media_file(
    slug: str, store: Store, file: Annotated[UploadFile, File(description="An image or clip")]
) -> dict:
    """Add one picture or clip to the project (e.g. to replace a scene's picture).

    Returns its path; the timeline then puts it on a scene and saves.
    """
    _load(store, slug)
    name = Path((file.filename or "file").replace("\\", "/")).name
    suffix = Path(name).suffix.lower()
    if suffix not in MEDIA_EXTENSIONS:
        raise HTTPException(status_code=400, detail=f"Not a picture or video clip: {name}")
    folder = store.folder(slug) / "images"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"manual-{uuid.uuid4().hex[:8]}{suffix}"
    with open(target, "wb") as out:
        shutil.copyfileobj(file.file, out)
    return {"path": target.relative_to(store.folder(slug)).as_posix()}


class MediaFile(BaseModel):
    path: str
    kind: str  # "image" or "video"
    duration: float | None = None
    size_mb: float


@router.get("/{slug}/media")
def list_media(slug: str, store: Store) -> list[MediaFile]:
    """Every picture and clip in the project, for the editor's media panel."""
    _load(store, slug)
    folder = store.folder(slug)
    found = []
    for file in sorted((folder / "images").glob("*")) if (folder / "images").is_dir() else []:
        suffix = file.suffix.lower()
        if not file.is_file() or suffix not in MEDIA_EXTENSIONS:
            continue
        video = suffix not in IMAGE_EXTENSIONS
        duration = None
        if video:
            try:
                duration = round(probe_duration(file), 3)
            except MediaError:
                continue
        found.append(
            MediaFile(
                path=file.relative_to(folder).as_posix(),
                kind="video" if video else "image",
                duration=duration,
                size_mb=round(file.stat().st_size / 1e6, 2),
            )
        )
    return found


# ---------------------------------------------------------------- effects


class EffectPreviewRequest(BaseModel):
    kind: str
    intensity: float = Field(60, ge=0, le=100)
    aspect: AspectRatio = "16:9"
    at: float = Field(0, ge=0, description="Use the picture at this time")


class TransitionPreviewRequest(BaseModel):
    name: str
    aspect: AspectRatio = "16:9"
    at: float = Field(0, ge=0)


@router.post("/{slug}/effects/preview")
def preview_effect(slug: str, body: EffectPreviewRequest, store: Store) -> dict:
    """A 2-second sample of an effect on your own picture (made once, then reused)."""
    _load(store, slug)
    try:
        path = effect_preview(store, slug, body.kind, body.intensity, body.aspect, body.at)
    except (PreviewError, MediaError) as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return {"url": f"/api/projects/{slug}/files/{path.relative_to(store.folder(slug)).as_posix()}"}


@router.post("/{slug}/transitions/preview")
def preview_transition(slug: str, body: TransitionPreviewRequest, store: Store) -> dict:
    """A 2-second sample of a transition between two of your pictures."""
    _load(store, slug)
    try:
        path = transition_preview(store, slug, body.name, body.aspect, body.at)
    except (PreviewError, MediaError) as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return {"url": f"/api/projects/{slug}/files/{path.relative_to(store.folder(slug)).as_posix()}"}


# ---------------------------------------------------------------- stickers

STICKERS = Path(__file__).resolve().parents[2] / "assets" / "stickers"


@router.post("/{slug}/stickers/{sticker_id}")
def add_sticker(slug: str, sticker_id: str, store: Store) -> dict:
    """Copy a sticker into the project (so the project stands on its own); returns its path."""
    _load(store, slug)
    catalogue = json.loads((STICKERS / "stickers.json").read_text("utf-8"))
    known = {s["id"]: s["file"] for s in catalogue}
    if sticker_id not in known:
        raise HTTPException(status_code=404, detail="Unknown sticker")
    source = STICKERS / known[sticker_id]
    folder = store.folder(slug) / "images"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"sticker-{sticker_id}{source.suffix}"
    if not target.is_file():
        shutil.copyfile(source, target)
    return {"path": target.relative_to(store.folder(slug)).as_posix()}
