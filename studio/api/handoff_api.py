"""The handoff: a researched topic (TopicBrief) goes to the Script Writer or to Autopilot.

This module knows the shared contract and the production side only. It never imports the
Intelligence engine; the Competitor Intel page is what carries the brief here."""

import threading

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from studio import autopilot
from studio.api.projects import local_only
from studio.autopilot import BatchRequest, JobIn, JobOptions, JobView, view
from studio.contracts import FitError, TopicBrief, to_writer_fields
from studio.storage import ExportFolderError

router = APIRouter(prefix="/api/handoff", tags=["handoff"], dependencies=[Depends(local_only)])

# One at a time through "look for the same topic, then queue it", so two quick requests
# (a double click, a retry) can never both decide "not queued yet".
_QUEUE_LOCK = threading.Lock()


class ToScriptWriter(BaseModel):
    brief: TopicBrief


class ScriptWriterFields(BaseModel):
    brief_id: str
    brief_title: str
    fields: dict
    placed: list[str]
    warnings: list[str]


class ToAutopilot(BaseModel):
    brief: TopicBrief
    again: bool = False  # True: queue it again on purpose, even though it's already there


class Queued(BaseModel):
    job: JobView
    created: bool  # False: this topic was already in the queue (the same job is returned)


def _fits(brief: TopicBrief):
    try:
        return to_writer_fields(brief)
    except FitError as err:
        raise HTTPException(status_code=422, detail=str(err)) from None


@router.post("/script-writer")
def script_writer_fields(body: ToScriptWriter) -> ScriptWriterFields:
    """Check a brief and say exactly what would go into which Script Writer box."""
    mapped = _fits(body.brief)
    return ScriptWriterFields(
        brief_id=body.brief.id,
        brief_title=body.brief.title,
        fields=mapped.as_form(),
        placed=mapped.placed,
        warnings=mapped.warnings,
    )


@router.post("/autopilot", status_code=200)
def queue_brief(body: ToAutopilot) -> Queued:
    """Queue one video for this topic. Asking again for the same topic returns the same job."""
    brief = body.brief
    mapped = _fits(brief)
    options = JobOptions(
        kind=brief.format,
        language=mapped.language,
        seconds=mapped.seconds or JobOptions().seconds,
        tone=mapped.tone or JobOptions().tone,
        brief=brief,
    )
    with _QUEUE_LOCK:
        if not body.again:
            for job in autopilot.jobs():
                if job.options.brief and job.options.brief.fingerprint == brief.fingerprint:
                    return Queued(job=view(job), created=False)
        try:
            made = autopilot.add_batch(
                BatchRequest(items=[JobIn(topic=mapped.topic)], options=options)
            )
        except (ValueError, ExportFolderError) as err:
            raise HTTPException(status_code=400, detail=str(err)) from None
    return Queued(job=view(made[0]), created=True)
