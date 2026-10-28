"""Free music and sound effects from two public libraries.

1. Openverse (https://openverse.org), a search engine for openly licensed media.
2. The Internet Archive (https://archive.org), used as a backup when Openverse is
   slow or unreachable.

We only accept licences that allow commercial use (so monetised YouTube videos
are fine): CC0 / public domain (no credit needed), CC BY and CC BY-SA (credit
needed). The credit line is stored with the clip and written to meta/credits.txt
when rendering.
"""

import re
from pathlib import Path

import httpx
from pydantic import BaseModel

API = "https://api.openverse.org/v1/audio/"
ARCHIVE_SEARCH = "https://archive.org/advancedsearch.php"
ARCHIVE_METADATA = "https://archive.org/metadata/{identifier}"
ARCHIVE_PREFIX = "/api/music/archive/"  # tracks from the Archive are fetched through the app
_IDENTIFIER = re.compile(r"^[A-Za-z0-9._-]{1,120}$")
ALLOWED_LICENSES = {"cc0", "pdm", "by", "by-sa"}  # pdm = public domain mark
# Some sites refuse requests that don't say which program is asking
HEADERS = {"User-Agent": "AutomationStudios/0.1 (desktop video app)"}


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
    """Search for tracks that are safe to use in monetised videos.

    Tries Openverse first (twice, it's sometimes slow), then the Internet Archive.
    """
    errors = []
    for attempt in range(2):
        try:
            return _search_openverse(query, kind, page_size)
        except LibraryError as err:
            errors.append(f"Openverse: {err}")
            if "timed out" not in str(err).lower() or attempt == 1:
                break
    try:
        return _search_archive(query, kind, page_size)
    except LibraryError as err:
        errors.append(f"Internet Archive: {err}")
    raise LibraryError(
        "The free music libraries can't be reached right now. Try again in a minute, "
        "or use 'Upload my own'. (" + "; ".join(errors) + ")"
    )


def _search_openverse(query: str, kind: str, page_size: int) -> list[Track]:
    params = {
        "q": query or ("ambient" if kind == "music" else "whoosh"),
        "license_type": "commercial",
        "page_size": page_size,
        "category": "sound_effect" if kind == "sfx" else "music",
    }
    try:
        response = httpx.get(API, params=params, headers=HEADERS, timeout=45)
    except httpx.HTTPError as err:
        raise LibraryError(str(err) or type(err).__name__) from None
    if response.status_code != 200:
        raise LibraryError(f"answered {response.status_code}")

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


def _archive_license(url: str) -> str | None:
    url = (url or "").lower()
    if "publicdomain" in url:
        return "cc0" if "zero" in url else "pdm"
    if "/by-sa/" in url:
        return "by-sa"
    if "/by/" in url:
        return "by"
    return None  # anything else (non-commercial, no-derivatives...) is left out


def _search_archive(query: str, kind: str, page_size: int) -> list[Track]:
    words = query or ("ambient" if kind == "music" else "sound effect")
    if kind == "sfx" and "effect" not in words.lower():
        words += " sound effect"
    licences = (
        "licenseurl:*publicdomain* OR licenseurl:*licenses/by/* OR licenseurl:*licenses/by-sa/*"
    )
    params = {
        "q": f"({words}) AND mediatype:audio AND ({licences})",
        "fl[]": ["identifier", "title", "creator", "licenseurl"],
        "rows": page_size,
        "sort[]": "downloads desc",
        "output": "json",
    }
    try:
        response = httpx.get(ARCHIVE_SEARCH, params=params, headers=HEADERS, timeout=30)
    except httpx.HTTPError as err:
        raise LibraryError(str(err) or type(err).__name__) from None
    if response.status_code != 200:
        raise LibraryError(f"answered {response.status_code}")

    tracks = []
    for doc in response.json().get("response", {}).get("docs", []):
        licence = _archive_license(doc.get("licenseurl"))
        identifier = doc.get("identifier", "")
        if not licence or not _IDENTIFIER.match(identifier):
            continue
        creator = doc.get("creator") or "unknown"
        creator = ", ".join(creator) if isinstance(creator, list) else creator
        title = doc.get("title") or identifier
        credit = None
        if licence in ("by", "by-sa"):
            credit = f'"{title}" by {creator}, {doc.get("licenseurl")} (via archive.org)'
        tracks.append(
            Track(
                id=f"ia:{identifier}",
                title=title,
                creator=creator,
                license=licence,
                duration=None,
                url=ARCHIVE_PREFIX + identifier,
                page=f"https://archive.org/details/{identifier}",
                credit=credit,
            )
        )
    return tracks


def archive_file_url(identifier: str) -> str:
    """The direct link to the first MP3 of an Internet Archive item."""
    if not _IDENTIFIER.match(identifier):
        raise LibraryError("Not a valid Internet Archive item")
    try:
        response = httpx.get(
            ARCHIVE_METADATA.format(identifier=identifier), headers=HEADERS, timeout=30
        )
    except httpx.HTTPError as err:
        raise LibraryError(f"Couldn't reach the Internet Archive: {err}") from None
    files = response.json().get("files", []) if response.status_code == 200 else []
    for file in files:
        if file.get("name", "").lower().endswith(".mp3"):
            return f"https://archive.org/download/{identifier}/{file['name']}"
    raise LibraryError("This Internet Archive item has no MP3 file")


def download(track_url: str, folder: Path, name_hint: str) -> Path:
    """Save a track's audio file into `folder` and return its path."""
    folder.mkdir(parents=True, exist_ok=True)
    if track_url.startswith(ARCHIVE_PREFIX):
        track_url = archive_file_url(track_url.removeprefix(ARCHIVE_PREFIX))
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
        with httpx.stream(
            "GET", track_url, headers=HEADERS, timeout=60, follow_redirects=True
        ) as response:
            if response.status_code != 200:
                raise LibraryError(f"Download failed ({response.status_code})")
            with open(target, "wb") as out:
                for chunk in response.iter_bytes():
                    out.write(chunk)
    except httpx.HTTPError as err:
        target.unlink(missing_ok=True)
        raise LibraryError(f"Download failed: {err}") from None
    return target
