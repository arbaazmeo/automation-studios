"""API endpoints for the Settings page: add or change API keys without editing files.

Keys are written to the .env file on this computer. The app never sends a key back
to the page: it only says whether each one is set.
"""

import json
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from studio import ai_models
from studio.api.projects import local_only
from studio.config import reload_settings, settings
from studio.net import USER_AGENT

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
    "gateway": "GATEWAY_API_KEY",
    "youtube_client_id": "YOUTUBE_CLIENT_ID",
    "youtube_client_secret": "YOUTUBE_CLIENT_SECRET",
}
SETTING = {  # the rest: <name>_api_key
    "cloudflare_account": "cloudflare_account_id",
    "youtube_client_id": "youtube_client_id",
    "youtube_client_secret": "youtube_client_secret",
}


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
    gateway: str | None = Field(None, max_length=300)
    youtube_client_id: str | None = Field(None, max_length=300)
    youtube_client_secret: str | None = Field(None, max_length=300)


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


# ---------------------------------------------------------------- AI gateway (OmniRoute...)


class GatewayView(BaseModel):
    url: str = ""
    model: str = "auto"
    images: bool = False
    image_model: str = ""
    key_set: bool = False


class GatewayChanges(BaseModel):
    url: str = Field("", max_length=300)
    model: str = Field("auto", max_length=120)
    images: bool = False
    image_model: str = Field("", max_length=120)


def _gateway_view() -> GatewayView:
    return GatewayView(
        url=settings.gateway_url, model=settings.gateway_model, images=settings.gateway_images,
        image_model=settings.gateway_image_model, key_set=bool(settings.gateway_api_key),
    )  # fmt: skip


@router.get("/gateway", dependencies=[Depends(local_only)])
def get_gateway() -> GatewayView:
    reload_settings()
    return _gateway_view()


@router.put("/gateway", dependencies=[Depends(local_only)])
def set_gateway(body: GatewayChanges) -> GatewayView:
    """Where the AI tools find your OpenAI-compatible gateway (its key: with the other keys)."""
    url = body.url.strip().rstrip("/")
    if url and not re.match(r"^https?://[^\s/]+(/\S*)?$", url):
        raise HTTPException(
            status_code=400, detail="The address must start with http:// or https://"
        )
    for value in (body.model, body.image_model):
        if re.search(r"\s", value.strip()):
            raise HTTPException(status_code=400, detail="Model names can't contain spaces")
    write_env({
        "STUDIO_GATEWAY_URL": url,
        "STUDIO_GATEWAY_MODEL": body.model.strip() or "auto",
        "STUDIO_GATEWAY_IMAGES": "true" if body.images else "false",
        "STUDIO_GATEWAY_IMAGE_MODEL": body.image_model.strip(),
    })  # fmt: skip
    return _gateway_view()


@router.post("/gateway/test", dependencies=[Depends(local_only)])
def test_gateway() -> dict:
    """Ask the gateway for its model list: shows whether the address and key work."""
    reload_settings()
    if not settings.gateway_url:
        raise HTTPException(status_code=400, detail="Enter the gateway's address first")
    headers = {"User-Agent": USER_AGENT}
    if settings.gateway_api_key:
        headers["Authorization"] = f"Bearer {settings.gateway_api_key}"
    request = urllib.request.Request(settings.gateway_url.rstrip("/") + "/models", headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            data = json.loads(response.read())
    except urllib.error.HTTPError as err:
        hint = " (check the key)" if err.code in (401, 403) else ""
        raise HTTPException(
            status_code=400, detail=f"The gateway answered {err.code}{hint}"
        ) from None
    except (urllib.error.URLError, TimeoutError, ValueError, OSError) as err:
        raise HTTPException(status_code=400, detail=f"Can't reach the gateway: {err}") from None
    models = [m.get("id", "") for m in data.get("data", []) if isinstance(m, dict)]
    return {"ok": True, "models": len(models), "examples": models[:8]}


# ---------------------------------------------------------------- AI text models (Groq, Gemini)

_MODEL_ID = re.compile(r"^[A-Za-z0-9@._:/-]{1,100}$")


class ModelPair(BaseModel):
    model: str = Field(max_length=100)
    backup: str = Field("", max_length=100, description="Tried when the main model can't answer")


class AiModels(BaseModel):
    groq: ModelPair
    gemini: ModelPair


class AiTest(BaseModel):
    provider: Literal["groq", "gemini"]
    probe: bool = True  # also send each model a tiny real request (a few tokens)


def _ai_models() -> AiModels:
    return AiModels(
        groq=ModelPair(model=settings.groq_model, backup=settings.groq_backup_model),
        gemini=ModelPair(model=settings.gemini_model, backup=settings.gemini_backup_model),
    )


@router.get("/ai-models", dependencies=[Depends(local_only)])
def get_ai_models() -> AiModels:
    reload_settings()
    return _ai_models()


@router.put("/ai-models", dependencies=[Depends(local_only)])
def set_ai_models(body: AiModels) -> AiModels:
    """Which models the Script Writer asks Groq and Gemini for (the keys are separate)."""
    changes = {}
    for name, pair in (("GROQ", body.groq), ("GEMINI", body.gemini)):
        main, backup = pair.model.strip(), pair.backup.strip()
        if not _MODEL_ID.match(main) or (backup and not _MODEL_ID.match(backup)):
            raise HTTPException(
                status_code=400,
                detail=f"A {name.title()} model name can only use letters, numbers and . _ : / @ -",
            )
        changes[f"STUDIO_{name}_MODEL"] = main
        changes[f"STUDIO_{name}_BACKUP_MODEL"] = backup
    write_env(changes)
    return _ai_models()


@router.post("/ai-models/test", dependencies=[Depends(local_only)])
def test_ai_models(body: AiTest) -> dict:
    """Ask Groq or Gemini what this key can use: nothing is saved, the key is never shown."""
    reload_settings()
    return ai_models.check(body.provider, probe=body.probe)
