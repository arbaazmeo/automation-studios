"""Google Whisk through a browser extension (the pictures come from the user's own plan).

Whisk has no official connection for other apps. So the app doesn't talk to Google:
a small browser extension (the `extension/whisk` folder) runs inside the user's own
Chrome / Edge, on the Whisk page they are signed in to. This module is the app's end
of that bridge:

    Image Studio / Autopilot  --draw(prompt)-->  a waiting request
    the extension (long-polls next_request()) types the prompt into Whisk, presses
    Generate, waits for the picture and sends it back (finish())  -->  draw() returns it

Nothing is sent anywhere except between the extension and this app on the same
computer, and it only works while a Whisk tab is open and the user is signed in.
"""

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Literal

from studio.models import AspectRatio
from studio.rules import SAFE_RULES, SAFE_SHORT

PICKUP_SECONDS = 150  # how long a prompt may wait for the extension to take it
WORK_SECONDS = 240  # how long Whisk may take to make one picture
CONNECTED_SECONDS = 45  # the extension is "connected" if it asked this recently
MAX_WAITING = 400  # prompts waiting at once (a long batch)

STORY_LINES = (
    "Make one picture",
    "This is picture",
    "The narrator has",
    "While this picture",
    "Next the narrator",
    "Show exactly",
)
State = Literal["pending", "working", "done", "error"]
ASPECTS = {"16:9": "landscape", "9:16": "portrait", "1:1": "square"}


class WhiskError(Exception):
    pass


@dataclass
class Request:
    prompt: str
    aspect: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    state: State = "pending"
    created: float = field(default_factory=time.monotonic)
    claimed: float = 0.0
    data: bytes = b""
    mime: str = ""
    error: str = ""


_requests: dict[str, Request] = {}
_cond = threading.Condition()
_last_seen = [0.0]
_clock = time.monotonic  # (replaced in the tests)


def connected() -> bool:
    return _last_seen[0] > 0 and _clock() - _last_seen[0] < CONNECTED_SECONDS


def status() -> dict:
    with _cond:
        states = [r.state for r in _requests.values()]
    return {
        "connected": connected(),
        "pending": states.count("pending"),
        "working": states.count("working"),
        "seen_seconds_ago": round(_clock() - _last_seen[0], 1) if _last_seen[0] else None,
    }


def touch() -> None:
    """The extension says it is there (also happens whenever it asks for work)."""
    _last_seen[0] = _clock()


def draw(prompt: str, aspect: AspectRatio) -> tuple[bytes, str]:
    """Ask the extension for a picture and wait for it. Raises WhiskError."""
    if not connected():
        raise WhiskError(
            "the extension isn't connected: open the Whisk page in Chrome (signed in to your "
            "Google account) with the Automation Studios extension turned on"
        )
    request = Request(prompt=prompt, aspect=ASPECTS[aspect])
    with _cond:
        if len(_requests) >= MAX_WAITING:
            raise WhiskError("Too many pictures are waiting for Whisk")
        _requests[request.id] = request
        _cond.notify_all()
    try:
        with _cond:
            while True:
                now = _clock()
                if request.state == "done":
                    return request.data, request.mime
                if request.state == "error":
                    raise WhiskError(request.error)
                if request.state == "pending" and now - request.created > PICKUP_SECONDS:
                    raise WhiskError(
                        "Whisk didn't take the prompt: is the Whisk tab still open, and is "
                        "the extension switched on?"
                    )
                if request.state == "working" and now - request.claimed > WORK_SECONDS:
                    raise WhiskError("Whisk took too long to make the picture")
                _cond.wait(timeout=1.0)
    finally:
        with _cond:
            _requests.pop(request.id, None)


def next_request(wait: float = 20.0) -> dict | None:
    """For the extension: the oldest waiting prompt (None if nothing comes within `wait`)."""
    touch()
    deadline = _clock() + max(0.0, wait)
    with _cond:
        while True:
            waiting = [r for r in _requests.values() if r.state == "pending"]
            if waiting:
                request = min(waiting, key=lambda r: r.created)
                request.state, request.claimed = "working", _clock()
                return {"id": request.id, "prompt": request.prompt, "aspect": request.aspect}
            left = deadline - _clock()
            if left <= 0:
                return None
            _cond.wait(timeout=min(left, 1.0))
            touch()


def _get(request_id: str) -> Request:
    request = _requests.get(request_id)
    if request is None:
        raise KeyError(request_id)
    return request


def finish(request_id: str, data: bytes, mime: str) -> None:
    with _cond:
        request = _get(request_id)
        request.data, request.mime, request.state = data, mime, "done"
        _cond.notify_all()
    touch()


def fail(request_id: str, message: str) -> None:
    with _cond:
        request = _get(request_id)
        request.error, request.state = (message or "no picture came back")[:300], "error"
        _cond.notify_all()
    touch()


def compact_prompt(parts: list[dict], limit: int = 1200) -> str:
    """What to type into Whisk: the scene, the look and the rules, as one paragraph."""
    text = next((p["text"] for p in reversed(parts) if "text" in p), "")
    text = text.replace(SAFE_RULES, SAFE_SHORT)  # (Whisk's box is small: the short version)
    lines = [ln.strip().lstrip("- ") for ln in text.splitlines() if ln.strip()]
    lines = [ln for ln in lines if not ln.startswith(STORY_LINES)]  # (the voice-over notes)
    joined = " ".join(ln.removeprefix("Scene: ") for ln in lines).replace("/", " ")
    return " ".join(joined.split())[:limit]
