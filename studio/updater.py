"""Update the app from its repository without PowerShell.

"Check" fetches the latest changes and lists them. "Update" pulls them (only a clean
fast-forward, never over your own edits) and then, only if needed, installs the new Python
packages and rebuilds the dashboard. The running app keeps the old code until it is
restarted: close the black window and double-click start.bat.
"""

import shutil
import subprocess
import sys
import threading
from pathlib import Path

from pydantic import BaseModel

from studio import __version__

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = 120


class UpdateError(Exception):
    pass


class Change(BaseModel):
    id: str
    title: str


class UpdateInfo(BaseModel):
    version: str = __version__
    git: bool = False  # this copy of the app is a git checkout
    branch: str = ""
    commit: str = ""
    behind: int = 0  # new changes waiting online
    changes: list[Change] = []
    dirty: bool = False  # you changed files here: updating is refused
    message: str = ""


def _run(command: list[str], cwd: Path, timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(
        command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, check=False,
    )  # fmt: skip


def _git(*args: str, root: Path | None = None) -> str:
    git = shutil.which("git")
    if not git:
        raise UpdateError("Git isn't installed on this computer")
    result = _run([git, *args], root or ROOT, TIMEOUT)
    if result.returncode != 0:
        raise UpdateError((result.stderr or result.stdout).strip().splitlines()[-1][:300])
    return result.stdout.strip()


LOCKFILE = "frontend/package-lock.json"  # npm rewrites it by itself: never counts as your edit


def _hand_changes(root: Path) -> list[str]:
    lines = _git("status", "--porcelain", "--untracked-files=no", root=root).splitlines()
    return [
        ln for ln in lines if ln[2:].strip() != LOCKFILE
    ]  # ("XY path": the first line lost its space)


def info(root: Path | None = None, fetch: bool = False) -> UpdateInfo:
    root = root or ROOT
    found = UpdateInfo()
    if not (root / ".git").exists():
        found.message = "This copy wasn't installed with git, so it can't update itself."
        return found
    try:
        found.git = True
        found.branch = _git("rev-parse", "--abbrev-ref", "HEAD", root=root)
        found.commit = _git("rev-parse", "--short", "HEAD", root=root)
        found.dirty = bool(_hand_changes(root))
        if fetch:
            _git("fetch", "--quiet", root=root)
        upstream = _git("rev-parse", "--abbrev-ref", "@{u}", root=root)
        lines = _git("log", "--format=%h\t%s", "-n", "15", f"HEAD..{upstream}", root=root)
        for line in lines.splitlines():
            short, _, title = line.partition("\t")
            found.changes.append(Change(id=short, title=title))
        found.behind = int(_git("rev-list", "--count", f"HEAD..{upstream}", root=root) or 0)
    except UpdateError as err:
        found.message = f"Can't check for updates: {err}"
    return found


def _install_packages(root: Path) -> None:
    pip = [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check"]
    done = _run([*pip, "-r", "requirements.txt"], root, 600)
    if done.returncode:
        raise UpdateError("The new Python packages didn't install: " + done.stderr.strip()[-200:])


def _build_dashboard(root: Path, npm: str) -> None:
    for command in (["install", "--no-audit", "--no-fund", "--loglevel=error"], ["run", "build"]):
        done = _run([npm, *command], root / "frontend", 900)
        if done.returncode:
            detail = (done.stderr or done.stdout).strip()[-200:]
            raise UpdateError(f"The dashboard didn't build: {detail}")


def apply(root: Path | None = None, say=print) -> UpdateInfo:
    """Pull the new version. Raises UpdateError with something to tell the user."""
    root = root or ROOT
    before = info(root, fetch=True)
    if before.message:
        raise UpdateError(before.message)
    if before.dirty:
        raise UpdateError(
            "You changed files in the app's folder, so it won't update by itself. "
            "Ask for help (the problems log in Settings can be sent)."
        )
    if before.behind == 0:
        say("Already up to date.")
        return before
    old = _git("rev-parse", "HEAD", root=root)
    if (root / LOCKFILE).is_file():
        _git("checkout", "--", LOCKFILE, root=root)  # (npm's own rewrite would block the pull)
    say(f"Downloading {before.behind} change(s)…")
    _git("pull", "--ff-only", "--quiet", root=root)
    changed = set(_git("diff", "--name-only", old, "HEAD", root=root).splitlines())
    if "requirements.txt" in changed:
        say("Installing new Python packages…")
        _install_packages(root)
    if any(name.startswith("frontend/") for name in changed) and (npm := shutil.which("npm")):
        say("Rebuilding the dashboard…")
        _build_dashboard(root, npm)
    after = info(root)
    say("Updated. Close the black window and double-click start.bat to use the new version.")
    return after


# ---- running it in the background (the page asks how far it is)


class Progress(BaseModel):
    state: str = "idle"  # idle | running | done | error
    lines: list[str] = []
    error: str = ""


_progress = Progress()
_lock = threading.Lock()


def progress() -> Progress:
    with _lock:
        return _progress.model_copy()


def start(root: Path | None = None) -> Progress:
    global _progress
    with _lock:
        if _progress.state == "running":
            raise UpdateError("An update is already running")
        _progress = Progress(state="running")

    def note(text: str) -> None:
        with _lock:
            _progress.lines.append(text)

    def run() -> None:
        try:
            apply(root, note)
            state, error = "done", ""
        except Exception as err:  # shown on the page
            state, error = "error", str(err)
        with _lock:
            _progress.state, _progress.error = state, error

    threading.Thread(target=run, daemon=True, name="updater").start()
    return progress()
