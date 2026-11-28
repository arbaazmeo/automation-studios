"""Competitor Intelligence: follow channels, see their outlier videos, get topic ideas."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from studio import competitors, youtube
from studio.api.projects import local_only
from studio.api.script_api import Ideas, _fail
from studio.script_writer import IdeasRequest, ScriptError, suggest_ideas

router = APIRouter(
    prefix="/api/competitors", tags=["competitors"], dependencies=[Depends(local_only)]
)


def _wrap(err: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(err))


class AddChannel(BaseModel):
    ref: str = Field(max_length=300, description="A channel link, @handle or channel id")


class IdeasFor(BaseModel):
    niche: str = Field("", max_length=300)
    language: str = Field("English", max_length=40)
    format: str = Field("short", pattern="^(short|long)$")
    count: int = Field(8, ge=3, le=15)


@router.get("")
def channels() -> dict:
    return {"connected": youtube.connected(), "channels": competitors.listing()}


@router.post("")
def add(body: AddChannel) -> dict:
    try:
        return competitors.add(body.ref)
    except (competitors.CompetitorError, youtube.YouTubeError) as err:
        raise _wrap(err) from None


@router.get("/{channel_id}")
def one(channel_id: str) -> dict:
    try:
        return competitors.detail(channel_id)
    except competitors.CompetitorError as err:
        raise HTTPException(status_code=404, detail=str(err)) from None


@router.post("/{channel_id}/refresh")
def refresh(channel_id: str) -> dict:
    try:
        return competitors.refresh(channel_id)
    except (competitors.CompetitorError, youtube.YouTubeError) as err:
        raise _wrap(err) from None


@router.delete("/{channel_id}")
def remove(channel_id: str) -> dict:
    try:
        competitors.remove(channel_id)
    except competitors.CompetitorError as err:
        raise HTTPException(status_code=404, detail=str(err)) from None
    return {"ok": True}


@router.post("/{channel_id}/ideas")
def ideas(channel_id: str, body: IdeasFor) -> Ideas:
    """Topic ideas that borrow the PATTERN of this channel's best videos (never their words)."""
    try:
        titles = competitors.inspiration(channel_id)
        if not titles:
            raise competitors.CompetitorError(
                "No outlier videos yet: refresh again later, or follow a channel with more videos"
            )
        niche = body.niche.strip() or "the same subject as these videos"
        request = IdeasRequest(
            niche=niche,
            language=body.language,
            format=body.format,  # type: ignore[arg-type]
            count=body.count,
            inspired_by=titles,
        )
        result, used = suggest_ideas(request)
    except competitors.CompetitorError as err:
        raise _wrap(err) from None
    except ScriptError as err:
        raise _fail(err) from None
    return Ideas(ideas=result, provider=used)
