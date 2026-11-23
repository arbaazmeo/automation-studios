"""Publishing: the title, description and tags of a video, and sending it to YouTube.

The Script Writer already saved a title, description, tags and thumbnail text in the
project's meta/publish.json. This module lets you edit them, adds the music credits and
(for short vertical videos) the #Shorts tag, checks YouTube's rules and runs the upload in the
background with progress. Nothing is ever uploaded without you pressing the button.
"""

import json
import logging
import subprocess
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from studio import youtube
from studio.cover import CoverError, cover_preview
from studio.media import MediaError
from studio.mixing import credits_text
from studio.models import Project

log = logging.getLogger("studio")
META_FILE = "meta/publish.json"
HISTORY_FILE = "meta/uploads.json"
SHORTS_SECONDS = 180
CATEGORIES = {
    "24": "Entertainment", "27": "Education", "22": "People & Blogs", "28": "Science & Technology",
    "26": "Howto & Style", "25": "News & Politics", "20": "Gaming", "10": "Music",
    "1": "Film & Animation", "19": "Travel & Events", "23": "Comedy", "29": "Nonprofits & Activism",
}  # fmt: skip


class PublishMeta(BaseModel):
    title: str = Field("", max_length=200)
    description: str = Field("", max_length=8000)
    tags: list[str] = Field(default_factory=list, max_length=60)
    category_id: str = "24"
    language: str = Field("", max_length=10)
    privacy: Literal["private", "unlisted", "public"] = "private"
    publish_at: str | None = Field(None, description="Schedule: ISO time in UTC (…Z)")
    made_for_kids: bool = False
    synthetic: bool = True  # YouTube asks creators to say when realistic content is AI-made
    thumbnail: Literal["cover", "none"] = "cover"
    append_credits: bool = True
    shorts: bool = True  # add #Shorts to short vertical videos


class VideoInfo(BaseModel):
    width: int = 0
    height: int = 0
    seconds: float = 0
    vertical: bool = False
    short: bool = False  # vertical and short enough for YouTube Shorts


def probe(video: Path) -> VideoInfo:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height:format=duration", "-of", "json", str(video)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
            check=False,
        ).stdout  # fmt: skip
        data = json.loads(out or "{}")
        stream = (data.get("streams") or [{}])[0]
        info = VideoInfo(
            width=int(stream.get("width", 0)), height=int(stream.get("height", 0)),
            seconds=float(data.get("format", {}).get("duration", 0) or 0),
        )  # fmt: skip
    except (OSError, ValueError, subprocess.SubprocessError):
        return VideoInfo()
    info.vertical = info.height > info.width > 0
    info.short = info.vertical and 0 < info.seconds <= SHORTS_SECONDS
    return info


# ---------------------------------------------------------------- what is saved


def load(folder: Path, project: Project) -> PublishMeta:
    """What the Script Writer saved, plus what you last edited here."""
    try:
        data = json.loads((folder / META_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    allowed = PublishMeta.model_fields
    meta = PublishMeta(**{k: v for k, v in data.items() if k in allowed and k != "thumbnail_text"})
    meta.title = meta.title or project.title[:100]
    return meta


def save(folder: Path, meta: PublishMeta) -> None:
    path = folder / META_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.update(meta.model_dump(exclude={"publish_at"}))  # (a schedule is for one upload only)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")


def final_description(project: Project, meta: PublishMeta, info: VideoInfo | None = None) -> str:
    text = meta.description.rstrip()
    credits = credits_text(project).strip()
    if meta.append_credits and credits and credits not in text:
        text = f"{text}\n\n{credits}".strip()
    if meta.shorts and info and info.short and "#shorts" not in (text + meta.title).lower():
        text = f"{text}\n\n#Shorts".strip()
    return text


def problems(meta: PublishMeta, description: str, now: datetime | None = None) -> list[str]:
    """What YouTube would refuse, said before anything is sent."""
    found = []
    title = meta.title.strip()
    if not title:
        found.append("Write a title.")
    elif len(title) > 100:
        found.append(f"The title is {len(title)} characters: YouTube allows 100.")
    if "<" in title or ">" in title:
        found.append("The title can't contain < or >.")
    if len(description.encode("utf-8")) > 5000:
        found.append("The description is longer than YouTube's 5000 bytes: shorten it.")
    if "<" in description or ">" in description:
        found.append("The description can't contain < or >.")
    tags = [t.strip() for t in meta.tags if t.strip()]
    if sum(len(t) + 1 for t in tags) > 500:
        found.append("The tags are longer than YouTube's 500 characters in total.")
    if any("<" in t or ">" in t for t in tags):
        found.append("Tags can't contain < or >.")
    if meta.publish_at:
        try:
            when = datetime.fromisoformat(meta.publish_at.replace("Z", "+00:00"))
            if when.tzinfo is None:
                found.append("The schedule needs a time zone.")
            elif when < (now or datetime.now(UTC)) + timedelta(minutes=15):
                found.append("Pick a time at least 15 minutes from now.")
        except ValueError:
            found.append("The schedule time isn't a valid date.")
    return found


def tidy_tags(tags: list[str]) -> list[str]:
    seen, out = set(), []
    for tag in tags:
        tag = tag.strip().lstrip("#")
        if tag and tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
    return out


# ---------------------------------------------------------------- the thumbnail


def make_thumbnail(project: Project, folder: Path) -> Path:
    """The project's cover as a 1280x720 picture under 2 MB (YouTube's limits)."""
    aspect = "16:9" if "16:9" in project.formats else project.formats[0]
    source = cover_preview(project, folder, aspect, project.cover)
    target = folder / ".previews" / "youtube-thumbnail.jpg"
    target.parent.mkdir(exist_ok=True)
    fit = "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2"
    for quality in ("3", "6", "12", "20"):
        done = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(source), "-vf", fit, "-q:v", quality,
             str(target)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )  # fmt: skip
        if done.returncode:
            raise MediaError(done.stderr.strip()[-200:] or "the thumbnail couldn't be made")
        if target.stat().st_size <= 2_000_000:
            return target
    raise MediaError("The thumbnail is over YouTube's 2 MB limit")


# ---------------------------------------------------------------- the upload


class UploadStatus(BaseModel):
    state: Literal["idle", "running", "done", "error", "cancelled"] = "idle"
    sent: int = 0
    total: int = 0
    video_id: str | None = None
    url: str | None = None
    error: str | None = None
    note: str | None = None  # e.g. the thumbnail could not be set


_status: dict[str, UploadStatus] = {}
_cancel: dict[str, threading.Event] = {}
_lock = threading.Lock()


def status(slug: str) -> UploadStatus:
    with _lock:
        return _status.get(slug, UploadStatus()).model_copy()


def cancel(slug: str) -> UploadStatus:
    if slug in _cancel:
        _cancel[slug].set()
    return status(slug)


def history(folder: Path) -> list[dict]:
    try:
        return json.loads((folder / HISTORY_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _remember(folder: Path, entry: dict) -> None:
    path = folder / HISTORY_FILE
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps([entry, *history(folder)][:50], indent=1), encoding="utf-8")


def start(
    project: Project, folder: Path, video: Path, meta: PublishMeta, wait: bool = False
) -> UploadStatus:
    """Check everything, then upload in the background. Raises YouTubeError / ValueError."""
    slug = project.slug
    info = probe(video)
    description = final_description(project, meta, info)
    if bad := problems(meta, description):
        raise ValueError(" ".join(bad))
    if not youtube.connected():
        raise youtube.YouTubeError("YouTube isn't connected: press Connect on this page first")
    with _lock:
        if _status.get(slug) and _status[slug].state == "running":
            raise youtube.YouTubeError("This project is already uploading")
        _status[slug] = UploadStatus(state="running", total=video.stat().st_size)
        _cancel[slug] = stop = threading.Event()
    sent = {
        "title": meta.title.strip(), "description": description, "tags": tidy_tags(meta.tags),
        "category_id": meta.category_id, "language": meta.language, "privacy": meta.privacy,
        "publish_at": meta.publish_at, "made_for_kids": meta.made_for_kids,
        "synthetic": meta.synthetic,
    }  # fmt: skip

    def progress(done: int, total: int) -> None:
        with _lock:
            _status[slug].sent, _status[slug].total = done, total

    def run() -> None:
        try:
            result = youtube.upload_video(video, sent, progress, stop.is_set)
            vid = result.get("id", "")
            note = None
            if meta.thumbnail == "cover" and not info.short:
                try:
                    youtube.set_thumbnail(vid, make_thumbnail(project, folder))
                except (youtube.YouTubeError, MediaError, CoverError) as err:
                    note = f"The video is up, but the thumbnail wasn't set: {err}"
            elif meta.thumbnail == "cover":
                note = "Shorts use a frame of the video as their picture, so no thumbnail was sent."
            url = f"https://youtu.be/{vid}"
            stamp = datetime.now(UTC).isoformat(timespec="seconds")
            _remember(folder, {
                "video_id": vid, "url": url, "title": sent["title"], "privacy": meta.privacy,
                "publish_at": meta.publish_at, "at": stamp,
            })  # fmt: skip
            with _lock:
                _status[slug] = UploadStatus(
                    state="done", sent=_status[slug].total, total=_status[slug].total,
                    video_id=vid, url=url, note=note,
                )  # fmt: skip
            log.info("Uploaded %s to YouTube as %s", slug, vid)
        except youtube.Cancelled:
            with _lock:
                _status[slug] = UploadStatus(state="cancelled", error="Stopped")
        except Exception as err:  # shown on the page, and kept in the problems log
            log.warning("YouTube upload of %s failed: %s", slug, err)
            with _lock:
                _status[slug] = UploadStatus(state="error", error=str(err) or type(err).__name__)

    thread = threading.Thread(target=run, daemon=True, name=f"youtube-{slug}")
    thread.start()
    if wait:
        thread.join()
    return status(slug)
