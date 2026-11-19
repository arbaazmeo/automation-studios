"""Image Studio: the reference library, scene pictures, approving, "Make all" and ZIP."""

import tempfile
import zipfile
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from studio import image_studio as studio
from studio.api.projects import Store, _load
from studio.config import settings
from studio.image_studio import KIND, BulkStatus, ImageError, Reference
from studio.models import AspectRatio, ImageLook, Project

router = APIRouter(prefix="/api", tags=["image studio"])


class StudioStatus(BaseModel):
    ready: bool  # something can draw (Pollinations needs no key, so: always)
    services: list[str]  # tried in this order
    free_only: bool
    model: str
    seconds_per_picture: float | None = None  # when the first service is slow on purpose


class SceneCard(BaseModel):
    index: int
    start: float
    text: str
    image_prompt: str
    media: str | None
    candidates: list[str]


class StudioProject(BaseModel):
    look: ImageLook
    aspect: AspectRatio
    scenes: list[SceneCard]


class PromptChange(BaseModel):
    index: int
    prompt: str = Field(max_length=2000)


class GenerateRequest(BaseModel):
    index: int
    count: int = Field(1, ge=1, le=4)
    restyle: bool = False  # redraw the scene's current picture in the look


class ApproveRequest(BaseModel):
    index: int
    path: str


class BulkRequest(BaseModel):
    only_missing: bool = True


def _fail(err: ImageError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(err))


@router.get("/image-studio/status")
def status() -> StudioStatus:
    chain = studio.services()
    slow = chain and chain[0] == "Pollinations" and not settings.pollinations_api_key
    return StudioStatus(ready=bool(chain), services=chain, free_only=settings.free_only,
                        model=settings.image_model,
                        seconds_per_picture=studio.FREE_GAP if slow else None)  # fmt: skip


# ---------------------------------------------------------------- library


@router.get("/library/refs")
def refs() -> list[Reference]:
    return studio.load_refs()


@router.post("/library/refs", status_code=201)
def add_ref(
    file: Annotated[UploadFile, File()],
    kind: Annotated[KIND, Form()],
    name: Annotated[str, Form(max_length=80)] = "",
    notes: Annotated[str, Form(max_length=500)] = "",
) -> Reference:
    try:
        return studio.add_ref(
            kind, name, notes, file.file.read(), Path(file.filename or "x.png").suffix
        )
    except ImageError as err:
        raise _fail(err) from None


@router.delete("/library/refs/{ref_id}")
def delete_ref(ref_id: str) -> list[Reference]:
    try:
        studio.delete_ref(ref_id)
    except ImageError as err:
        raise HTTPException(status_code=404, detail=str(err)) from None
    return studio.load_refs()


@router.get("/library/files/{name}")
def ref_file(name: str) -> FileResponse:
    known = {r.file for r in studio.load_refs()}
    if name not in known:
        raise HTTPException(status_code=404, detail="Not found")
    return FileResponse(studio.library() / "refs" / name)


# ---------------------------------------------------------------- a project's pictures


@router.get("/projects/{slug}/image-studio")
def project_view(slug: str, store: Store, aspect: AspectRatio | None = None) -> StudioProject:
    project = _load(store, slug)
    folder = store.folder(slug)
    return StudioProject(
        look=project.image_look,
        aspect=aspect or project.formats[0],
        scenes=[
            SceneCard(
                index=i,
                start=s.start,
                text=s.text,
                image_prompt=s.image_prompt,
                media=s.media,
                candidates=studio.candidates(folder, i),
            )
            for i, s in enumerate(project.scenes)
        ],  # fmt: skip
    )


@router.put("/projects/{slug}/image-studio/look")
def set_look(slug: str, look: ImageLook, store: Store) -> Project:
    project = _load(store, slug)
    known = {r.id for r in studio.load_refs()}
    picked = [*look.subjects, look.scene, look.style]
    if any(ref and ref not in known for ref in picked):
        raise HTTPException(status_code=400, detail="Unknown reference picture")
    project.image_look = look
    store.save(project)
    return project


@router.put("/projects/{slug}/image-studio/prompt")
def set_prompt(slug: str, body: PromptChange, store: Store) -> Project:
    project = _load(store, slug)
    if not 0 <= body.index < len(project.scenes):
        raise HTTPException(status_code=404, detail="No such scene")
    project.scenes[body.index].image_prompt = body.prompt
    store.save(project)
    return project


# Drawing takes 10-30 s: plain `def` endpoints run in a worker thread meanwhile.


@router.post("/projects/{slug}/image-studio/generate")
def generate(
    slug: str, body: GenerateRequest, store: Store, aspect: AspectRatio | None = None
) -> dict:
    _load(store, slug)
    try:
        made = studio.generate(store, slug, body.index, body.count, body.restyle, aspect)
    except ImageError as err:
        raise _fail(err) from None
    return {"made": made, "candidates": studio.candidates(store.folder(slug), body.index)}


@router.post("/projects/{slug}/image-studio/approve")
def approve(slug: str, body: ApproveRequest, store: Store) -> Project:
    _load(store, slug)
    try:
        return studio.approve(store, slug, body.index, body.path)
    except ImageError as err:
        raise _fail(err) from None


@router.post("/projects/{slug}/image-studio/bulk", status_code=202)
def bulk(slug: str, body: BulkRequest, store: Store) -> BulkStatus:
    _load(store, slug)
    try:
        return studio.start_bulk(store, slug, body.only_missing)
    except ImageError as err:
        raise HTTPException(status_code=409, detail=str(err)) from None


@router.get("/projects/{slug}/image-studio/bulk")
def bulk_status(slug: str, store: Store) -> BulkStatus:
    _load(store, slug)
    return studio.bulk_status(slug)


@router.post("/projects/{slug}/image-studio/bulk/cancel")
def cancel(slug: str, store: Store) -> BulkStatus:
    _load(store, slug)
    return studio.cancel_bulk(slug)


# ---------------------------------------------------------------- by hand (Whisk…)


class PromptSheet(BaseModel):
    text: str  # every prompt, in voiceover order, with the look and the instructions
    prompts: list[str]  # the same, one per scene


@router.get("/projects/{slug}/image-studio/prompts")
def prompt_sheet(slug: str, store: Store) -> PromptSheet:
    project = _load(store, slug)
    return PromptSheet(
        text=studio.prompt_sheet(project),
        prompts=[studio.full_prompt(project, i) for i in range(len(project.scenes))],
    )


class PromptList(BaseModel):
    text: str = Field(max_length=200_000)
    first: int = Field(0, ge=0, description="Scene (0 = the first) the first prompt goes on")


@router.put("/projects/{slug}/image-studio/prompts")
def apply_prompts(slug: str, body: PromptList, store: Store) -> studio.PromptsApplied:
    """Prompts pasted from another chat, put on the scenes in order."""
    _load(store, slug)
    try:
        return studio.apply_prompt_list(store, slug, body.text, body.first)
    except ImageError as err:
        raise _fail(err) from None


@router.post("/projects/{slug}/image-studio/import")
def import_pictures(
    slug: str,
    store: Store,
    files: Annotated[list[UploadFile], File()],
    first: Annotated[int, Form(ge=0)] = 0,
) -> dict:
    """Pictures made elsewhere (Whisk…), in the order sent, onto scene `first`, `first + 1`…"""
    _load(store, slug)
    pictures = []
    for file in files:
        data = file.file.read(studio.MAX_PICTURE + 1)
        pictures.append((Path(file.filename or "picture.png").name, data))
    try:
        done = studio.import_pictures(store, slug, pictures, first)
    except ImageError as err:
        raise _fail(err) from None
    return {"scenes": done}


@router.post("/projects/{slug}/image-studio/match-prompts")
def match_prompts(slug: str, store: Store) -> dict:
    """The AI writer rewrites every picture prompt to follow the voice, consistently."""
    _load(store, slug)
    try:
        project, used = studio.match_prompts(store, slug)
    except ImageError as err:
        raise _fail(err) from None
    return {"prompts": [s.image_prompt for s in project.scenes], "provider": used}


@router.get("/projects/{slug}/image-studio/zip")
def download_zip(slug: str, store: Store) -> FileResponse:
    """Every scene's picture, named scene-001.png, scene-002.jpg..., in one ZIP."""
    project = _load(store, slug)
    folder = store.folder(slug)
    pictures = [
        (i, folder / s.media) for i, s in enumerate(project.scenes)
        if s.media and (folder / s.media).is_file()
    ]  # fmt: skip
    if not pictures:
        raise HTTPException(status_code=400, detail="No scene has a picture yet")
    out = Path(tempfile.gettempdir()) / f"{slug}-pictures.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:  # pictures are already compressed
        for i, path in pictures:
            z.write(path, f"scene-{i + 1:03d}{path.suffix}")
    return FileResponse(out, filename=f"{slug}-pictures.zip", media_type="application/zip")
