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
    "cloudflare": "CLOUDFLARE_API_KEY",
    "cloudflare_account": "CLOUDFLARE_ACCOUNT_ID",
    "pollinations": "POLLINATIONS_API_KEY",
}
SETTING = {"cloudflare_account": "cloudflare_account_id"}  # the rest: <name>_api_key


class KeyChanges(BaseModel):
    """Only the keys you send are changed. An empty value removes that key."""

    anthropic: str | None = Field(None, max_length=300)
    gemini: str | None = Field(None, max_length=300)
    groq: str | None = Field(None, max_length=300)
    elevenlabs: str | None = Field(None, max_length=300)
    youtube: str | None = Field(None, max_length=300)
    cloudflare: str | None = Field(None, max_length=300)
    cloudflare_account: str | None = Field(None, max_length=100)
    pollinations: str | None = Field(None, max_length=300)


class FreeMode(BaseModel):
    free_only: bool


def key_status() -> dict[str, bool]:
    return {
        short: bool(getattr(settings, SETTING.get(short, f"{short}_api_key"))) for short in KEYS
    }


def write_env(changes: dict[str, str]) -> None:
    """Set these NAME=value lines in .env (keeping everything else as it is)."""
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
    write_env(changes)
    if "POLLINATIONS_API_KEY" in changes:  # a new key: try it again
        from studio import image_studio

        image_studio._key_without_budget[0] = False
    return key_status()


@router.get("/free-mode")
def get_free_mode() -> FreeMode:
    reload_settings()
    return FreeMode(free_only=settings.free_only)


@router.put("/free-mode")
def set_free_mode(body: FreeMode) -> FreeMode:
    """Free mode: the AI tools only use free services (never charged)."""
    write_env({"STUDIO_FREE_ONLY": "true" if body.free_only else "false"})
    return FreeMode(free_only=settings.free_only)
