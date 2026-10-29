"""API endpoints for captions."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from studio.api.projects import Store, _load
from studio.caption_preview import make_preview
from studio.caption_styles import BUNDLED_FONTS
from studio.captions import (
    CAPTION_STYLES,
    STYLES_BY_NAME,
    CaptionError,
    CaptionStyle,
    Line,
    Source,
    generate_words,
    lines_to_words,
    load_words,
    remove_words,
    save_words,
    words_to_lines,
)
from studio.config import settings
from studio.media import MediaError
from studio.models import AspectRatio, CaptionSettings, Project

router = APIRouter(tags=["captions"])


class CaptionsInfo(BaseModel):
    settings: CaptionSettings
    lines: list[Line]
    words: int


class GenerateRequest(BaseModel):
    source: Source = "auto"
    language: str | None = Field(None, description="e.g. en, ur, hi; empty = detect")


class PreviewRequest(CaptionSettings):
    aspect: AspectRatio | None = None


class LinesRequest(BaseModel):
    lines: list[Line]


def _info(store, project: Project) -> CaptionsInfo:
    words = load_words(store, project.slug)
    return CaptionsInfo(settings=project.captions, lines=words_to_lines(words), words=len(words))


@router.get("/api/caption-styles")
def caption_styles() -> list[CaptionStyle]:
    return CAPTION_STYLES


@router.get("/api/caption-fonts")
def caption_fonts() -> list[str]:
    """The fonts that come with the app (every computer draws them the same way)."""
    return list(BUNDLED_FONTS)


@router.get("/api/projects/{slug}/captions")
def get_captions(slug: str, store: Store) -> CaptionsInfo:
    return _info(store, _load(store, slug))


@router.post("/api/projects/{slug}/captions/generate")
def make_captions(slug: str, body: GenerateRequest, store: Store) -> CaptionsInfo:
    """Work out the time of every spoken word (see studio/captions.py for the sources)."""
    project = _load(store, slug)
    try:
        generate_words(store, slug, body.source, settings.groq_api_key, body.language)
    except CaptionError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    project.captions.enabled = True
    store.save(project)
    return _info(store, project)


@router.put("/api/projects/{slug}/captions/lines")
def edit_lines(slug: str, body: LinesRequest, store: Store) -> CaptionsInfo:
    """Save edited caption text. Unchanged lines keep their exact timing."""
    project = _load(store, slug)
    words = lines_to_words(body.lines, load_words(store, slug))
    save_words(store, slug, words)
    return _info(store, project)


@router.patch("/api/projects/{slug}/captions/settings")
def caption_settings(slug: str, body: CaptionSettings, store: Store) -> CaptionsInfo:
    project = _load(store, slug)
    if body.style not in STYLES_BY_NAME:
        raise HTTPException(status_code=400, detail=f"Unknown caption style '{body.style}'")
    project.captions = body
    store.save(project)
    return _info(store, project)


@router.delete("/api/projects/{slug}/captions")
def delete_captions(slug: str, store: Store) -> CaptionsInfo:
    project = _load(store, slug)
    remove_words(store, slug)
    project.captions.enabled = False
    store.save(project)
    return _info(store, project)


@router.post("/api/projects/{slug}/captions/preview")
def preview_captions(slug: str, body: PreviewRequest, store: Store) -> dict:
    """A short sample of your video in this caption style (made once, then reused)."""
    _load(store, slug)
    settings_only = CaptionSettings(**body.model_dump(exclude={"aspect"}))
    try:
        path = make_preview(store, slug, settings_only, body.aspect)
    except (CaptionError, MediaError) as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    relative = path.relative_to(store.folder(slug)).as_posix()
    return {"url": f"/api/projects/{slug}/files/{relative}"}
