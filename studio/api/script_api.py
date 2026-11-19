"""The AI Script Writer page: ideas, scripts, viral scores, and scripts → projects."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from studio.api.projects import Store, _load
from studio.models import AspectRatio, Project
from studio.script_project import draft_to_project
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
    if body.slug:
        _load(store, body.slug)
    try:
        return draft_to_project(store, body.draft, body.formats, body.slug)
    except ValueError as err:
        raise HTTPException(status_code=400, detail=str(err)) from None
