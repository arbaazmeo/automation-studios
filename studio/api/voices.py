"""API endpoints for listing and previewing voices."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from studio.config import settings
from studio.voice import VOICES, Voice, synthesize

router = APIRouter(prefix="/api/voices", tags=["voices"])

PREVIEW_TEXT = {
    "ur": "السلام علیکم! یہ آپ کی ویڈیو کے لیے میری آواز کا نمونہ ہے۔",
    "hi": "नमस्ते! यह आपके वीडियो के लिए मेरी आवाज़ का एक नमूना है।",
}
DEFAULT_PREVIEW = "Hello! This is a preview of my voice for your next video."


@router.get("")
def list_voices() -> list[Voice]:
    return VOICES


@router.get("/{voice_id}/preview")
async def preview_voice(voice_id: str) -> FileResponse:
    """A short sample of the voice. Made once, then reused from the cache."""
    if voice_id not in {v.id for v in VOICES}:
        raise HTTPException(status_code=404, detail=f"Unknown voice '{voice_id}'")

    path = settings.cache_dir / "voice_previews" / f"{voice_id}.mp3"
    if not path.is_file():
        text = PREVIEW_TEXT.get(voice_id.split("-")[0], DEFAULT_PREVIEW)
        try:
            await synthesize(text, voice_id, path)
        except Exception as err:
            path.unlink(missing_ok=True)
            raise HTTPException(status_code=502, detail=f"Voice service error: {err}") from None
    return FileResponse(path, media_type="audio/mpeg")
