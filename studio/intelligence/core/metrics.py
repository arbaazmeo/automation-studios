"""Outliers, typical views and growth. Pure functions (the clock is always passed in)."""

from __future__ import annotations

import re
import statistics
from datetime import datetime, timedelta

MIN_FOR_OUTLIERS = 5  # fewer videos than this: no fair "typical" to compare with
OUTLIER_RATIO = 2.0
TOO_NEW_DAYS = 3  # a video this new hasn't had time to show what it can do
SHORT_SECONDS = 180
GROWTH_BASELINE = timedelta(hours=12)

_DURATION = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def duration_seconds(iso: str) -> int:
    m = _DURATION.match(iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def age_days(published: str, now: datetime) -> float:
    try:
        when = datetime.fromisoformat(published.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    return max((now - when).total_seconds() / 86400, 0.0)


def typical_views(videos: list[dict], now: datetime) -> int:
    """Median views of the videos old enough to be judged (0 if too few to know)."""
    old = [v["views"] for v in videos if age_days(v["published"], now) >= TOO_NEW_DAYS]
    return int(statistics.median(old)) if len(old) >= MIN_FOR_OUTLIERS else 0


def outliers(videos: list[dict], now: datetime) -> list[dict]:
    """Videos far above this channel's typical one, best first.

    New videos are left out of both sides, so a fresh upload can't look like a flop or a hit
    by accident."""
    typical = typical_views(videos, now)
    if typical <= 0:
        return []
    found = []
    for v in videos:
        if age_days(v["published"], now) < TOO_NEW_DAYS:
            continue
        ratio = v["views"] / typical
        if ratio >= OUTLIER_RATIO:
            found.append({**v, "ratio": round(ratio, 1), "typical": typical})
    found.sort(key=lambda v: v["ratio"], reverse=True)
    return found


def growth(snapshots: list[dict]) -> dict:
    """Views gained since an earlier snapshot (one at least half a day back if there is one)."""
    if len(snapshots) < 2:
        return {"days": 0, "views": 0, "top": []}
    after = snapshots[-1]
    before = snapshots[-2]
    for older in reversed(snapshots[:-1]):
        try:
            gap = datetime.fromisoformat(after["at"]) - datetime.fromisoformat(older["at"])
        except ValueError:
            continue
        if gap >= GROWTH_BASELINE:
            before = older
            break
    old = {v["id"]: v["views"] for v in before["videos"]}
    gains = [
        {"id": v["id"], "title": v["title"], "gained": v["views"] - old[v["id"]]}
        for v in after["videos"]
        if v["id"] in old and v["views"] >= old[v["id"]]
    ]
    gains.sort(key=lambda g: g["gained"], reverse=True)
    try:
        span = (
            datetime.fromisoformat(after["at"]) - datetime.fromisoformat(before["at"])
        ).total_seconds() / 86400
    except ValueError:
        span = 0
    return {"days": round(span, 1), "views": sum(g["gained"] for g in gains), "top": gains[:5]}
