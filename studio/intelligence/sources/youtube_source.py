"""YouTube's official Data API, read through the connection made in the Publishing page."""

from __future__ import annotations

import re
import urllib.parse

from studio import youtube
from studio.intelligence.core.metrics import SHORT_SECONDS, duration_seconds
from studio.intelligence.errors import SourceError

VIDEOS = 50  # most recent uploads read per refresh (one page)

_ID = re.compile(r"^UC[\w-]{22}$")
_HANDLE = re.compile(r"^@?([\w.\-]{3,30})$")


def parse_ref(text: str) -> tuple[str, str]:
    """A link, @handle or channel id -> ("id", UC...) or ("handle", name)."""
    text = (text or "").strip()
    if not text:
        raise SourceError("Paste a channel link, an @handle or a channel id")
    if _ID.match(text):
        return "id", text
    bare = "/" not in text and "?" not in text
    if bare and _HANDLE.match(text):  # @john.doe: dots are allowed in handles
        return "handle", text.lstrip("@")
    if "/" in text or "." in text.split("?")[0]:
        url = urllib.parse.urlparse(text if "//" in text else "https://" + text)
        host = (url.hostname or "").lower()
        if host not in ("youtube.com", "www.youtube.com", "m.youtube.com"):
            raise SourceError("That isn't a YouTube link")
        parts = [p for p in url.path.split("/") if p]
        if len(parts) >= 2 and parts[0] == "channel" and _ID.match(parts[1]):
            return "id", parts[1]
        if parts and parts[0].startswith("@") and _HANDLE.match(parts[0]):
            return "handle", parts[0][1:]
        raise SourceError(
            "I can read links like youtube.com/@name or youtube.com/channel/UC…: "
            "open the channel's own page and copy that address"
        )
    raise SourceError("I couldn't read that as a channel: paste its link or @handle")


class YouTubeSource:
    def connected(self) -> bool:
        return youtube.connected()

    def _need_connection(self) -> None:
        if not youtube.connected():
            raise SourceError("Connect your YouTube channel first (Publishing page)")

    def _get(self, path: str, **query) -> dict:
        try:
            res = youtube.api_get(path, **query)
        except youtube.YouTubeError as err:
            raise SourceError(str(err)) from None
        said = youtube.explain(res).lower()
        if res.status == 403 and ("quota" in said or "limitexceeded" in said):
            raise SourceError("YouTube's free daily limit is used up: try again tomorrow")
        if res.status != 200:
            raise SourceError(f"YouTube said no: {youtube.explain(res)}")
        return res.json()

    def lookup(self, ref: str) -> dict:
        self._need_connection()
        kind, value = parse_ref(ref)
        query = {"part": "snippet,contentDetails,statistics"}
        query["id" if kind == "id" else "forHandle"] = value
        items = self._get("channels", **query).get("items", [])
        if not items:
            raise SourceError("No channel found for that: check the link")
        item = items[0]
        stats = item.get("statistics", {})
        return {
            "id": item["id"],
            "title": item.get("snippet", {}).get("title", value),
            "handle": item.get("snippet", {}).get("customUrl", ""),
            "uploads": item.get("contentDetails", {})
            .get("relatedPlaylists", {})
            .get("uploads", ""),
            "subscribers": None
            if stats.get("hiddenSubscriberCount")
            else int(stats.get("subscriberCount", 0)),
        }

    def recent_videos(self, uploads: str) -> list[dict]:
        self._need_connection()
        if not uploads:
            raise SourceError("This channel has no public uploads list")
        page = self._get(
            "playlistItems", part="contentDetails", playlistId=uploads, maxResults=VIDEOS
        )
        ids = [i["contentDetails"]["videoId"] for i in page.get("items", [])]
        if not ids:
            return []
        data = self._get("videos", part="snippet,statistics,contentDetails", id=",".join(ids))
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
