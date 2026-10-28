"""API endpoints for music and sound effects."""

import shutil
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, Field

from studio.api.projects import Store, _load, _save_uploads
from studio.config import settings
from studio.media import MediaError, probe_duration
from studio.mixing import credits_text
from studio.models import AudioClip, Project
from studio.music_library import LibraryError, Track, archive_file_url, download, search
from studio.sound_library import SOUNDS, SOUNDS_BY_ID, Sound, UnknownSound, copy_into, sound_file

router = APIRouter(tags=["audio"])

Kind = Literal["music", "sfx"]
AUDIO_TYPES = {".mp3", ".wav", ".m4a", ".ogg", ".aac", ".flac"}


class LibraryAdd(BaseModel):
    url: str
    title: str
    kind: Kind = "music"
    credit: str | None = None
    start: float = Field(0.0, ge=0)


class BuiltinAdd(BaseModel):
    id: str = Field(description="A built-in sound, see /api/sounds")
    start: float = Field(0.0, ge=0)


class ClipChanges(BaseModel):
    start: float | None = Field(None, ge=0)
    offset: float | None = Field(None, ge=0)
    duration: float | None = Field(None, ge=0, description="0 = play to the end")
    volume: float | None = Field(None, ge=0, le=2)
    fade_in: float | None = Field(None, ge=0, le=30)
    fade_out: float | None = Field(None, ge=0, le=30)
    loop: bool | None = None
    duck: bool | None = None
    name: str | None = None


class MixChanges(BaseModel):
    voice_volume: float = Field(ge=0, le=2)


def _defaults(kind: Kind) -> dict:
    # Music: quiet, looping, ducks under the voice. Sound FX: louder, plays once.
    if kind == "sfx":
        return {"volume": 0.9, "loop": False, "duck": False, "fade_in": 0.0, "fade_out": 0.2}
    return {}


def _add(store, project: Project, path, kind: Kind, name: str, credit, start: float) -> Project:
    try:
        probe_duration(path)  # make sure it really is audio
    except MediaError:
        path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail=f"'{name}' isn't an audio file") from None
    clip = AudioClip(
        kind=kind,
        name=name,
        path=path.relative_to(store.folder(project.slug)).as_posix(),
        credit=credit,
        start=start,
        **_defaults(kind),
    )
    project.audio_clips.append(clip)
    store.save(project)
    return project


@router.get("/api/sounds")
def builtin_sounds(kind: Kind | None = None) -> list[Sound]:
    """Music beds and sound effects that come with the app (no internet, no credit needed)."""
    return [s for s in SOUNDS if kind is None or s.kind == kind]


def _sound_path(sound_id: str):
    try:
        return sound_file(sound_id, settings.cache_dir)
    except UnknownSound:
        raise HTTPException(status_code=404, detail=f"Unknown sound '{sound_id}'") from None
    except MediaError as err:
        raise HTTPException(status_code=500, detail=str(err)) from None


@router.get("/api/sounds/{sound_id}/audio")
def builtin_sound_audio(sound_id: str) -> FileResponse:
    """Listen to a built-in sound (made the first time, then reused)."""
    return FileResponse(_sound_path(sound_id), media_type="audio/mpeg")


@router.post("/api/projects/{slug}/audio-clips/builtin")
def add_builtin(slug: str, body: BuiltinAdd, store: Store) -> Project:
    project = _load(store, slug)
    _sound_path(body.id)  # 404 / 500 with a clear message
    sound = SOUNDS_BY_ID[body.id]
    path = copy_into(body.id, settings.cache_dir, store.folder(slug) / "audio" / sound.kind)
    return _add(store, project, path, sound.kind, sound.name, None, body.start)


@router.get("/api/music/search")
def music_search(q: str = "", kind: Kind = "music") -> list[Track]:
    """Free tracks you may use in monetised videos (CC0 / CC BY / CC BY-SA)."""
    try:
        return search(q, kind)
    except LibraryError as err:
        raise HTTPException(status_code=502, detail=str(err)) from None


@router.get("/api/music/archive/{identifier}")
def archive_track(identifier: str) -> RedirectResponse:
    """Send the browser to an Internet Archive item's MP3 (used for listening)."""
    try:
        return RedirectResponse(archive_file_url(identifier))
    except LibraryError as err:
        raise HTTPException(status_code=404, detail=str(err)) from None


@router.post("/api/projects/{slug}/audio-clips/library")
def add_from_library(slug: str, body: LibraryAdd, store: Store) -> Project:
    project = _load(store, slug)
    try:
        path = download(body.url, store.folder(slug) / "audio" / body.kind, body.title)
    except LibraryError as err:
        raise HTTPException(status_code=502, detail=str(err)) from None
    return _add(store, project, path, body.kind, body.title, body.credit, body.start)


@router.post("/api/projects/{slug}/audio-clips/upload")
def upload_audio(
    slug: str,
    store: Store,
    file: Annotated[UploadFile, File(description="MP3/WAV/M4A...")],
    kind: Annotated[Kind, Form()] = "music",
    start: Annotated[float, Form()] = 0.0,
) -> Project:
    project = _load(store, slug)
    temp = _save_uploads(store, slug, [file])
    try:
        source = next(temp.iterdir())
        if source.suffix.lower() not in AUDIO_TYPES:
            raise HTTPException(status_code=400, detail=f"Not an audio file: {source.name}")
        target_dir = store.folder(slug) / "audio" / kind
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / source.name
        n = 2
        while target.exists():
            target = target_dir / f"{source.stem}-{n}{source.suffix}"
            n += 1
        shutil.move(str(source), target)
    finally:
        shutil.rmtree(temp.parent, ignore_errors=True)
    return _add(store, project, target, kind, target.stem, None, start)


@router.patch("/api/projects/{slug}/audio-clips/{clip_id}")
def change_clip(slug: str, clip_id: str, body: ClipChanges, store: Store) -> Project:
    project = _load(store, slug)
    clip = next((c for c in project.audio_clips if c.id == clip_id), None)
    if clip is None:
        raise HTTPException(status_code=404, detail="Sound not found")
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    if "duration" in body.model_fields_set and not body.duration:
        changes["duration"] = None  # empty or 0 means "play to the end"
    index = project.audio_clips.index(clip)
    project.audio_clips[index] = AudioClip.model_validate({**clip.model_dump(), **changes})
    store.save(project)
    return project


@router.delete("/api/projects/{slug}/audio-clips/{clip_id}")
def remove_clip(slug: str, clip_id: str, store: Store) -> Project:
    project = _load(store, slug)
    before = len(project.audio_clips)
    project.audio_clips = [c for c in project.audio_clips if c.id != clip_id]
    if len(project.audio_clips) == before:
        raise HTTPException(status_code=404, detail="Sound not found")
    store.save(project)
    return project


@router.patch("/api/projects/{slug}/mix")
def change_mix(slug: str, body: MixChanges, store: Store) -> Project:
    project = _load(store, slug)
    project.voice_volume = body.voice_volume
    store.save(project)
    return project


@router.get("/api/projects/{slug}/credits")
def get_credits(slug: str, store: Store) -> dict:
    """Text to paste into the video description for music that needs credit."""
    return {"text": credits_text(_load(store, slug))}
