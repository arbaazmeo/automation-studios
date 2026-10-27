"""Free music and sound effects from Openverse (https://openverse.org).

Openverse is a public search engine for openly licensed media, run by WordPress.
We only ask for licences that allow commercial use (so monetised YouTube videos
are fine): CC0 (no credit needed), CC BY and CC BY-SA (credit needed). The credit
line is stored with the clip and written to meta/credits.txt when rendering.
"""

import re
from pathlib import Path

import httpx
from pydantic import BaseModel

API = "https://api.openverse.org/v1/audio/"
ALLOWED_LICENSES = {"cc0", "pdm", "by", "by-sa"}  # pdm = public domain mark


class LibraryError(Exception):
    pass


class Track(BaseModel):
    id: str
    title: str
    creator: str
    license: str
    duration: float | None  # seconds
    url: str  # the audio file
    page: str | None  # where the track lives on the web
    credit: str | None  # None when no credit is needed (CC0 / public domain)


def _credit(item: dict) -> str | None:
    if item.get("license") in ("cc0", "pdm"):
        return None
    if item.get("attribution"):
        return item["attribution"].strip()
    version = item.get("license_version") or ""
    return (
        f'"{item.get("title") or "Untitled"}" by {item.get("creator") or "unknown"}, '
        f"licensed under CC {item.get('license', '').upper()} {version}".strip()
    )


def search(query: str, kind: str = "music", page_size: int = 20) -> list[Track]:
    """Search for tracks that are safe to use in monetised videos."""
    params = {
        "q": query or ("ambient" if kind == "music" else "whoosh"),
        "license_type": "commercial",
        "page_size": page_size,
    }
    if kind == "sfx":
        params["category"] = "sound_effect"
    else:
        params["category"] = "music"
    try:
        response = httpx.get(API, params=params, timeout=20)
    except httpx.HTTPError as err:
        raise LibraryError(f"Couldn't reach the music library: {err}") from None
    if response.status_code != 200:
        raise LibraryError(f"Music library said {response.status_code}")

    tracks = []
    for item in response.json().get("results", []):
        if item.get("license") not in ALLOWED_LICENSES or not item.get("url"):
            continue
        duration = item.get("duration")
        tracks.append(
            Track(
                id=str(item["id"]),
                title=item.get("title") or "Untitled",
                creator=item.get("creator") or "unknown",
                license=item["license"],
                duration=duration / 1000 if duration else None,  # Openverse uses ms
                url=item["url"],
                page=item.get("foreign_landing_url"),
                credit=_credit(item),
            )
        )
    return tracks


def download(track_url: str, folder: Path, name_hint: str) -> Path:
    """Save a track's audio file into `folder` and return its path."""
    folder.mkdir(parents=True, exist_ok=True)
    ext = Path(track_url.split("?")[0]).suffix.lower()
    if ext not in {".mp3", ".wav", ".ogg", ".m4a", ".flac", ".aac"}:
        ext = ".mp3"
    safe = re.sub(r"[^a-zA-Z0-9]+", "-", name_hint).strip("-")[:40] or "track"
    target = folder / f"{safe}{ext}"
    n = 2
    while target.exists():
        target = folder / f"{safe}-{n}{ext}"
        n += 1
    try:
        with httpx.stream("GET", track_url, timeout=60, follow_redirects=True) as response:
            if response.status_code != 200:
                raise LibraryError(f"Download failed ({response.status_code})")
            with open(target, "wb") as out:
                for chunk in response.iter_bytes():
                    out.write(chunk)
    except httpx.HTTPError as err:
        target.unlink(missing_ok=True)
        raise LibraryError(f"Download failed: {err}") from None
    return target
