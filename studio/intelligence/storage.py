"""Where followed channels and their snapshots are kept.

Phase 1 keeps the existing `library/competitors.json` file exactly as it was. The interface
is what the rest of the engine uses, so a SQLite version (Phase 3) can replace it."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Protocol

from studio.config import settings


class Repository(Protocol):
    def all(self) -> list[dict]: ...

    def get(self, channel_id: str) -> dict | None: ...

    def add(self, channel: dict, limit: int) -> bool:
        """Store a new channel. False if that channel is already stored."""
        ...

    def append_snapshot(self, channel_id: str, snapshot: dict, keep: int) -> bool:
        """Add a snapshot, keeping the last `keep`. False if the channel no longer exists."""
        ...

    def remove(self, channel_id: str) -> bool: ...


class RepositoryFull(Exception):
    """The channel limit is reached."""


class JsonRepository:
    """One JSON file, written atomically; reads tolerate a damaged or odd file."""

    def __init__(self, path: Path | None = None):
        self._path = path
        self._lock = threading.Lock()

    @property
    def path(self) -> Path:
        return self._path or Path(settings.library_dir) / "competitors.json"

    def _load(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if isinstance(data, dict) and isinstance(data.get("channels"), list):
            return data
        return {"channels": []}

    def _save(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(self.path)

    def all(self) -> list[dict]:
        with self._lock:
            return self._load()["channels"]

    def get(self, channel_id: str) -> dict | None:
        with self._lock:
            return next((c for c in self._load()["channels"] if c["id"] == channel_id), None)

    def add(self, channel: dict, limit: int) -> bool:
        with self._lock:
            data = self._load()
            if any(c["id"] == channel["id"] for c in data["channels"]):
                return False
            if len(data["channels"]) >= limit:
                raise RepositoryFull
            data["channels"].append(channel)
            self._save(data)
            return True

    def append_snapshot(self, channel_id: str, snapshot: dict, keep: int) -> bool:
        with self._lock:
            data = self._load()
            for ch in data["channels"]:
                if ch["id"] == channel_id:
                    ch["snapshots"] = [*ch.get("snapshots", []), snapshot][-keep:]
                    self._save(data)
                    return True
            return False

    def remove(self, channel_id: str) -> bool:
        with self._lock:
            data = self._load()
            kept = [c for c in data["channels"] if c["id"] != channel_id]
            if len(kept) == len(data["channels"]):
                return False
            data["channels"] = kept
            self._save(data)
            return True
