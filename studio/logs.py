"""The problems log: what went wrong, in a file you can send when you ask for help.

`logs/studio.log` (three rotating files of 1 MB). Keys and passwords are hidden before
anything is written: the ones saved in .env and anything shaped like a key.
"""

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

from studio.config import settings

NAME = "studio.log"
_SHAPES = re.compile(
    r"(sk-[A-Za-z0-9_-]{8,}|sk_[A-Za-z0-9]{8,}|gsk_[A-Za-z0-9]{8,}|AIza[0-9A-Za-z_-]{10,}"
    r"|Bearer\s+[A-Za-z0-9._~+/=-]{8,})"
)
_PARAMS = re.compile(r"([?&](?:key|api_key|apikey|token|access_token)=)[^&\s\"']+", re.I)
_KEYS = (
    "anthropic_api_key", "gemini_api_key", "groq_api_key", "youtube_api_key", "elevenlabs_api_key",
    "cloudflare_api_key", "pollinations_api_key", "gateway_api_key",
)  # fmt: skip
HIDDEN = "[hidden key]"


def hide_secrets(text: str) -> str:
    for name in _KEYS:
        value = getattr(settings, name, "")
        if value and len(value) >= 8:
            text = text.replace(value, HIDDEN)
    return _PARAMS.sub(rf"\1{HIDDEN}", _SHAPES.sub(HIDDEN, text))


class Redact(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if record.exc_info:
            message += "\n" + logging.Formatter().formatException(record.exc_info)
        record.msg, record.args, record.exc_info, record.exc_text = (
            hide_secrets(message),
            (),
            None,
            None,
        )
        return True


def log_file() -> Path:
    return Path(settings.logs_dir) / NAME


def setup() -> None:
    """Start writing the log (safe to call twice)."""
    logger = logging.getLogger("studio")
    if any(getattr(h, "_studio_log", False) for h in logger.handlers):
        return
    path = log_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    )
    handler.addFilter(Redact())
    handler._studio_log = True  # type: ignore[attr-defined]
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def tail(lines: int = 300) -> str:
    """The last `lines` lines (newest at the bottom)."""
    try:
        text = log_file().read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-max(1, lines) :])


def clear() -> None:
    for extra in ("", ".1", ".2"):
        Path(f"{log_file()}{extra}").unlink(missing_ok=True)
