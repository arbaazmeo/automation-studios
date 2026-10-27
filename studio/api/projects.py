"""API endpoints for video projects."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from studio.config import settings
from studio.media import MediaError
from studio.models import AspectRatio, Project
from studio.projects import ProjectNotFound, ProjectStore
from studio.voiceover import generate_voiceover, import_voiceover, set_script

router = APIRouter(prefix="/api/projects", tags=["projects"])


def get_store() -> ProjectStore:
    return ProjectStore(settings.projects_dir)


Store = Annotated[ProjectStore, Depends(get_store)]


class NewProject(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    formats: list[AspectRatio] = Field(default_factory=lambda: ["16:9"], min_length=1)


class ImportRequest(BaseModel):
    folder: str = Field(description="Folder on this computer with 0-00.png, 0-06.png, ...")


class ScriptRequest(BaseModel):
    text: str = Field(description="Narration; one paragraph per scene, separated by blank lines")


class VoiceoverRequest(BaseModel):
    voice: str | None = None
    rate: str | None = Field(None, pattern=r"^[+-]\d{1,3}%$", examples=["+10%"])


class ImportVoiceoverRequest(BaseModel):
    path: str = Field(description="An MP3/WAV/M4A file on this computer")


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


@router.post("/{slug}/import-media")
def import_media(slug: str, body: ImportRequest, store: Store) -> ImportResult:
    _load(store, slug)  # 404 if the project doesn't exist
    try:
        project, skipped = store.import_media(slug, body.folder)
    except FileNotFoundError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return ImportResult(project=project, skipped=skipped)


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
        return await generate_voiceover(store, slug, voice=body.voice, rate=body.rate)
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
