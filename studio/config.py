"""App settings, read from environment variables and the .env file."""

import shutil
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Where the web app listens
    host: str = Field("127.0.0.1", validation_alias="STUDIO_HOST")
    port: int = Field(7870, validation_alias="STUDIO_PORT")

    # Where video projects are stored
    projects_dir: Path = Field(Path("projects"), validation_alias="STUDIO_PROJECTS_DIR")
    # Re-creatable files such as voice previews
    cache_dir: Path = Field(Path(".cache"), validation_alias="STUDIO_CACHE_DIR")

    # API keys (empty until you add them to .env)
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    groq_api_key: str = ""
    youtube_api_key: str = ""


def ffmpeg_found() -> bool:
    """True if the ffmpeg program can be found on this computer."""
    return shutil.which("ffmpeg") is not None


settings = Settings()
