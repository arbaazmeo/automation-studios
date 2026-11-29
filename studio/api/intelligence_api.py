"""Intelligence routes: follow channels, outliers, growth, topic ideas.

Served at /api/intelligence and, for compatibility, at the older /api/competitors."""

import threading

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from studio.api.projects import local_only
from studio.intelligence import Intelligence, IntelligenceError
from studio.script_writer import IdeaList, IdeasRequest, ScriptError, suggest_ideas

router = APIRouter(tags=["intelligence"], dependencies=[Depends(local_only)])
_service: Intelligence | None = None
_service_lock = threading.Lock()


def get_service() -> Intelligence:
    """One engine for the whole app (one repository lock, so no update is lost)."""
    global _service
    with _service_lock:
        if _service is None:
            _service = Intelligence()
        return _service


Service = Depends(get_service)


def _bad(err: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(err))


class AddChannel(BaseModel):
    ref: str = Field(max_length=300, description="A channel link, @handle or channel id")


class IdeasFor(BaseModel):
    niche: str = Field("", max_length=300)
    language: str = Field("English", max_length=40)
    format: str = Field("short", pattern="^(short|long)$")
    count: int = Field(8, ge=3, le=15)


class Ideas(BaseModel):
    ideas: IdeaList
    provider: str


@router.get("")
def channels(svc: Intelligence = Service) -> dict:
    return {"connected": svc.source.connected(), "channels": svc.listing()}


@router.post("")
def add(body: AddChannel, svc: Intelligence = Service) -> dict:
    try:
        return svc.add(body.ref)
    except IntelligenceError as err:
        raise _bad(err) from None


@router.get("/{channel_id}")
def one(channel_id: str, svc: Intelligence = Service) -> dict:
    try:
        return svc.detail(channel_id)
    except IntelligenceError as err:
        raise HTTPException(status_code=404, detail=str(err)) from None


@router.post("/{channel_id}/refresh")
def refresh(channel_id: str, svc: Intelligence = Service) -> dict:
    try:
        return svc.refresh(channel_id)
    except IntelligenceError as err:
        raise _bad(err) from None


@router.delete("/{channel_id}")
def remove(channel_id: str, svc: Intelligence = Service) -> dict:
    try:
        svc.remove(channel_id)
    except IntelligenceError as err:
        raise HTTPException(status_code=404, detail=str(err)) from None
    return {"ok": True}


@router.post("/{channel_id}/ideas")
def ideas(channel_id: str, body: IdeasFor, svc: Intelligence = Service) -> Ideas:
    """Topic ideas that borrow the PATTERN of this channel's best videos (never their words).

    This route is the one place the two engines meet: the Script Writer's idea generator is
    handed plain titles; the Intelligence package knows nothing about it."""
    try:
        titles = svc.inspiration(channel_id)
        if not titles:
            raise IntelligenceError(
                "No outlier videos yet: refresh again later, or follow a channel with more videos"
            )
        request = IdeasRequest(
            niche=body.niche.strip() or "the same subject as these videos",
            language=body.language,
            format=body.format,  # type: ignore[arg-type]
            count=body.count,
            inspired_by=titles,
        )
        result, used = suggest_ideas(request)
    except IntelligenceError as err:
        raise _bad(err) from None
    except ScriptError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    return Ideas(ideas=result, provider=used)
