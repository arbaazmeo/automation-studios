"""API endpoints for the Settings page: add or change API keys without editing files.

Keys are written to the .env file on this computer. The app never sends a key back
to the page: it only says whether each one is set.
"""

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from studio.config import reload_settings, settings

router = APIRouter(prefix="/api/settings", tags=["settings"])

ENV_FILE = Path(".env")
KEYS = {
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "groq": "GROQ_API_KEY",
    "elevenlabs": "ELEVENLABS_API_KEY",
    "youtube": "YOUTUBE_API_KEY",
}


class KeyChanges(BaseModel):
    """Only the keys you send are changed. An empty value removes that key."""

    anthropic: str | None = Field(None, max_length=300)
    gemini: str | None = Field(None, max_length=300)
    groq: str | None = Field(None, max_length=300)
    elevenlabs: str | None = Field(None, max_length=300)
    youtube: str | None = Field(None, max_length=300)


def key_status() -> dict[str, bool]:
    return {short: bool(getattr(settings, f"{short}_api_key")) for short in KEYS}


@router.get("/keys")
def get_keys() -> dict[str, bool]:
    """Which API keys are set (never the keys themselves)."""
    reload_settings()
    return key_status()


@router.put("/keys")
def set_keys(body: KeyChanges) -> dict[str, bool]:
    changes = {KEYS[k]: v.strip() for k, v in body.model_dump(exclude_none=True).items()}
    for name, value in changes.items():
        if re.search(r"\s", value):
            raise HTTPException(status_code=400, detail=f"{name} can't contain spaces")
    lines = ENV_FILE.read_text("utf-8-sig").splitlines() if ENV_FILE.is_file() else []
    done = set()
    for i, line in enumerate(lines):
        name = line.split("=", 1)[0].strip().upper()
        if "=" in line and name in changes and not line.lstrip().startswith("#"):
            lines[i] = f"{name}={changes[name]}"
            done.add(name)
    lines += [f"{name}={value}" for name, value in changes.items() if name not in done]
    ENV_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    reload_settings()
    return key_status()
