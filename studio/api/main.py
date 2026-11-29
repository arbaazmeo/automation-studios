"""The web server. The React interface (and you, in the browser) talk to these endpoints."""

import json
import logging
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from studio import __version__, autopilot, logs
from studio.api import (
    audio,
    captions,
    export_api,
    handoff_api,
    image_api,
    intelligence_api,
    maintenance_api,
    projects,
    publish_api,
    queue_api,
    rules_api,
    script_api,
    settings_api,
    system,
    timeline,
    voices,
    whisk_api,
)
from studio.config import check_env_file, ffmpeg_found, reload_settings, settings
from studio.effects import FX, MOTIONS, TEMPLATES, available_transitions
from studio.maintenance import LOW_DISK
from studio.media import detect_encoder
from studio.storage import free_space, is_disk_full, nice_size
from studio.text_styles import TEXT_EXTRAS, TEXT_STYLES
from studio.video_effects import VIDEO_EFFECTS

# The built React app (created by "npm run build" inside frontend/)
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

# Windows reads file types from the registry, which often doesn't know .apng:
# without this the animated stickers would be sent as "application/octet-stream"
mimetypes.add_type("image/apng", ".apng")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logs.setup()
    log.info("Automation Studios %s started", __version__)
    autopilot.recover()  # videos that were being made when the app closed carry on
    yield


app = FastAPI(title="Automation Studios", version=__version__, lifespan=lifespan)
app.include_router(projects.router)
app.include_router(voices.router)
app.include_router(captions.router)
app.include_router(audio.router)
app.include_router(settings_api.router)
app.include_router(timeline.router)
app.include_router(system.router)
app.include_router(export_api.router)
app.include_router(script_api.router)
app.include_router(image_api.router)
app.include_router(queue_api.router)
app.include_router(publish_api.router)
app.include_router(intelligence_api.router, prefix="/api/intelligence")
app.include_router(intelligence_api.router, prefix="/api/competitors", include_in_schema=False)
app.include_router(maintenance_api.router)
app.include_router(rules_api.router)
app.include_router(handoff_api.router)
app.include_router(whisk_api.router)

log = logging.getLogger("studio")


@app.exception_handler(Exception)
async def unexpected_error(request: Request, err: Exception) -> JSONResponse:
    """Anything that wasn't expected: say what went wrong instead of a bare "500"."""
    if is_disk_full(err):
        return JSONResponse(status_code=507, content={"detail": (
            "The drive is full (no space left on device): free up space, then try again"
        )})  # fmt: skip
    log.exception("Unexpected error in %s %s", request.method, request.url.path)
    if isinstance(err, PermissionError):
        detail = (
            f"Windows wouldn't let the app use a file: {err}. Close any program "
            "that has it open (a player, an editor), then try again"
        )
    else:
        detail = f"Something went wrong ({type(err).__name__}: {err})"
    return JSONResponse(status_code=500, content={"detail": detail[:600]})


@app.get("/api/health")
def health() -> dict:
    """A quick 'is everything OK?' check."""
    warnings = []
    # Notepad likes to save ".env" as ".env.txt", which the app can't see
    for wrong in (".env.txt", ".env.env"):
        if Path(wrong).is_file():
            warnings.append(
                f"Found '{wrong}': the app only reads a file named exactly '.env'. "
                "Copy its lines into .env, then delete it."
            )
    if not Path(".env").is_file():
        warnings.append("No API keys yet: add them on the Settings page.")
    warnings += check_env_file()
    free = free_space(settings.projects_dir)
    if free < LOW_DISK:
        warnings.append(
            f"Only {nice_size(free)} free on the drive your videos are saved on: free up space "
            "(Settings → Storage) before rendering."
        )
    reload_settings()  # pick up keys you just added, without restarting
    return {
        "warnings": warnings,
        "status": "ok",
        "version": __version__,
        "ffmpeg": ffmpeg_found(),
        # "qsv" = Intel graphics encode videos (fast), "x264" = the CPU does it
        "encoder": detect_encoder() if ffmpeg_found() else None,
        "keys": {
            "anthropic": bool(settings.anthropic_api_key),
            "gemini": bool(settings.gemini_api_key),
            "groq": bool(settings.groq_api_key),
            "youtube": bool(settings.youtube_api_key),
            "elevenlabs": bool(settings.elevenlabs_api_key),
        },
    }


@app.get("/api/effects")
def video_effects() -> list[dict]:
    """Effects you can put on part of the video (static, glitch, light leak…)."""
    return [e.model_dump() for e in VIDEO_EFFECTS]


@app.get("/api/text-styles")
def text_styles() -> list[dict]:
    """Templates for titles, lower-thirds and labels."""
    return [{**s.model_dump(), **TEXT_EXTRAS[s.name]} for s in TEXT_STYLES]


@app.get("/api/stickers")
def stickers() -> list[dict]:
    """Free emoji stickers (Twemoji, CC-BY 4.0); the pictures are under /api/sticker-files."""
    return json.loads((STICKERS / "stickers.json").read_text("utf-8"))


@app.get("/api/render-options")
def render_options() -> dict:
    """Everything you can choose from: transitions, camera motions, FX and templates."""
    return {
        "transitions": available_transitions(),
        "motions": MOTIONS,
        "fx": list(FX),
        "templates": [t.model_dump() for t in TEMPLATES],
    }


# The bundled caption fonts, so the page can show style previews in the real fonts
FONTS = Path(__file__).resolve().parents[2] / "assets" / "fonts"
app.mount("/api/fonts", StaticFiles(directory=FONTS), name="fonts")
STICKERS = Path(__file__).resolve().parents[2] / "assets" / "stickers"
app.mount("/api/sticker-files", StaticFiles(directory=STICKERS), name="stickers")


# Serve the dashboard at http://127.0.0.1:7870/ once it has been built.
# This must come last so it doesn't hide the /api routes above.
if FRONTEND_DIST.is_dir():
    app.mount("/", StaticFiles(directory=FRONTEND_DIST, html=True), name="frontend")
