"""Reliability: the problems log, storage clean-up and updates (all for this computer only)."""

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel

from studio import logs, maintenance, updater
from studio.api.projects import local_only
from studio.config import settings
from studio.projects import ProjectStore

router = APIRouter(prefix="/api", tags=["reliability"], dependencies=[Depends(local_only)])


class LogView(BaseModel):
    text: str
    file: str


@router.get("/logs")
def get_logs(lines: int = Query(300, ge=10, le=5000)) -> LogView:
    return LogView(text=logs.tail(lines), file=str(logs.log_file().resolve()))


@router.get("/logs/download")
def download_logs() -> FileResponse:
    path = logs.log_file()
    if not path.is_file():
        raise HTTPException(status_code=404, detail="The log is empty: nothing has gone wrong yet")
    return FileResponse(path, filename="automation-studios-log.txt", media_type="text/plain")


@router.delete("/logs")
def clear_logs() -> LogView:
    logs.clear()
    return get_logs()


def _store() -> ProjectStore:
    return ProjectStore(settings.projects_dir)


@router.get("/storage")
def storage() -> maintenance.Usage:
    return maintenance.report(_store(), settings.cache_dir)


@router.post("/storage/cleanup")
def cleanup(body: maintenance.Cleanup) -> maintenance.Freed:
    if not (body.previews or body.candidates or body.cache):
        raise HTTPException(status_code=400, detail="Choose what to clean up")
    return maintenance.clean(_store(), settings.cache_dir, body)


@router.get("/update")
def update_info() -> updater.UpdateInfo:
    return updater.info()


@router.post("/update/check")
def update_check() -> updater.UpdateInfo:
    return updater.info(fetch=True)


@router.post("/update/start", status_code=202)
def update_start() -> updater.Progress:
    try:
        return updater.start()
    except updater.UpdateError as err:
        raise HTTPException(status_code=409, detail=str(err)) from None


@router.get("/update/progress")
def update_progress() -> updater.Progress:
    return updater.progress()
