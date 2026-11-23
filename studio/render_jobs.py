"""Run renders in the background so the page stays responsive and can show progress.

This is a deliberately small version of a job queue: renders run one at a time
(rendering already uses the whole CPU), and their status lives in memory. Phase 4
replaces it with a proper queue stored in SQLite.
"""

import json
import logging
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from studio.cancel import Cancelled, CancelToken
from studio.export import ExportSettings, run_export
from studio.models import AspectRatio
from studio.projects import ProjectStore
from studio.render import Quality, render_project
from studio.storage import free_space, is_disk_full, nice_size

log = logging.getLogger("studio")
State = Literal["idle", "queued", "running", "done", "error", "cancelled"]


class RenderStatus(BaseModel):
    state: State = "idle"
    aspect: AspectRatio | None = None
    quality: Quality | None = None
    done: int = 0
    total: int = 0
    output: str | None = None  # path inside the project folder (or the full path), when done
    output_full: str | None = None  # where the video is on the computer
    folder: str | None = None  # the folder it is saved in
    error: str | None = None
    error_kind: Literal["disk_full", "other"] | None = None
    free_bytes: int | None = None  # with disk_full: what's left on that drive
    outputs: dict[str, str] = {}  # export: {"video" | "audio" | "gif" | "captions": full path}
    seconds: float = 0.0  # how long it took / has taken so far
    finished_at: datetime | None = None


_statuses: dict[str, RenderStatus] = {}
_lock = threading.Lock()
_one_at_a_time = threading.Semaphore(1)
RENDER_LOCK = _one_at_a_time  # (the autopilot waits for its turn on the same lock)


_tokens: dict[str, CancelToken] = {}  # how to stop each project's running job


def cancel_job(slug: str) -> RenderStatus:
    """Stop the project's render / export (FFmpeg is stopped at once)."""
    with _lock:
        token = _tokens.get(slug)
        current = _statuses.get(slug)
        busy = current and current.state in ("queued", "running")
    if token and busy:
        token.cancel()
        if current.state == "queued":  # it never started: it ends right away
            _update(slug, state="cancelled", error=str(Cancelled()), finished_at=datetime.now(UTC))
    return get_status(slug)


def _starting(slug: str) -> CancelToken:
    """A new job for `slug` (called with _lock held)."""
    _tokens[slug] = token = CancelToken()
    return token


def get_status(slug: str) -> RenderStatus:
    with _lock:
        return _statuses.get(slug, RenderStatus()).model_copy()


def start_render(
    store: ProjectStore,
    slug: str,
    aspect: AspectRatio,
    quality: Quality,
    output: Path | None = None,
) -> RenderStatus:
    """Start rendering in a background thread. Raises RuntimeError if already busy.

    `output` is the full path of the video (the export folder the user chose);
    without it the video goes to the project's renders folder.
    """
    with _lock:
        current = _statuses.get(slug)
        if current and current.state in ("queued", "running"):
            raise RuntimeError("This project is already rendering")
        token = _starting(slug)
        _statuses[slug] = RenderStatus(
            state="queued", aspect=aspect, quality=quality,
            folder=str(output.parent) if output else None,
        )  # fmt: skip

    thread = threading.Thread(
        target=_run,
        args=(store, slug, aspect, quality, output, token),
        daemon=True,
        name=f"render-{slug}",
    )
    thread.start()
    return get_status(slug)


def _update(slug: str, **changes) -> None:
    with _lock:
        _statuses[slug] = _statuses[slug].model_copy(update=changes)


EXPORTS_FILE = "meta/exports.json"


def recorded_exports(folder: Path) -> list[Path]:
    """Videos this project saved outside its own folder (newest first, existing only)."""
    try:
        paths = json.loads((folder / EXPORTS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [Path(p) for p in paths if isinstance(p, str) and Path(p).is_file()]


def forget_export(folder: Path, path: Path) -> None:
    if not (folder / EXPORTS_FILE).is_file():
        return
    keep = [str(p) for p in recorded_exports(folder) if p != path]
    (folder / EXPORTS_FILE).write_text(json.dumps(keep, indent=1), encoding="utf-8")


def remember_export(folder: Path, output: Path) -> None:
    if output.resolve().is_relative_to(folder.resolve()):
        return  # inside the project: listed anyway
    keep = [str(output)] + [str(p) for p in recorded_exports(folder) if p != output]
    (folder / "meta").mkdir(exist_ok=True)
    (folder / EXPORTS_FILE).write_text(json.dumps(keep[:50], indent=1), encoding="utf-8")


def _run(
    store: ProjectStore, slug: str, aspect: AspectRatio, quality: Quality, target: Path | None,
    token: CancelToken,
) -> None:  # fmt: skip
    with _one_at_a_time:  # wait for any other project's render to finish
        if token.cancelled:
            return
        began = time.monotonic()
        _update(slug, state="running")

        def progress(done: int, total: int) -> None:
            _update(slug, done=done, total=total, seconds=round(time.monotonic() - began, 1))

        try:
            project = store.load(slug)
            folder = store.folder(slug)
            output = render_project(
                project, folder, aspect, quality, on_progress=progress, output=target,
                cancel=token,
            )  # fmt: skip
            remember_export(folder, output)
            inside = output.resolve().is_relative_to(folder.resolve())
            _update(
                slug,
                state="done",
                output=output.resolve().relative_to(folder.resolve()).as_posix()
                if inside
                else str(output),
                output_full=str(output.resolve()),
                folder=str(output.resolve().parent),
                seconds=round(time.monotonic() - began, 1),
                finished_at=datetime.now(UTC),
            )
        except Exception as err:  # show any failure on the page instead of losing it
            _failed(slug, err, target.parent if target else store.folder(slug) / "renders")


def _failed(slug: str, err: Exception, where: Path) -> None:
    if not isinstance(err, Cancelled):
        log.error("Render/export of %s failed: %s", slug, err)
    if isinstance(err, Cancelled):
        _update(slug, state="cancelled", error=str(err), finished_at=datetime.now(UTC))
    elif is_disk_full(err):
        free = free_space(where)
        _update(
            slug, state="error", error_kind="disk_full", free_bytes=free,
            error=f"The drive of {where} is full ({nice_size(free)} free), so the "
            "video could not be saved. Nothing half-finished was kept.",
            finished_at=datetime.now(UTC),
        )  # fmt: skip
    else:
        _update(
            slug, state="error", error_kind="other", error=str(err),
            finished_at=datetime.now(UTC),
        )  # fmt: skip


def start_export(
    store: ProjectStore, slug: str, settings: ExportSettings, folder: Path
) -> RenderStatus:
    """Export in the background (the export window): every ticked file into `folder`."""
    with _lock:
        current = _statuses.get(slug)
        if current and current.state in ("queued", "running"):
            raise RuntimeError("This project is already rendering")
        token = _starting(slug)
        _statuses[slug] = RenderStatus(state="queued", aspect=settings.aspect, folder=str(folder))
    thread = threading.Thread(
        target=_run_export,
        args=(store, slug, settings, folder, token),
        daemon=True,
        name=f"export-{slug}",
    )
    thread.start()
    return get_status(slug)


def _run_export(
    store: ProjectStore, slug: str, settings: ExportSettings, target: Path, token: CancelToken
) -> None:
    with _one_at_a_time:
        if token.cancelled:
            return
        began = time.monotonic()
        _update(slug, state="running")

        def progress(done: int, total: int) -> None:
            _update(slug, done=done, total=total, seconds=round(time.monotonic() - began, 1))

        try:
            folder = store.folder(slug)
            made = run_export(
                store.load(slug), folder, settings, target, on_progress=progress, cancel=token
            )
            main = made.get("video") or next(iter(made.values()))
            if "video" in made:
                remember_export(folder, made["video"])
            _update(
                slug, state="done", output=str(main.resolve()), output_full=str(main.resolve()),
                folder=str(target), outputs={k: str(v.resolve()) for k, v in made.items()},
                seconds=round(time.monotonic() - began, 1), finished_at=datetime.now(UTC),
            )  # fmt: skip
        except Exception as err:  # show any failure on the page instead of losing it
            _failed(slug, err, target)
