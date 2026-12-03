"""Batch & Autopilot: the queue of videos that make themselves."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from studio import autopilot, script_writer
from studio.autopilot import BatchRequest, JobView, view
from studio.storage import ExportFolderError

router = APIRouter(prefix="/api/queue", tags=["batch & autopilot"])


class QueueView(BaseModel):
    jobs: list[JobView]
    writers: list[str]  # AI script writers that are set up


def _job(job_id: int) -> autopilot.Job:
    job = autopilot.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="No such video in the queue")
    return job


def _bad(err: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(err))


@router.get("")
def queue() -> QueueView:
    listed = autopilot.jobs()
    if any(j.state == "queued" for j in listed):
        autopilot.ensure_worker()  # (in case the worker stopped: it is started again)
    return QueueView(
        jobs=[view(j) for j in listed],
        writers=[p.name for p in script_writer.providers()],
    )


@router.post("/batch", status_code=201)
def add(body: BatchRequest) -> list[JobView]:
    # Researched topics are queued one at a time from Competitor Intel (/api/handoff/autopilot),
    # which checks for duplicates. Here they would skip that check, so they are refused.
    if body.options.brief is not None or body.options.brief_sent is not None:
        raise HTTPException(
            status_code=400,
            detail=(
                "Researched topics can't be added here. Use 'Queue video' in Competitor Intel, "
                "which also stops the same topic being queued twice."
            ),
        )
    try:
        return [view(j) for j in autopilot.add_batch(body)]
    except (ValueError, ExportFolderError) as err:
        raise _bad(err) from None


@router.post("/{job_id}/approve")
def approve(job_id: int) -> JobView:
    _job(job_id)
    try:
        return view(autopilot.approve(job_id))
    except ValueError as err:
        raise _bad(err) from None


@router.post("/{job_id}/retry")
def retry(job_id: int) -> JobView:
    _job(job_id)
    try:
        return view(autopilot.retry(job_id))
    except ValueError as err:
        raise _bad(err) from None


@router.post("/{job_id}/cancel")
def cancel(job_id: int) -> JobView:
    _job(job_id)
    return view(autopilot.cancel(job_id))


@router.delete("/{job_id}")
def remove(job_id: int) -> QueueView:
    _job(job_id)
    try:
        autopilot.remove(job_id)
    except ValueError as err:
        raise HTTPException(status_code=409, detail=str(err)) from None
    return queue()


@router.post("/clear-finished")
def clear_finished() -> QueueView:
    autopilot.clear_finished()
    return queue()
