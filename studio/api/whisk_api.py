"""Google Whisk bridge: the browser extension's end of the connection, and the switch."""

import io
import zipfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from studio import whisk
from studio.api.projects import local_only
from studio.api.settings_api import write_env
from studio.config import reload_settings, settings
from studio.image_studio import MAX_PICTURE, _looks_like_picture

router = APIRouter(prefix="/api/whisk", tags=["google whisk"], dependencies=[Depends(local_only)])
EXTENSION = Path(__file__).resolve().parents[2] / "extension" / "whisk"


class WhiskStatus(BaseModel):
    enabled: bool
    connected: bool
    pending: int
    working: int
    seen_seconds_ago: float | None
    extension_folder: str


class Enabled(BaseModel):
    enabled: bool


class Failure(BaseModel):
    message: str = ""


def _status() -> WhiskStatus:
    return WhiskStatus(
        enabled=settings.use_whisk, extension_folder=str(EXTENSION), **whisk.status()
    )


@router.get("/status")
def status() -> WhiskStatus:
    reload_settings()
    return _status()


@router.put("/enabled")
def set_enabled(body: Enabled) -> WhiskStatus:
    """On: every picture is drawn by Whisk (and nothing else), through the extension."""
    write_env({"STUDIO_USE_WHISK": "true" if body.enabled else "false"})
    return _status()


# ---- used by the extension (it asks for work, then sends the picture back)


@router.post("/ping")
def ping() -> dict:
    whisk.touch()
    return {"ok": True}


@router.get("/next", response_model=None)
def next_prompt(wait: float = Query(20, ge=0, le=25)) -> dict | Response:
    """The next prompt to make in Whisk. Waits up to `wait` seconds; 204 when there is none."""
    found = whisk.next_request(wait)
    return found if found else Response(status_code=204)


@router.post("/{request_id}/result")
async def result(request_id: str, request: Request) -> dict:
    data = await request.body()
    if len(data) > MAX_PICTURE or not _looks_like_picture(data):
        try:
            whisk.fail(request_id, "what came back wasn't a picture")
        except KeyError:
            pass
        raise HTTPException(status_code=400, detail="That isn't a PNG, JPG or WEBP picture")
    try:
        whisk.finish(request_id, data, request.headers.get("content-type", "image/png"))
    except KeyError:
        raise HTTPException(status_code=404, detail="Nobody is waiting for that picture") from None
    return {"ok": True}


@router.post("/{request_id}/error")
def error(request_id: str, body: Failure) -> dict:
    try:
        whisk.fail(request_id, body.message)
    except KeyError:
        raise HTTPException(status_code=404, detail="Nobody is waiting for that picture") from None
    return {"ok": True}


@router.get("/extension.zip")
def extension_zip() -> StreamingResponse:
    """The extension as a ZIP (unzip it, then "Load unpacked" in the browser's extensions page)."""
    if not EXTENSION.is_dir():
        raise HTTPException(status_code=404, detail="The extension files are missing")
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(EXTENSION.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts:
                z.write(path, f"whisk-extension/{path.relative_to(EXTENSION).as_posix()}")
    out.seek(0)
    headers = {"Content-Disposition": 'attachment; filename="automation-studios-whisk.zip"'}
    return StreamingResponse(out, media_type="application/zip", headers=headers)
