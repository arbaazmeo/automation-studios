"""Publishing: connect YouTube, edit the title/description/tags, upload."""

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from studio import publish, youtube
from studio.api.projects import Store, _load, _render_file, local_only
from studio.config import settings
from studio.publish import PublishMeta

router = APIRouter(prefix="/api/publish", tags=["publishing"], dependencies=[Depends(local_only)])


def redirect_uri() -> str:
    return f"http://127.0.0.1:{settings.port}/api/publish/oauth/callback"


class Connection(BaseModel):
    configured: bool
    connected: bool
    redirect_uri: str
    channel: str | None = None
    problem: str | None = None


@router.get("/status")
def connection() -> Connection:
    info = Connection(
        configured=youtube.configured(), connected=youtube.connected(), redirect_uri=redirect_uri()
    )
    if info.connected:
        try:
            info.channel = youtube.channel()["title"]
        except youtube.YouTubeError as err:
            info.problem = str(err)
            info.connected = youtube.connected()  # (an ended connection is forgotten by now)
    return info


@router.post("/connect")
def connect() -> dict:
    try:
        return {"url": youtube.auth_url(redirect_uri())}
    except youtube.YouTubeError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None


_PAGE = (
    '<!doctype html><meta charset="utf-8"><title>Automation Studios</title>'
    '<body style="font:16px system-ui;background:#05070b;color:#e2e8f0;display:grid;'
    'place-items:center;height:100vh;margin:0"><div style="max-width:30rem;text-align:center">'
    '<h1 style="font-size:1.4rem">{title}</h1><p style="color:#94a0b3">{text}</p></div>'
)


@router.get("/oauth/callback", response_class=HTMLResponse)
def callback(code: str = "", state: str = "", error: str = "") -> HTMLResponse:
    """Google sends your browser here after you said yes (or no)."""
    if error or not code:
        text = (
            "Google said no"
            if error == "access_denied"
            else f"Google answered: {error or 'no code'}"
        )
        return HTMLResponse(_PAGE.format(title="Not connected", text=text), status_code=400)
    try:
        youtube.finish(code, state)
    except youtube.YouTubeError as err:
        return HTMLResponse(_PAGE.format(title="Not connected", text=str(err)), status_code=400)
    return HTMLResponse(
        _PAGE.format(
            title="✓ YouTube is connected",
            text="You can close this tab and go back to Automation Studios.",
        )
    )


@router.post("/disconnect")
def disconnect() -> Connection:
    youtube.disconnect()
    return connection()


# ---------------------------------------------------------------- one project


class Prepared(BaseModel):
    meta: PublishMeta
    categories: dict[str, str]
    history: list[dict]


@router.get("/{slug}")
def get_meta(slug: str, store: Store) -> Prepared:
    project = _load(store, slug)
    folder = store.folder(slug)
    return Prepared(
        meta=publish.load(folder, project),
        categories=publish.CATEGORIES,
        history=publish.history(folder),
    )


@router.put("/{slug}")
def put_meta(slug: str, body: PublishMeta, store: Store) -> PublishMeta:
    _load(store, slug)
    body.tags = publish.tidy_tags(body.tags)
    publish.save(store.folder(slug), body)
    return body


class Check(BaseModel):
    meta: PublishMeta
    video: str = ""


class Checked(BaseModel):
    description: str  # what will really be sent (credits and #Shorts added)
    problems: list[str]
    video: publish.VideoInfo


@router.post("/{slug}/check")
def check(slug: str, body: Check, store: Store) -> Checked:
    project = _load(store, slug)
    info = publish.VideoInfo()
    if body.video:
        info = publish.probe(_render_file(store, slug, body.video))
    description = publish.final_description(project, body.meta, info)
    return Checked(
        description=description, problems=publish.problems(body.meta, description), video=info
    )


@router.post("/{slug}/upload", status_code=202)
def upload(slug: str, body: Check, store: Store) -> publish.UploadStatus:
    project = _load(store, slug)
    if not body.video:
        raise HTTPException(status_code=400, detail="Choose the video to upload")
    video = _render_file(store, slug, body.video)
    body.meta.tags = publish.tidy_tags(body.meta.tags)
    try:
        status = publish.start(project, store.folder(slug), video, body.meta)
    except (ValueError, youtube.YouTubeError) as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    publish.save(store.folder(slug), body.meta)
    return status


@router.get("/{slug}/upload")
def upload_status(slug: str, store: Store) -> publish.UploadStatus:
    _load(store, slug)
    return publish.status(slug)


@router.post("/{slug}/upload/cancel")
def upload_cancel(slug: str, store: Store) -> publish.UploadStatus:
    _load(store, slug)
    return publish.cancel(slug)
