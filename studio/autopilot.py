"""Phase 13: Batch & Autopilot. A queue of videos that make themselves.

Each job is one video, made in steps:

    script → voice → pictures → captions → music → render

Jobs are kept in a small SQLite file (queue.db), so the list survives closing the app
and crashes: a job that was running goes back to "queued" and carries on from the
step it was in (finished steps are never repeated). One job runs at a time (rendering
uses the whole processor, and the free picture services allow one picture at a time
anyway). A job can pause for your OK after the script or after the pictures
("checkpoints") and the queue moves on to the next job meanwhile.

The steps reuse the same code as the manual screens: the AI Script Writer, the voice
engine, the Image Studio, captions, the free music library and the renderer.
"""

import asyncio
import json
import logging
import sqlite3
import threading
import time
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from studio import image_studio, render_jobs, script_writer
from studio.cancel import Cancelled, CancelToken
from studio.captions import generate_words
from studio.config import settings
from studio.contracts import TopicBrief, research_text
from studio.effects import TEMPLATES
from studio.media import MediaError
from studio.models import AspectRatio, AudioClip
from studio.music_library import LibraryError, download, search
from studio.projects import ProjectNotFound, ProjectStore
from studio.render import render_project
from studio.rules import house_rules
from studio.script_project import draft_to_project
from studio.storage import check_folder, clean_file_name, free_space, is_disk_full, nice_size
from studio.voice_catalog import all_voices, detect_language, suggest_voices
from studio.voiceover import generate_voiceover, set_script

log = logging.getLogger("studio")
STEPS = ("script", "voice", "pictures", "captions", "music", "render")
LABELS = {
    "script": "Script", "voice": "Voice", "pictures": "Pictures",
    "captions": "Captions", "music": "Music", "render": "Video",
}  # fmt: skip
State = Literal["queued", "running", "waiting", "done", "error", "cancelled"]
Checkpoint = Literal["script", "pictures"]
MAX_BATCH = 100


class AutopilotError(Exception):
    """A step failed in a way worth telling the user about."""


# ---------------------------------------------------------------- what you give


class BriefSent(BaseModel):
    """Proof that a researched topic reached the AI writer: which one and how long, never what."""

    brief_id: str
    characters: int


class JobOptions(BaseModel):
    kind: Literal["short", "long"] = "short"
    seconds: int = Field(60, ge=15, le=900, description="About how long the video is")
    language: str = Field("English", max_length=40)
    tone: str = Field("engaging", max_length=80)
    notes: str = Field("", max_length=2000, description="Anything else the writer should know")
    instructions: str | None = Field(
        None, max_length=4000, description="Rules for these videos; None = your house rules"
    )
    formats: list[AspectRatio] = Field(default_factory=lambda: ["9:16"], min_length=1)
    voice: str | None = Field(None, description="None: the best voice for the language")
    template: str | None = Field(None, description="A theme from the Style tab")
    image_style: str = Field("", max_length=1000, description="The art style, in words")
    captions: bool = True
    music: str = Field("", max_length=120, description="Search words for free music; '' = none")
    review: list[Checkpoint] = Field(
        default_factory=lambda: ["pictures"], description="Pause for your OK"
    )
    export_folder: str | None = Field(None, description="Where to save the videos")
    brief: TopicBrief | None = Field(
        None, description="A researched topic from Competitor Intel (None for ordinary videos)"
    )
    brief_sent: BriefSent | None = Field(
        None, description="Set by the server when the research really went to the AI writer"
    )


class JobIn(BaseModel):
    """One video: a topic for the AI to write about, or a script you already have."""

    topic: str = Field("", max_length=500)
    script: str = Field("", max_length=60_000)
    title: str = Field("", max_length=200)


class BatchRequest(BaseModel):
    items: list[JobIn] = Field(min_length=1, max_length=MAX_BATCH)
    options: JobOptions = Field(default_factory=JobOptions)


class Job(BaseModel):
    id: int
    title: str
    topic: str = ""
    kind: Literal["topic", "script"] = "topic"
    script: str = Field("", exclude=True)
    options: JobOptions
    state: State = "queued"
    step: str | None = None
    steps_done: list[str] = []
    approved: list[str] = []
    slug: str | None = None
    detail: str = ""
    fraction: float = 0.0
    error: str | None = None
    warnings: list[str] = []
    outputs: list[str] = []
    created_at: str = ""
    updated_at: str = ""

    def overall(self) -> float:
        """How far along, 0 to 1 (finished steps plus part of the current one)."""
        if self.state == "done":
            return 1.0
        return min(0.99, (len(self.steps_done) + self.fraction) / len(STEPS))


class JobView(Job):
    """What the page gets: a job plus its overall progress (0 to 1)."""

    progress: float = 0.0
    steps: list[dict] = []


def view(job: Job) -> JobView:
    steps = []
    for name in STEPS:
        if name in job.steps_done:
            status = "done"
        elif name == job.step and job.state == "running":
            status = "running"
        elif name == job.step and job.state == "waiting":
            status = "waiting"
        elif name == job.step and job.state in ("error", "cancelled"):
            status = "error" if job.state == "error" else "stopped"
        else:
            status = "todo"
        steps.append({"id": name, "label": LABELS[name], "status": status})
    return JobView(**job.model_dump(), progress=job.overall(), steps=steps)


# ---------------------------------------------------------------- the list (SQLite)

_lock = threading.RLock()
_JSON = {"options", "steps_done", "approved", "warnings", "outputs"}
_SCHEMA = """CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, topic TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'topic',
    script TEXT NOT NULL DEFAULT '', options TEXT NOT NULL,
    state TEXT NOT NULL DEFAULT 'queued', step TEXT, steps_done TEXT NOT NULL DEFAULT '[]',
    approved TEXT NOT NULL DEFAULT '[]', slug TEXT, detail TEXT NOT NULL DEFAULT '',
    fraction REAL NOT NULL DEFAULT 0, error TEXT, warnings TEXT NOT NULL DEFAULT '[]',
    outputs TEXT NOT NULL DEFAULT '[]', created_at TEXT NOT NULL, updated_at TEXT NOT NULL
)"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    path = Path(settings.queue_db)
    if path.parent != Path():
        path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute(_SCHEMA)
    return db


def _run(sql: str, args: tuple = ()) -> list[sqlite3.Row]:
    with _lock, closing(_connect()) as db:
        rows = db.execute(sql, args).fetchall()
        db.commit()
        return rows


def _insert(sql: str, args: tuple) -> int:
    with _lock, closing(_connect()) as db:
        cursor = db.execute(sql, args)
        db.commit()
        return cursor.lastrowid


def _job(row: sqlite3.Row) -> Job:
    data = dict(row)
    for key in _JSON:
        data[key] = json.loads(data[key])
    return Job(**data)


def get(job_id: int) -> Job | None:
    rows = _run("SELECT * FROM jobs WHERE id = ?", (job_id,))
    return _job(rows[0]) if rows else None


def jobs() -> list[Job]:
    return [_job(r) for r in _run("SELECT * FROM jobs ORDER BY id")]


def _set(job_id: int, **fields) -> None:
    fields["updated_at"] = _now()
    values = [json.dumps(v if k != "options" else v.model_dump()) if k in _JSON else v
              for k, v in fields.items()]  # fmt: skip
    marks = ", ".join(f"{k} = ?" for k in fields)
    _run(f"UPDATE jobs SET {marks} WHERE id = ?", (*values, job_id))


def add_batch(request: BatchRequest) -> list[Job]:
    """Put videos in the queue. Raises ValueError with something to tell the user."""
    options = request.options
    for template in [options.template] if options.template else []:
        if template not in {t.name for t in TEMPLATES}:
            raise ValueError(f"Unknown theme '{template}'")
    if options.export_folder:
        options = options.model_copy(
            update={"export_folder": str(check_folder(options.export_folder))}
        )
    wants_ai = any(not i.script.strip() for i in request.items)
    if wants_ai and not script_writer.providers():
        raise ValueError(
            "To let the AI write scripts, add a free Groq or Gemini key on the Settings page "
            "(or queue scripts you already have)"
        )
    made = []
    for item in request.items:
        script, topic = item.script.strip(), item.topic.strip()
        if not script and len(topic) < 3:
            raise ValueError("Every video needs a topic (3+ letters) or a script")
        first_line = next((ln.strip() for ln in script.splitlines() if ln.strip()), "")
        title = (item.title.strip() or topic or first_line)[:200]
        now = _now()
        job_id = _insert(
            "INSERT INTO jobs (title, topic, kind, script, options, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (title, topic, "script" if script else "topic", script,
             json.dumps(options.model_dump()), now, now),
        )  # fmt: skip
        made.append(get(job_id))
    ensure_worker()
    return made


def approve(job_id: int) -> Job:
    """OK at a checkpoint: the job carries on."""
    job = _require(job_id)
    if job.state != "waiting":
        raise ValueError("This video isn't waiting for your OK")
    _set(job_id, state="queued", approved=[*job.approved, job.step], detail="")
    ensure_worker()
    return _require(job_id)


def retry(job_id: int) -> Job:
    """Try again from the step that failed (finished steps are kept)."""
    job = _require(job_id)
    if job.state not in ("error", "cancelled"):
        raise ValueError("Only a stopped or failed video can be retried")
    _set(job_id, state="queued", error=None, detail="", fraction=0.0)
    ensure_worker()
    return _require(job_id)


def cancel(job_id: int) -> Job:
    job = _require(job_id)
    if job.state == "running":
        _token(job_id).cancel()  # the worker ends it at the next check
    elif job.state in ("queued", "waiting"):
        _set(job_id, state="cancelled", detail="", error="Stopped")
    return _require(job_id)


def remove(job_id: int) -> None:
    job = _require(job_id)
    if job.state == "running":
        raise ValueError("Stop this video first")
    _run("DELETE FROM jobs WHERE id = ?", (job_id,))


def clear_finished() -> int:
    gone = [j for j in jobs() if j.state in ("done", "cancelled")]
    for job in gone:
        _run("DELETE FROM jobs WHERE id = ?", (job.id,))
    return len(gone)


def _require(job_id: int) -> Job:
    job = get(job_id)
    if job is None:
        raise KeyError(job_id)
    return job


# ---------------------------------------------------------------- the steps

Note = Callable[..., None]  # note("what's happening", fraction)


def sleep(seconds: float) -> None:
    """(Replaced in the tests, so they don't really wait.)"""
    time.sleep(seconds)


def _exists(store: ProjectStore, slug: str | None) -> bool:
    if not slug:
        return False
    try:
        return bool(store.load(slug).scenes)
    except (ProjectNotFound, OSError, ValueError):
        return False


def _apply_template(store: ProjectStore, slug: str, name: str | None) -> None:
    template = next((t for t in TEMPLATES if t.name == name), None)
    if template is None:
        return
    project = store.load(slug)
    project.style_preset = template.name
    project.fx = list(template.fx)
    project.scenes = [
        s.model_copy(update={"transition": template.transition, "motion": template.motion})
        for s in project.scenes
    ]
    if template.caption_style:
        project.captions.style = template.caption_style
    store.save(project)


def _research(options: JobOptions) -> str:
    """The research block of a researched topic ("" for ordinary videos, as before)."""
    if options.brief is None:
        return ""
    try:
        return research_text(options.brief)
    except ValueError as err:
        raise AutopilotError(f"The researched topic can't be used: {err}") from None


def _note_research_sent(job_id: int, options: JobOptions, request) -> None:
    """Remember (id and length only, never the text) that the research went to the AI writer."""
    sent = request.reference.strip()
    if options.brief is None or not sent:
        return
    note = BriefSent(brief_id=options.brief.id, characters=len(sent))
    _set(job_id, options=options.model_copy(update={"brief_sent": note}))


def _step_script(job: Job, store: ProjectStore, token: CancelToken, note: Note) -> None:
    if _exists(store, job.slug):
        return  # (a restart after the project was already made)
    o = job.options
    if job.kind == "script":
        note("Splitting the script into scenes…")
        project = store.create(job.title, o.formats, o.instructions)
        _set(job.id, slug=project.slug)
        try:
            set_script(store, project.slug, job.script)
        except ValueError as err:
            raise AutopilotError(f"The script can't be used: {err}") from None
    else:
        note("The AI is writing the script…")
        told = o.instructions if o.instructions is not None else house_rules().instructions
        request = script_writer.ScriptRequest(
            topic=job.topic, language=o.language, tone=o.tone, seconds=o.seconds,
            format=o.kind, notes=f"{told}\n{o.notes}".strip()[:2000],
            reference=_research(o),
        )  # fmt: skip
        error = None
        for attempt in range(2):
            token.check()
            try:
                draft, _ = script_writer.write_script(request)
                _note_research_sent(job.id, o, request)
                break
            except script_writer.ScriptError as err:
                error = err
                sleep(5 * (attempt + 1))
        else:
            raise AutopilotError(f"The script couldn't be written: {error}")
        try:
            project = draft_to_project(store, draft, o.formats, instructions=o.instructions)
        except ValueError as err:
            raise AutopilotError(f"The script can't be used: {err}") from None
        _set(job.id, slug=project.slug, title=draft.title[:200] or job.title)
    _apply_template(store, project.slug, o.template)


def _auto_voice(store: ProjectStore, slug: str) -> str | None:
    """The best voice for the script's language (None: keep the project's voice)."""
    try:
        text = " ".join(s.text for s in store.load(slug).scenes)
        language = detect_language(text)
        if not language:
            return None
        voices = asyncio.run(all_voices(settings.cache_dir))
        best = suggest_voices(voices, language)
        return best[0].id if best else None
    except Exception:  # a voice list that won't load must not stop the video
        return None


def _step_voice(job: Job, store: ProjectStore, token: CancelToken, note: Note) -> None:
    note("Speaking the script…")
    voice = job.options.voice or _auto_voice(store, job.slug)
    error: Exception | None = None
    for attempt in range(3):
        token.check()
        try:
            asyncio.run(generate_voiceover(store, job.slug, voice=voice))
            return
        except ValueError as err:
            raise AutopilotError(f"The voiceover can't be made: {err}") from None
        except Exception as err:  # the voice service is online: it can have a bad moment
            error = err
            sleep(5 * (attempt + 1))
    raise AutopilotError(f"The voice service failed: {error}")


def _step_pictures(job: Job, store: ProjectStore, token: CancelToken, note: Note) -> None:
    project = store.load(job.slug)
    if job.options.image_style.strip() and not project.image_look.style_text.strip():
        project.image_look.style_text = job.options.image_style.strip()
        store.save(project)
    if any(not s.image_prompt.strip() for s in project.scenes):
        try:  # a script you wrote has no picture prompts: the AI writes them
            image_studio.match_prompts(store, job.slug)
        except image_studio.ImageError:
            pass  # the narration itself is used as the prompt
    project = store.load(job.slug)
    todo = [i for i, s in enumerate(project.scenes) if not s.media]
    failed: list[str] = []
    reason = ""
    for n, index in enumerate(todo):
        token.check()
        note(f"Pictures {n + 1}/{len(todo)}", n / len(todo))
        error = None
        for attempt in range(3):
            try:
                made = image_studio.generate(store, job.slug, index, 1, False, project.formats[0])
                image_studio.approve(store, job.slug, index, made[0])
                error = None
                break
            except image_studio.ImageError as err:
                error = err
                token.check()
                sleep(5 * (attempt + 1))
        if error:
            failed.append(f"scene {index + 1}")
            reason = str(error)
    if failed:
        raise AutopilotError(
            f"No picture for {', '.join(failed[:8])}{'…' if len(failed) > 8 else ''}: {reason} "
            "(press Retry to try those again)"
        )


def _step_captions(job: Job, store: ProjectStore, token: CancelToken, note: Note) -> None:
    if not job.options.captions:
        return
    note("Timing the captions…")
    generate_words(store, job.slug, "auto", settings.groq_api_key)
    project = store.load(job.slug)
    project.captions.enabled = True
    store.save(project)


def _warn(job_id: int, text: str) -> None:
    job = _require(job_id)
    _set(job_id, warnings=[*job.warnings, text])


def _step_music(job: Job, store: ProjectStore, token: CancelToken, note: Note) -> None:
    words = job.options.music.strip()
    if not words:
        return
    note(f"Finding music: {words}")
    try:
        tracks = [t for t in search(words, "music", 10) if t.url]
        if not tracks:
            raise LibraryError("nothing found")
        track = tracks[0]
        folder = store.folder(job.slug)
        path = download(track.url, folder / "audio" / "music", track.title)
        project = store.load(job.slug)
        project.audio_clips.append(
            AudioClip(
                kind="music",
                name=track.title,
                credit=track.credit,
                path=path.relative_to(folder).as_posix(),
            )  # fmt: skip
        )
        store.save(project)
    except (LibraryError, MediaError, OSError) as err:  # no music is better than no video
        _warn(job.id, f"No music added ({err})")


def _target(store: ProjectStore, job: Job, title: str, aspect: str, many: bool) -> Path | None:
    if not job.options.export_folder:
        return None
    folder = check_folder(job.options.export_folder)
    name = f"{title} {aspect.replace(':', 'x')}" if many else title
    target = folder / clean_file_name(name, "video")
    n = 2
    while target.exists():  # never overwrite an earlier video
        target = folder / clean_file_name(f"{name} ({n})", "video")
        n += 1
    return target


def _step_render(job: Job, store: ProjectStore, token: CancelToken, note: Note) -> None:
    project = store.load(job.slug)
    folder = store.folder(job.slug)
    made: list[str] = []
    many = len(project.formats) > 1
    for number, aspect in enumerate(project.formats):
        target = _target(store, job, project.title, aspect, many)

        def progress(done: int, total: int, aspect=aspect, number=number) -> None:
            share = done / total if total else 0
            note(
                f"Rendering {aspect}: {round(share * 100)}%",
                (number + share) / len(project.formats),
            )

        note(f"Waiting for the renderer ({aspect})…")
        while not render_jobs.RENDER_LOCK.acquire(timeout=1):
            token.check()
        try:
            token.check()
            output = render_project(
                project, folder, aspect, "final", on_progress=progress, output=target,
                cancel=token,
            )  # fmt: skip
        finally:
            render_jobs.RENDER_LOCK.release()
        render_jobs.remember_export(folder, output)
        made.append(str(output.resolve()))
    _set(job.id, outputs=made)


STEP_FUNCTIONS = {
    "script": _step_script,
    "voice": _step_voice,
    "pictures": _step_pictures,
    "captions": _step_captions,
    "music": _step_music,
    "render": _step_render,
}


# ---------------------------------------------------------------- running the queue

_tokens: dict[int, CancelToken] = {}


def _token(job_id: int) -> CancelToken:
    with _lock:
        return _tokens.setdefault(job_id, CancelToken())


def default_store() -> ProjectStore:
    return ProjectStore(settings.projects_dir)


def _problem(err: Exception) -> str:
    if is_disk_full(err):
        free = nice_size(free_space(Path(settings.projects_dir)))
        return (
            f"The drive is full ({free} free). Free up some space, then press Retry: "
            "the finished steps are kept."
        )
    return str(err) or type(err).__name__


def process(job_id: int, store: ProjectStore | None = None) -> Job:
    """Run (or carry on with) one job until it is done, waiting for you, or stopped."""
    store = store or default_store()
    token = _token(job_id)
    try:
        for step in STEPS:
            job = _require(job_id)
            if step in job.steps_done:
                continue
            token.check()
            _set(job_id, state="running", step=step, fraction=0.0, error=None)

            def note(text: str, fraction: float | None = None, step=step) -> None:
                changes = {"detail": text}
                if fraction is not None:
                    changes["fraction"] = max(0.0, min(1.0, fraction))
                _set(job_id, **changes)

            STEP_FUNCTIONS[step](job, store, token, note)
            token.check()
            job = _require(job_id)
            _set(job_id, steps_done=[*job.steps_done, step], fraction=0.0, detail="")
            if step in job.options.review and step not in job.approved:
                _set(job_id, state="waiting", step=step, detail="Waiting for your OK")
                return _require(job_id)
        _set(job_id, state="done", step=None, detail="", fraction=1.0)
    except Cancelled:
        _set(job_id, state="cancelled", error="Stopped", detail="")
    except Exception as err:  # whatever happens, the page shows it and the queue goes on
        log.warning(
            "Video %s stopped in step %s: %s", job_id, get(job_id).step if get(job_id) else "?", err
        )
        _set(job_id, state="error", error=_problem(err)[:800], detail="")
    finally:
        with _lock:
            _tokens.pop(job_id, None)
    return _require(job_id)


def _claim() -> int | None:
    with _lock:
        rows = _run("SELECT id FROM jobs WHERE state = 'queued' ORDER BY id LIMIT 1")
        if not rows:
            return None
        _set(rows[0]["id"], state="running")
        return rows[0]["id"]


def run_pending(store: ProjectStore | None = None) -> int:
    """Run every queued job, one after another. Returns how many it ran."""
    ran = 0
    while (job_id := _claim()) is not None:
        process(job_id, store)
        ran += 1
    return ran


_worker: threading.Thread | None = None
_wake = threading.Event()
_quit = threading.Event()


def _loop() -> None:
    while not _quit.is_set():
        try:
            if not run_pending():
                _wake.wait(30)
                _wake.clear()
        except Exception:  # (e.g. the database is busy): look again in a moment
            _quit.wait(5)


def ensure_worker() -> None:
    """Start the background worker (once). It sleeps while the queue is empty."""
    global _worker
    with _lock:
        _wake.set()
        if _worker is None or not _worker.is_alive():
            _quit.clear()
            _worker = threading.Thread(target=_loop, daemon=True, name="autopilot")
            _worker.start()


def stop_worker() -> None:
    """(For the tests.) Ask the worker to finish what it is doing and end."""
    _quit.set()
    _wake.set()
    if _worker is not None:
        _worker.join(timeout=30)


def recover() -> None:
    """At start-up: jobs that were running when the app closed carry on."""
    _run("UPDATE jobs SET state = 'queued' WHERE state = 'running'")
    if _run("SELECT 1 FROM jobs WHERE state = 'queued' LIMIT 1"):
        ensure_worker()
