"""Small helpers shared by everything that calls an online AI service."""

import json

from studio import __version__

# Many services sit behind Cloudflare, which turns away Python's default
# "Python-urllib" signature with "403 Forbidden" (error 1010). Saying who we are fixes it.
USER_AGENT = f"AutomationStudios/{__version__} (desktop video app)"


def error_detail(body: bytes | str, limit: int = 160) -> str:
    """The service's own explanation of an error, short (for the message we show)."""
    text = body.decode("utf-8", "replace") if isinstance(body, bytes) else body
    try:
        data = json.loads(text)
    except ValueError:
        return " ".join(text.split())[:limit]
    if isinstance(data, dict) and isinstance(data.get("errors"), list) and data["errors"]:
        first = data["errors"][0]  # Cloudflare's API
        message = first.get("message", "") if isinstance(first, dict) else str(first)
    else:
        error = data.get("error", data) if isinstance(data, dict) else data
        if isinstance(error, dict):
            message = error.get("message") or error.get("code") or json.dumps(error)
        else:
            message = str(error)
    return " ".join(str(message).split())[:limit]
