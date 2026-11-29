"""The engine's use-cases: follow a channel, refresh it, read it back, remove it."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from studio.intelligence.core import metrics
from studio.intelligence.errors import IntelligenceError
from studio.intelligence.sources import Source
from studio.intelligence.sources.youtube_source import YouTubeSource
from studio.intelligence.storage import JsonRepository, Repository, RepositoryFull

MAX_CHANNELS = 30
MAX_SNAPSHOTS = 30


def utc_now() -> datetime:
    return datetime.now(UTC)


class Intelligence:
    def __init__(
        self,
        repo: Repository | None = None,
        source: Source | None = None,
        now: Callable[[], datetime] = utc_now,
        max_channels: int = MAX_CHANNELS,
        max_snapshots: int = MAX_SNAPSHOTS,
    ):
        self.repo = repo or JsonRepository()
        self.source = source or YouTubeSource()
        self.now = now
        self.max_channels = max_channels
        self.max_snapshots = max_snapshots

    # ------------------------------------------------------------ reading
    def _summary(self, ch: dict) -> dict:
        snaps = ch.get("snapshots", [])
        last = snaps[-1] if snaps else None
        return {
            "id": ch["id"],
            "title": ch["title"],
            "handle": ch.get("handle", ""),
            "subscribers": ch.get("subscribers"),
            "added": ch.get("added"),
            "updated": last["at"] if last else None,
            "videos": len(last["videos"]) if last else 0,
            "outliers": len(metrics.outliers(last["videos"], self.now())) if last else 0,
            "snapshots": len(snaps),
        }

    def listing(self) -> list[dict]:
        return [self._summary(c) for c in self.repo.all()]

    def _channel(self, channel_id: str) -> dict:
        ch = self.repo.get(channel_id)
        if ch is None:
            raise IntelligenceError("That channel isn't in your list")
        return ch

    def detail(self, channel_id: str) -> dict:
        ch = self._channel(channel_id)
        snaps = ch.get("snapshots", [])
        videos = snaps[-1]["videos"] if snaps else []
        now = self.now()
        return {
            **self._summary(ch),
            "outlier_videos": metrics.outliers(videos, now),
            "recent": sorted(videos, key=lambda v: v["published"], reverse=True),
            "growth": metrics.growth(snaps),
            "median_views": metrics.typical_views(videos, now),
        }

    def inspiration(self, channel_id: str, limit: int = 8) -> list[str]:
        """Titles of the channel's outlier videos (what worked)."""
        titles = [v["title"] for v in self.detail(channel_id)["outlier_videos"] if v["title"]]
        return titles[:limit]

    # ------------------------------------------------------------ changing
    def add(self, ref: str) -> dict:
        info = self.source.lookup(ref)
        channel = {**info, "added": self.now().isoformat(), "snapshots": []}
        try:
            stored = self.repo.add(channel, self.max_channels)
        except RepositoryFull:
            raise IntelligenceError(
                f"You can follow {self.max_channels} channels: remove one first"
            ) from None
        if not stored:
            raise IntelligenceError(f"{info['title']} is already in your list")
        try:
            return self.refresh(info["id"])
        except Exception:
            self.repo.remove(info["id"])  # don't keep a channel we couldn't read
            raise

    def refresh(self, channel_id: str) -> dict:
        ch = self._channel(channel_id)
        videos = self.source.recent_videos(ch.get("uploads", ""))  # network, no lock held
        snapshot = {"at": self.now().isoformat(), "videos": videos}
        if not self.repo.append_snapshot(channel_id, snapshot, self.max_snapshots):
            raise IntelligenceError("That channel isn't in your list")
        return self.detail(channel_id)

    def remove(self, channel_id: str) -> None:
        if not self.repo.remove(channel_id):
            raise IntelligenceError("That channel isn't in your list")
