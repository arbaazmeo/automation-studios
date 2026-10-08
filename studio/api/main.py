"""The web server. The React interface (and you, in the browser) talk to these endpoints."""

from fastapi import FastAPI

from studio import __version__
from studio.config import ffmpeg_found, settings

app = FastAPI(title="Automation Studios", version=__version__)


@app.get("/api/health")
def health() -> dict:
    """A quick 'is everything OK?' check."""
    return {
        "status": "ok",
        "version": __version__,
        "ffmpeg": ffmpeg_found(),
        "keys": {
            "anthropic": bool(settings.anthropic_api_key),
            "gemini": bool(settings.gemini_api_key),
            "groq": bool(settings.groq_api_key),
            "youtube": bool(settings.youtube_api_key),
        },
    }
