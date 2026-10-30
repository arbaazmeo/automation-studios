"""The computer the app runs on: choosing a folder to save videos in."""

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from studio.api.projects import local_only
from studio.storage import BAD_NAME, ExportFolderError, FolderListing, check_folder, list_folders

router = APIRouter(prefix="/api/system", tags=["system"], dependencies=[Depends(local_only)])


class NewFolder(BaseModel):
    parent: str
    name: str = Field(min_length=1, max_length=120)


@router.get("/folders")
def folders(path: str | None = None) -> FolderListing:
    """The folders inside `path` (no path: the drives and usual places like Videos)."""
    try:
        return list_folders(path)
    except ExportFolderError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None


@router.post("/folders", status_code=201)
def make_folder(body: NewFolder) -> FolderListing:
    """Create a folder inside `parent` and return its (empty) listing."""
    name = body.name.strip()
    if BAD_NAME.search(name) or name in (".", ".."):
        raise HTTPException(status_code=400, detail="Folder names can't use < > : \" / \\ | ? *")
    try:
        folder = check_folder(str(Path(body.parent) / name))
        return list_folders(str(folder))
    except ExportFolderError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
