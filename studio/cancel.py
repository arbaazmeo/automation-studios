"""Stopping a render or export halfway (the export window's "Stop export" button).

Every FFmpeg the job starts is registered with the job's CancelToken; cancelling kills
them at once, and the job then ends with Cancelled (its half-made files are deleted
by the code that made them).
"""

import subprocess
import threading
from pathlib import Path


class Cancelled(Exception):
    def __init__(self) -> None:
        super().__init__("Export stopped. Nothing half-finished was kept.")


class CancelToken:
    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._running: set[subprocess.Popen] = set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def cancel(self) -> None:
        self._event.set()
        with self._lock:
            for proc in self._running:
                proc.kill()

    def check(self) -> None:
        if self._event.is_set():
            raise Cancelled

    def run(self, args: list[str], cwd: Path | None = None) -> subprocess.CompletedProcess:
        """Like subprocess.run(capture_output=True, text=True), but stoppable."""
        self.check()
        proc = subprocess.Popen(
            args,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        with self._lock:
            self._running.add(proc)
        if self.cancelled:  # cancelled while it was starting
            proc.kill()
        try:
            out, err = proc.communicate()
        finally:
            with self._lock:
                self._running.discard(proc)
        self.check()
        return subprocess.CompletedProcess(args, proc.returncode, out, err)


NEVER = CancelToken()  # for jobs nobody can stop (tests, short previews)
