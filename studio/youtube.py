"""YouTube: sign in with your own Google account, then upload videos to your own channel.

You create a free "OAuth client" for the app once (steps on the Publishing page), so the app
talks to YouTube as you, never through a middleman. The sign-in uses the loopback flow with
PKCE (Google's recommended way for apps that run on your own computer): Google sends you
back to this app on 127.0.0.1 and the app keeps only a refresh token, in a file on this computer.
"""

import base64
import hashlib
import json
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from studio.config import settings
from studio.net import USER_AGENT

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3"
SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload "
    "https://www.googleapis.com/auth/youtube.readonly"
)
CHUNK = 8 * 1024 * 1024  # a multiple of 256 KiB, as YouTube requires
PENDING_SECONDS = 600


class YouTubeError(Exception):
    """Something to tell the user in plain words."""


@dataclass
class Response:
    status: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> dict:
        try:
            return json.loads(self.body or b"{}")
        except ValueError:
            return {}


def request(
    method: str,
    url: str,
    headers: dict | None = None,
    data: bytes | None = None,
    timeout: int = 120,
) -> Response:
    """One web request. HTTP errors come back as a Response (they carry the explanation)."""
    req = urllib.request.Request(url, data=data, method=method)
    for name, value in {"User-Agent": USER_AGENT, **(headers or {})}.items():
        req.add_header(name, value)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as res:
            return Response(res.status, {k.lower(): v for k, v in res.headers.items()}, res.read())
    except urllib.error.HTTPError as err:
        return Response(err.code, {k.lower(): v for k, v in err.headers.items()}, err.read())
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        raise YouTubeError(f"Can't reach Google: check your internet connection ({err})") from None


def explain(res: Response) -> str:
    """Google's own words for what went wrong."""
    data = res.json()
    error = data.get("error")
    if isinstance(error, dict):
        reasons = ", ".join(
            e.get("reason", "") for e in error.get("errors", []) if isinstance(e, dict)
        )
        return f"{error.get('message', 'error')} ({res.status}{', ' + reasons if reasons else ''})"
    if error:
        return f"{error}: {data.get('error_description', '')} ({res.status})".strip()
    return f"Google answered {res.status}"


# ---------------------------------------------------------------- the connection


def configured() -> bool:
    return bool(settings.youtube_client_id and settings.youtube_client_secret)


def _token_file() -> Path:
    return Path(settings.library_dir) / "youtube-token.json"


def _load() -> dict:
    try:
        return json.loads(_token_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(token: dict) -> None:
    path = _token_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(token), encoding="utf-8")
    try:
        os.chmod(path, 0o600)  # only you (not on Windows, where the folder is yours anyway)
    except OSError:
        pass


def connected() -> bool:
    return bool(_load().get("refresh_token"))


_pending: dict[str, tuple[str, str, float]] = {}  # state -> (code verifier, redirect, when)


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def auth_url(redirect_uri: str) -> str:
    if not configured():
        raise YouTubeError("Enter your Google client ID and secret first")
    for state, (_, _, born) in list(_pending.items()):
        if time.time() - born > PENDING_SECONDS:
            del _pending[state]
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    _pending[state] = (verifier, redirect_uri, time.time())
    query = {
        "client_id": settings.youtube_client_id, "redirect_uri": redirect_uri,
        "response_type": "code", "scope": SCOPES, "access_type": "offline", "prompt": "consent",
        "state": state, "code_challenge": _b64(hashlib.sha256(verifier.encode()).digest()),
        "code_challenge_method": "S256",
    }  # fmt: skip
    return f"{AUTH_URL}?{urllib.parse.urlencode(query)}"


def _token_request(form: dict) -> Response:
    form = {
        "client_id": settings.youtube_client_id,
        "client_secret": settings.youtube_client_secret,
        **form,
    }
    return request(
        "POST", TOKEN_URL, {"Content-Type": "application/x-www-form-urlencoded"},
        urllib.parse.urlencode(form).encode(), timeout=30,
    )  # fmt: skip


def finish(code: str, state: str) -> None:
    """Google sent you back with a code: swap it for the refresh token and keep that."""
    pending = _pending.pop(state, None)
    if not pending or time.time() - pending[2] > PENDING_SECONDS:
        raise YouTubeError("This sign-in link expired or was already used: press Connect again")
    verifier, redirect, _ = pending
    res = _token_request({
        "code": code, "redirect_uri": redirect, "grant_type": "authorization_code",
        "code_verifier": verifier,
    })  # fmt: skip
    data = res.json()
    if res.status != 200 or "access_token" not in data:
        raise YouTubeError(f"Google didn't accept the sign-in: {explain(res)}")
    if not data.get("refresh_token"):
        raise YouTubeError(
            "Google gave no long-lasting permission: remove this app at "
            "myaccount.google.com/permissions and connect again"
        )
    _save({
        "refresh_token": data["refresh_token"], "access_token": data["access_token"],
        "expires_at": time.time() + int(data.get("expires_in", 3600)) - 60,
    })  # fmt: skip


def access_token() -> str:
    token = _load()
    if not token.get("refresh_token"):
        raise YouTubeError("YouTube isn't connected yet: press Connect on the Publishing page")
    if token.get("access_token") and token.get("expires_at", 0) > time.time():
        return token["access_token"]
    res = _token_request({"refresh_token": token["refresh_token"], "grant_type": "refresh_token"})
    data = res.json()
    if res.status != 200 or "access_token" not in data:
        if data.get("error") == "invalid_grant":
            disconnect(revoke=False)
            raise YouTubeError(
                "Google ended the connection (while your Google project is in Testing mode it "
                "lasts 7 days): press Connect again"
            )
        raise YouTubeError(f"Couldn't renew the connection: {explain(res)}")
    token.update(
        access_token=data["access_token"],
        expires_at=time.time() + int(data.get("expires_in", 3600)) - 60,
    )
    _save(token)
    return token["access_token"]


def disconnect(revoke: bool = True) -> None:
    token = _load()
    if revoke and token.get("refresh_token"):
        try:
            request(
                "POST",
                f"{REVOKE_URL}?token={urllib.parse.quote(token['refresh_token'])}",
                timeout=15,
            )
        except YouTubeError:
            pass  # (still forgotten here)
    _token_file().unlink(missing_ok=True)


def _auth() -> dict:
    return {"Authorization": f"Bearer {access_token()}"}


def api_get(path: str, **query) -> Response:
    """A signed-in read from the YouTube Data API (the public door other modules should use)."""
    url = f"{API}/{path}?{urllib.parse.urlencode(query)}"
    return request("GET", url, _auth(), timeout=30)


def channel() -> dict:
    """{id, title} of the channel videos go to."""
    res = request("GET", f"{API}/channels?part=snippet&mine=true", _auth(), timeout=30)
    if res.status != 200:
        raise YouTubeError(f"Couldn't read your channel: {explain(res)}")
    items = res.json().get("items", [])
    if not items:
        raise YouTubeError(
            "This Google account has no YouTube channel yet: create one on youtube.com"
        )
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"]}


# ---------------------------------------------------------------- uploading


class Cancelled(Exception):
    pass


def video_body(meta: dict, synthetic: bool = True) -> dict:
    """The JSON YouTube wants for a new video (a schedule keeps it private until the time)."""
    snippet = {
        "title": meta["title"], "description": meta["description"], "tags": meta["tags"],
        "categoryId": meta["category_id"],
    }  # fmt: skip
    if meta.get("language"):
        snippet["defaultLanguage"] = snippet["defaultAudioLanguage"] = meta["language"]
    status = {
        "privacyStatus": "private" if meta.get("publish_at") else meta["privacy"],
        "selfDeclaredMadeForKids": bool(meta["made_for_kids"]),
    }
    if meta.get("publish_at"):
        status["publishAt"] = meta["publish_at"]
    if synthetic:
        status["containsSyntheticMedia"] = True
    return {"snippet": snippet, "status": status}


def _start_upload(path: Path, body: dict, mime: str) -> str:
    headers = {
        **_auth(), "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Length": str(path.stat().st_size), "X-Upload-Content-Type": mime,
    }  # fmt: skip
    url = f"{UPLOAD}/videos?uploadType=resumable&part=snippet,status"
    res = request("POST", url, headers, json.dumps(body).encode(), timeout=60)
    if res.status == 400 and "containsSyntheticMedia" in res.body.decode("utf-8", "replace"):
        body["status"].pop("containsSyntheticMedia", None)  # (an older API): say it in Studio
        res = request("POST", url, headers, json.dumps(body).encode(), timeout=60)
    if res.status in (401, 403) and b"quota" in res.body.lower():
        raise YouTubeError(
            "YouTube's daily upload allowance for your Google project is used up: try tomorrow"
        )
    if res.status != 200 or not res.headers.get("location"):
        raise YouTubeError(f"YouTube refused the upload: {explain(res)}")
    return res.headers["location"]


def _received(res: Response) -> int:
    spot = res.headers.get("range", "")  # "bytes=0-12345": what YouTube has so far
    return int(spot.rsplit("-", 1)[1]) + 1 if "-" in spot else 0


def _resume_point(url: str, total: int) -> int:
    res = request("PUT", url, {"Content-Length": "0", "Content-Range": f"bytes */{total}"}, b"", 60)
    return total if res.status in (200, 201) else _received(res)


def upload_video(path: Path, meta: dict, on_progress=None, cancelled=lambda: False) -> dict:
    """Send the video (in resumable pieces) and return YouTube's description of it."""
    total = path.stat().st_size
    mime = "video/quicktime" if path.suffix.lower() == ".mov" else "video/mp4"
    url = _start_upload(path, video_body(meta, meta.get("synthetic", True)), mime)
    sent, failures = 0, 0
    with open(path, "rb") as f:
        while sent < total:
            if cancelled():
                raise Cancelled()
            f.seek(sent)
            chunk = f.read(CHUNK)
            headers = {
                "Content-Length": str(len(chunk)), "Content-Type": mime,
                "Content-Range": f"bytes {sent}-{sent + len(chunk) - 1}/{total}",
            }  # fmt: skip
            try:
                res = request("PUT", url, headers, chunk, timeout=300)
            except YouTubeError:
                res = Response(599, {}, b"")  # the connection dropped: treated like a 5xx
            if res.status in (200, 201):
                if on_progress:
                    on_progress(total, total)
                return res.json()
            if res.status == 308:
                sent, failures = _received(res), 0
            elif res.status >= 500:
                failures += 1
                if failures > 5:
                    raise YouTubeError(
                        "The upload keeps failing: check your internet connection and try again"
                    )
                time.sleep(min(2**failures, 30))
                try:
                    sent = _resume_point(url, total)
                except YouTubeError:
                    pass
                continue
            else:
                raise YouTubeError(f"YouTube stopped the upload: {explain(res)}")
            if on_progress:
                on_progress(sent, total)
    raise YouTubeError("YouTube never confirmed the upload: look in YouTube Studio first")


def set_thumbnail(video_id: str, image: Path) -> None:
    kind = "image/png" if image.suffix.lower() == ".png" else "image/jpeg"
    url = f"{UPLOAD}/thumbnails/set?videoId={urllib.parse.quote(video_id)}&uploadType=media"
    res = request("POST", url, {**_auth(), "Content-Type": kind}, image.read_bytes(), timeout=120)
    if res.status != 200:
        raise YouTubeError(explain(res))
