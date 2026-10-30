"""The AI Script Writer page: ideas, scripts, viral scores, and scripts → projects."""

import json

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from studio.api.projects import Store, _load
from studio.models import AspectRatio, Project
from studio.script_writer import (
    IdeaList,
    IdeasRequest,
    ScoreRequest,
    ScriptDraft,
    ScriptError,
    ScriptRequest,
    ViralScore,
    providers,
    score_script,
    suggest_ideas,
    write_script,
)
from studio.voiceover import set_script

router = APIRouter(prefix="/api/script", tags=["script writer"])


class WriterStatus(BaseModel):
    providers: list[str]  # set up, in the order they're tried


class Written(BaseModel):
    draft: ScriptDraft
    provider: str


class Ideas(BaseModel):
    ideas: IdeaList
    provider: str


class Scored(BaseModel):
    score: ViralScore
    provider: str


class ToProject(BaseModel):
    draft: ScriptDraft
    formats: list[AspectRatio] = Field(default_factory=lambda: ["9:16"], min_length=1)
    slug: str | None = Field(None, description="Put it in this project instead of a new one")


def _fail(err: ScriptError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(err))


@router.get("/status")
def status() -> WriterStatus:
    return WriterStatus(providers=[p.name for p in providers()])


# These call Claude / Gemini and can take a minute: FastAPI runs plain `def` endpoints
# in a worker thread, so the rest of the app keeps working meanwhile.


@router.post("/write")
def write(body: ScriptRequest) -> Written:
    try:
        draft, used = write_script(body)
    except ScriptError as err:
        raise _fail(err) from None
    return Written(draft=draft, provider=used)


@router.post("/ideas")
def ideas(body: IdeasRequest) -> Ideas:
    try:
        found, used = suggest_ideas(body)
    except ScriptError as err:
        raise _fail(err) from None
    return Ideas(ideas=found, provider=used)


@router.post("/score")
def score(body: ScoreRequest) -> Scored:
    try:
        result, used = score_script(body)
    except ScriptError as err:
        raise _fail(err) from None
    return Scored(score=result, provider=used)


@router.post("/to-project", status_code=201)
def to_project(body: ToProject, store: Store) -> Project:
    """A finished script becomes a project: one scene per script scene, each with its
    narration and picture prompt; title, description and tags are kept for publishing,
    the thumbnail text goes on the cover. Next step: make the voiceover."""
    draft = body.draft
    if body.slug:
        project = _load(store, body.slug)
    else:
        project = store.create(draft.title[:200] or "AI script", body.formats)
    slug = project.slug
    try:
        project = set_script(store, slug, "\n\n".join(s.narration.strip() for s in draft.scenes))
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
    for scene, written in zip(project.scenes, draft.scenes, strict=False):
        scene.image_prompt = written.image_prompt
    if not project.cover.text and draft.thumbnail_text:
        project.cover.text = draft.thumbnail_text.upper()
    store.save(project)
    meta = store.folder(slug) / "meta"
    meta.mkdir(exist_ok=True)
    publish = {
        "title": draft.title, "description": draft.description, "tags": draft.tags,
        "thumbnail_text": draft.thumbnail_text, "hook": draft.hook,
        "viral_score": draft.score.total,
    }  # fmt: skip
    (meta / "publish.json").write_text(json.dumps(publish, indent=1, ensure_ascii=False), "utf-8")
    return project
