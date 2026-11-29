"""App settings, read from environment variables and the .env file."""

import re
import shutil
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8-sig", extra="ignore"
    )

    # Where the web app listens
    host: str = Field("127.0.0.1", validation_alias="STUDIO_HOST")
    port: int = Field(7870, validation_alias="STUDIO_PORT")

    # Where video projects are stored
    projects_dir: Path = Field(Path("projects"), validation_alias="STUDIO_PROJECTS_DIR")
    # Where the problems log is kept (logs/studio.log)
    logs_dir: Path = Field(Path("logs"), validation_alias="STUDIO_LOGS_DIR")
    # The list of videos waiting to be made (Batch & Autopilot)
    queue_db: Path = Field(Path("queue.db"), validation_alias="STUDIO_QUEUE_DB")
    # Re-creatable files such as voice previews
    cache_dir: Path = Field(Path(".cache"), validation_alias="STUDIO_CACHE_DIR")

    # API keys (empty until you add them to .env)
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    groq_api_key: str = ""
    youtube_api_key: str = ""
    youtube_client_id: str = ""  # publishing: your own Google "OAuth client"
    youtube_client_secret: str = ""
    elevenlabs_api_key: str = ""  # voice cloning and voice design
    cloudflare_api_key: str = ""  # an API token: free AI pictures (Workers AI)
    cloudflare_account_id: str = ""
    pollinations_api_key: str = ""  # optional: free key from enter.pollinations.ai

    # An OpenAI-compatible AI gateway (OmniRoute, LiteLLM, OpenRouter...): scripts, prompts,
    # and optionally pictures go through it. The key is optional for local gateways.
    gateway_url: str = Field(
        "", validation_alias="STUDIO_GATEWAY_URL"
    )  # e.g. http://localhost:20128/v1
    gateway_api_key: str = Field("", validation_alias="GATEWAY_API_KEY")
    gateway_model: str = Field("auto", validation_alias="STUDIO_GATEWAY_MODEL")
    gateway_images: bool = Field(False, validation_alias="STUDIO_GATEWAY_IMAGES")
    gateway_image_model: str = Field("", validation_alias="STUDIO_GATEWAY_IMAGE_MODEL")

    # Google Whisk (through the browser extension) draws all the pictures
    use_whisk: bool = Field(False, validation_alias="STUDIO_USE_WHISK")

    # Free mode: only ever use free services (Groq, Gemini's free tier, Cloudflare,
    # Pollinations), never paid ones like Claude or Gemini's image model
    free_only: bool = Field(False, validation_alias="STUDIO_FREE_ONLY")

    # AI script writer: Claude first, Gemini when Claude isn't set up or fails
    claude_model: str = Field("claude-opus-5-5", validation_alias="STUDIO_CLAUDE_MODEL")
    # Text models for the Script Writer. The backup is tried when the main model is not
    # available to the account (404) or its free limit is used up; empty = no backup.
    # Providers retire models now and then: Settings > "AI models" tests what your key can use.
    gemini_model: str = Field("gemini-3.8-flash", validation_alias="STUDIO_GEMINI_MODEL")
    gemini_backup_model: str = Field(
        "gemini-2.5-flash", validation_alias="STUDIO_GEMINI_BACKUP_MODEL"
    )
    groq_model: str = Field("openai/gpt-oss-120b", validation_alias="STUDIO_GROQ_MODEL")
    groq_backup_model: str = Field(
        "openai/gpt-oss-20b", validation_alias="STUDIO_GROQ_BACKUP_MODEL"
    )
    cloudflare_image_model: str = Field(
        "@cf/black-forest-labs/flux-1-schnell", validation_alias="STUDIO_CLOUDFLARE_IMAGE_MODEL"
    )
    # Image Studio: Gemini's image model, and where saved characters / styles live
    image_model: str = Field("gemini-3.1-flash-image", validation_alias="STUDIO_IMAGE_MODEL")
    library_dir: Path = Field(Path("library"), validation_alias="STUDIO_LIBRARY_DIR")


def ffmpeg_found() -> bool:
    """True if the ffmpeg program can be found on this computer."""
    return shutil.which("ffmpeg") is not None


KNOWN_NAMES = {
    "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GROQ_API_KEY", "YOUTUBE_API_KEY",
    "ELEVENLABS_API_KEY", "CLOUDFLARE_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "STUDIO_FREE_ONLY",
    "POLLINATIONS_API_KEY", "STUDIO_USE_WHISK", "STUDIO_QUEUE_DB", "STUDIO_LOGS_DIR",
    "STUDIO_GATEWAY_URL", "GATEWAY_API_KEY", "YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET",
    "STUDIO_GATEWAY_MODEL", "STUDIO_GATEWAY_IMAGES", "STUDIO_GATEWAY_IMAGE_MODEL",
    "STUDIO_GROQ_MODEL", "STUDIO_CLOUDFLARE_IMAGE_MODEL", "STUDIO_GROQ_BACKUP_MODEL",
    "STUDIO_GEMINI_BACKUP_MODEL",
    "STUDIO_HOST", "STUDIO_PORT", "STUDIO_PROJECTS_DIR", "STUDIO_CACHE_DIR",
    "STUDIO_VIDEO_ENCODER", "STUDIO_CLAUDE_MODEL", "STUDIO_GEMINI_MODEL",
    "STUDIO_IMAGE_MODEL", "STUDIO_LIBRARY_DIR",
}  # fmt: skip


def reload_settings() -> None:
    """Read .env again, so new API keys work without restarting the app."""
    fresh = Settings()
    for name in Settings.model_fields:
        setattr(settings, name, getattr(fresh, name))


def check_env_file(path: Path = Path(".env")) -> list[str]:
    """Find common mistakes in .env. Messages name the settings, never their values."""
    if not path.is_file():
        return []
    problems = []
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            problems.append(f".env line {number} has no '=' (it should look like NAME=value)")
            continue
        name, value = (part.strip() for part in line.split("=", 1))
        if name.upper() not in KNOWN_NAMES:
            squashed = re.sub(r"[^A-Z]", "", name.upper())  # "Groq api-key" → "GROQAPIKEY"
            close = sorted(k for k in KNOWN_NAMES if k.replace("_", "") == squashed)
            hint = f" Did you mean {close[0]}?" if close else ""
            problems.append(f".env line {number}: unknown name '{name}'.{hint}")
        # Two settings stuck together on one line, e.g. "...abcGROQ_API_KEY=gsk..."
        joined = re.search(r"([A-Z]+_API_KEY|STUDIO_[A-Z_]+)\s*=", value)
        if joined:
            problems.append(
                f".env line {number}: '{name}' and '{joined.group(1)}' are on the same line. "
                f"Put {joined.group(1)} on its own line."
            )
        if " " in value.strip("'\""):
            problems.append(f".env line {number}: the value of {name} contains a space")
    return problems


settings = Settings()
