"""Run renders in the background so the page stays responsive and can show progress.

This is a deliberately small version of a job queue: renders run one at a time
(rendering already uses the whole CPU), and their status lives in memory. Phase 4
replaces it with a proper queue stored in SQLite.
"""

import threading
import time
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel

from studio.models import AspectRatio
from studio.projects import ProjectStore
from studio.render import Quality, render_project

State = Literal["idle", "queued", "running", "done", "error"]


class RenderStatus(BaseModel):
    state: State = "idle"
    aspect: AspectRatio | None = None
    quality: Quality | None = None
    done: int = 0
    total: int = 0
    output: str | None = None  # path inside the project folder, when done
    error: str | None = None
    seconds: float = 0.0  # how long it took / has taken so far
    finished_at: datetime | None = None


_statuses: dict[str, RenderStatus] = {}
_lock = threading.Lock()
_one_at_a_time = threading.Semaphore(1)


def get_status(slug: str) -> RenderStatus:
    with _lock:
        return _statuses.get(slug, RenderStatus()).model_copy()


def start_render(
    store: ProjectStore, slug: str, aspect: AspectRatio, quality: Quality
) -> RenderStatus:
    """Start rendering in a background thread. Raises RuntimeError if already busy."""
    with _lock:
        current = _statuses.get(slug)
        if current and current.state in ("queued", "running"):
            raise RuntimeError("This project is already rendering")
        _statuses[slug] = RenderStatus(state="queued", aspect=aspect, quality=quality)

    thread = threading.Thread(
        target=_run, args=(store, slug, aspect, quality), daemon=True, name=f"render-{slug}"
    )
    thread.start()
    return get_status(slug)


def _update(slug: str, **changes) -> None:
    with _lock:
        _statuses[slug] = _statuses[slug].model_copy(update=changes)


def _run(store: ProjectStore, slug: str, aspect: AspectRatio, quality: Quality) -> None:
    with _one_at_a_time:  # wait for any other project's render to finish
        began = time.monotonic()
        _update(slug, state="running")

        def progress(done: int, total: int) -> None:
            _update(slug, done=done, total=total, seconds=round(time.monotonic() - began, 1))

        try:
            project = store.load(slug)
            folder = store.folder(slug)
            output = render_project(project, folder, aspect, quality, on_progress=progress)
            _update(
                slug,
                state="done",
                output=output.relative_to(folder).as_posix(),
                seconds=round(time.monotonic() - began, 1),
                finished_at=datetime.now(UTC),
            )
        except Exception as err:  # show any failure on the page instead of losing it
            _update(slug, state="error", error=str(err), finished_at=datetime.now(UTC))
