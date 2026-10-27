"""API endpoints for video projects."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from studio.config import settings
from studio.models import AspectRatio, Project
from studio.projects import ProjectNotFound, ProjectStore

router = APIRouter(prefix="/api/projects", tags=["projects"])


def get_store() -> ProjectStore:
    return ProjectStore(settings.projects_dir)


Store = Annotated[ProjectStore, Depends(get_store)]


class NewProject(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    formats: list[AspectRatio] = Field(default_factory=lambda: ["16:9"], min_length=1)


class ImportRequest(BaseModel):
    folder: str = Field(description="Folder on this computer with 0-00.png, 0-06.png, ...")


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
