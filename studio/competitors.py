"""Competitor Intelligence: follow other channels, spot their outlier videos, get topic ideas.

Uses YouTube's own Data API through the channel you connected in Publishing (official, free
quota). Nothing is scraped. Every refresh keeps a snapshot, so growth over time shows."""

from __future__ import annotations

import json
import re
import statistics
import threading
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path

from studio import youtube
from studio.config import settings

LOCK = threading.Lock()
MAX_CHANNELS = 30
MAX_SNAPSHOTS = 30
VIDEOS = 50  # most recent uploads read per refresh (one page)
MIN_FOR_OUTLIERS = 5  # fewer videos than this: no fair "typical" to compare with
OUTLIER_RATIO = 2.0
TOO_NEW_DAYS = 3  # a video this new hasn't had time to show what it can do
SHORT_SECONDS = 180


class CompetitorError(Exception):
    """Something to tell the user in plain words."""


def _file() -> Path:
    return Path(settings.library_dir) / "competitors.json"


def _load() -> dict:
    try:
        data = json.loads(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    if isinstance(data, dict) and isinstance(data.get("channels"), list):
        return data
    return {"channels": []}


def _save(data: dict) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- reading a channel link
_ID = re.compile(r"^UC[\w-]{22}$")
_HANDLE = re.compile(r"^@?([\w.\-]{3,30})$")


def parse_ref(text: str) -> tuple[str, str]:
    """A link, @handle or channel id -> ("id", UC...) or ("handle", name)."""
    text = (text or "").strip()
    if not text:
        raise CompetitorError("Paste a channel link, an @handle or a channel id")
    if _ID.match(text):
        return "id", text
    bare = "/" not in text and "//" not in text and "?" not in text
    if bare and _HANDLE.match(text):  # @john.doe: dots are allowed in handles
        return "handle", text.lstrip("@")
    if "/" in text or "." in text.split("?")[0]:
        url = urllib.parse.urlparse(text if "//" in text else "https://" + text)
        host = (url.hostname or "").lower()
        if host not in ("youtube.com", "www.youtube.com", "m.youtube.com"):
            raise CompetitorError("That isn't a YouTube link")
        parts = [p for p in url.path.split("/") if p]
        if len(parts) >= 2 and parts[0] == "channel" and _ID.match(parts[1]):
            return "id", parts[1]
        if parts and parts[0].startswith("@") and _HANDLE.match(parts[0]):
            return "handle", parts[0][1:]
        raise CompetitorError(
            "I can read links like youtube.com/@name or youtube.com/channel/UC…: "
            "open the channel's own page and copy that address"
        )
    m = _HANDLE.match(text)
    if m:
        return "handle", m.group(1)
    raise CompetitorError("I couldn't read that as a channel: paste its link or @handle")


# ---------------------------------------------------------------- talking to YouTube
def _get(path: str, **query) -> dict:
    url = f"{youtube.API}/{path}?{urllib.parse.urlencode(query)}"
    res = youtube.request("GET", url, youtube._auth(), timeout=30)
    said = youtube.explain(res).lower()
    if res.status == 403 and ("quota" in said or "limitexceeded" in said):
        raise CompetitorError("YouTube's free daily limit is used up: try again tomorrow")
    if res.status != 200:
        raise CompetitorError(f"YouTube said no: {youtube.explain(res)}")
    return res.json()


def _need_connection() -> None:
    if not youtube.connected():
        raise CompetitorError("Connect your YouTube channel first (Publishing page)")


def lookup(ref: str) -> dict:
    """{id, title, handle, uploads, subscribers} of the channel."""
    _need_connection()
    kind, value = parse_ref(ref)
    query = {"part": "snippet,contentDetails,statistics"}
    query["id" if kind == "id" else "forHandle"] = value
    items = _get("channels", **query).get("items", [])
    if not items:
        raise CompetitorError("No channel found for that: check the link")
    item = items[0]
    stats = item.get("statistics", {})
    return {
        "id": item["id"],
        "title": item.get("snippet", {}).get("title", value),
        "handle": item.get("snippet", {}).get("customUrl", ""),
        "uploads": item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", ""),
        "subscribers": None
        if stats.get("hiddenSubscriberCount")
        else int(stats.get("subscriberCount", 0)),
    }


_DURATION = re.compile(r"^PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$")


def duration_seconds(iso: str) -> int:
    m = _DURATION.match(iso or "")
    if not m:
        return 0
    h, mi, s = (int(x or 0) for x in m.groups())
    return h * 3600 + mi * 60 + s


def recent_videos(uploads: str) -> list[dict]:
    if not uploads:
        raise CompetitorError("This channel has no public uploads list")
    page = _get("playlistItems", part="contentDetails", playlistId=uploads, maxResults=VIDEOS)
    ids = [i["contentDetails"]["videoId"] for i in page.get("items", [])]
    if not ids:
        return []
    data = _get("videos", part="snippet,statistics,contentDetails", id=",".join(ids))
    videos = []
    for item in data.get("items", []):
        stats = item.get("statistics", {})
        seconds = duration_seconds(item.get("contentDetails", {}).get("duration", ""))
        videos.append(
            {
                "id": item["id"],
                "title": item.get("snippet", {}).get("title", ""),
                "published": item.get("snippet", {}).get("publishedAt", ""),
                "views": int(stats.get("viewCount", 0)),
                "likes": int(stats.get("likeCount", 0)),
                "comments": int(stats.get("commentCount", 0)),
                "seconds": seconds,
                "short": 0 < seconds <= SHORT_SECONDS,
            }
        )
    return videos


# ---------------------------------------------------------------- the numbers
def _age_days(published: str, now: datetime) -> float:
    try:
        when = datetime.fromisoformat(published.replace("Z", "+00:00"))
    except ValueError:
        return 0.0
    return max((now - when).total_seconds() / 86400, 0.0)


def typical_views(videos: list[dict], now: datetime | None = None) -> int:
    """Median views of the videos old enough to be judged (0 if too few to know)."""
    now = now or _now()
    old = [v["views"] for v in videos if _age_days(v["published"], now) >= TOO_NEW_DAYS]
    return int(statistics.median(old)) if len(old) >= MIN_FOR_OUTLIERS else 0


def outliers(videos: list[dict], now: datetime | None = None) -> list[dict]:
    """Videos far above this channel's typical one, best first.

    "Typical" = the median views of the videos old enough to be judged. New videos are
    left out of both sides, so a fresh upload can't look like a flop or a hit by accident."""
    now = now or _now()
    old = [v for v in videos if _age_days(v["published"], now) >= TOO_NEW_DAYS]
    typical = typical_views(videos, now)
    if typical <= 0:
        return []
    found = []
    for v in old:
        ratio = v["views"] / typical
        if ratio >= OUTLIER_RATIO:
            found.append({**v, "ratio": round(ratio, 1), "typical": int(typical)})
    found.sort(key=lambda v: v["ratio"], reverse=True)
    return found


def growth(snapshots: list[dict]) -> dict:
    """Views gained between the last two snapshots (only videos present in both)."""
    if len(snapshots) < 2:
        return {"days": 0, "views": 0, "top": []}
    after = snapshots[-1]
    before = snapshots[-2]
    for older in reversed(snapshots[:-1]):  # prefer a baseline at least half a day back
        try:
            gap = datetime.fromisoformat(after["at"]) - datetime.fromisoformat(older["at"])
        except ValueError:
            continue
        if gap >= timedelta(hours=12):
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
    return {
        "days": round(span, 1),
        "views": sum(g["gained"] for g in gains),
        "top": gains[:5],
    }


# ---------------------------------------------------------------- the saved list
def _find(data: dict, channel_id: str) -> dict:
    for ch in data["channels"]:
        if ch["id"] == channel_id:
            return ch
    raise CompetitorError("That channel isn't in your list")


def _summary(ch: dict) -> dict:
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
        "outliers": len(outliers(last["videos"])) if last else 0,
        "snapshots": len(snaps),
    }


def listing() -> list[dict]:
    with LOCK:
        return [_summary(c) for c in _load()["channels"]]


def detail(channel_id: str) -> dict:
    with LOCK:
        ch = _find(_load(), channel_id)
    snaps = ch.get("snapshots", [])
    videos = snaps[-1]["videos"] if snaps else []
    return {
        **_summary(ch),
        "outlier_videos": outliers(videos),
        "recent": sorted(videos, key=lambda v: v["published"], reverse=True),
        "growth": growth(snaps),
        "median_views": typical_views(videos),
    }


def add(ref: str) -> dict:
    info = lookup(ref)
    with LOCK:
        data = _load()
        if any(c["id"] == info["id"] for c in data["channels"]):
            raise CompetitorError(f"{info['title']} is already in your list")
        if len(data["channels"]) >= MAX_CHANNELS:
            raise CompetitorError(f"You can follow {MAX_CHANNELS} channels: remove one first")
        data["channels"].append({**info, "added": _now().isoformat(), "snapshots": []})
        _save(data)
    try:
        return refresh(info["id"])
    except Exception:
        remove(info["id"])  # don't keep a channel we couldn't read
        raise


def refresh(channel_id: str) -> dict:
    with LOCK:
        uploads = _find(_load(), channel_id).get("uploads", "")
    _need_connection()
    videos = recent_videos(uploads)  # network outside the lock
    with LOCK:
        data = _load()
        ch = _find(data, channel_id)  # (removed meanwhile -> a plain message)
        ch.setdefault("snapshots", []).append({"at": _now().isoformat(), "videos": videos})
        ch["snapshots"] = ch["snapshots"][-MAX_SNAPSHOTS:]
        _save(data)
    return detail(channel_id)


def remove(channel_id: str) -> None:
    with LOCK:
        data = _load()
        before = len(data["channels"])
        data["channels"] = [c for c in data["channels"] if c["id"] != channel_id]
        if len(data["channels"]) == before:
            raise CompetitorError("That channel isn't in your list")
        _save(data)


def inspiration(channel_id: str, limit: int = 8) -> list[str]:
    """Titles of the channel's outlier videos (what worked), for the idea writer."""
    titles = [v["title"] for v in detail(channel_id)["outlier_videos"] if v["title"]]
    return titles[:limit]
