"""API endpoints for the Voice Lab: all voices, previews, auto voice, cloning and design."""

import hashlib
import re
import shutil
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from studio import elevenlabs
from studio.api.projects import local_only
from studio.config import settings
from studio.elevenlabs import ElevenLabsError
from studio.media import MediaError, probe_duration
from studio.voice import ELEVEN_PREFIX, Voice, VoiceError, synthesize
from studio.voice_catalog import all_voices, detect_language, suggest_voices

router = APIRouter(prefix="/api/voices", tags=["voices"])

EDGE_ID = re.compile(r"^[a-z]{2,3}-[A-Za-z]{2,4}(-[A-Za-z]+)?-[A-Za-z]+Neural$")
DESIGN_ID = re.compile(r"^[A-Za-z0-9_-]{4,80}$")
SAMPLE_TYPES = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".webm"}

# A greeting per language for voice previews (anything else gets the English one)
PREVIEW_TEXT = {
    "en": "Hello! This is a preview of my voice for your next video.",
    "ur": "السلام علیکم! یہ آپ کی ویڈیو کے لیے میری آواز کا نمونہ ہے۔",
    "hi": "नमस्ते! यह आपके वीडियो के लिए मेरी आवाज़ का एक नमूना है।",
    "ar": "مرحباً! هذه عينة من صوتي لفيديو القادم.",
    "es": "¡Hola! Esta es una muestra de mi voz para tu próximo video.",
    "fr": "Bonjour ! Voici un aperçu de ma voix pour votre prochaine vidéo.",
    "de": "Hallo! Das ist eine Hörprobe meiner Stimme für dein nächstes Video.",
    "pt": "Olá! Esta é uma amostra da minha voz para o seu próximo vídeo.",
    "it": "Ciao! Questa è un'anteprima della mia voce per il tuo prossimo video.",
    "nl": "Hallo! Dit is een voorbeeld van mijn stem voor je volgende video.",
    "tr": "Merhaba! Bu, bir sonraki videon için sesimin bir örneği.",
    "ru": "Привет! Это пример моего голоса для вашего следующего видео.",
    "uk": "Привіт! Це зразок мого голосу для вашого наступного відео.",
    "pl": "Cześć! To próbka mojego głosu do twojego następnego filmu.",
    "zh": "你好！这是我为你下一个视频准备的声音示例。",
    "ja": "こんにちは！次の動画のための私の声のサンプルです。",
    "ko": "안녕하세요! 다음 영상을 위한 제 목소리 샘플입니다.",
    "id": "Halo! Ini adalah contoh suara saya untuk video Anda berikutnya.",
    "ms": "Helo! Ini ialah contoh suara saya untuk video anda yang seterusnya.",
    "vi": "Xin chào! Đây là mẫu giọng nói của tôi cho video tiếp theo của bạn.",
    "th": "สวัสดี! นี่คือตัวอย่างเสียงของฉันสำหรับวิดีโอถัดไปของคุณ",
    "fa": "سلام! این نمونه‌ای از صدای من برای ویدیوی بعدی شماست.",
    "bn": "নমস্কার! এটি আপনার পরবর্তী ভিডিওর জন্য আমার কণ্ঠের একটি নমুনা।",
    "ta": "வணக்கம்! இது உங்கள் அடுத்த வீடியோவுக்கான எனது குரலின் மாதிரி.",
    "te": "నమస్కారం! ఇది మీ తదుపరి వీడియో కోసం నా గొంతు నమూనా.",
    "pa": "ਸਤ ਸ੍ਰੀ ਅਕਾਲ! ਇਹ ਤੁਹਾਡੀ ਅਗਲੀ ਵੀਡੀਓ ਲਈ ਮੇਰੀ ਆਵਾਜ਼ ਦਾ ਨਮੂਨਾ ਹੈ।",
    "sw": "Habari! Huu ni mfano wa sauti yangu kwa video yako ijayo.",
    "el": "Γεια σας! Αυτό είναι ένα δείγμα της φωνής μου για το επόμενο βίντεό σας.",
    "he": "שלום! זו דוגמה של הקול שלי לסרטון הבא שלך.",
    "sv": "Hej! Det här är ett smakprov på min röst för din nästa video.",
}


class AutoRequest(BaseModel):
    text: str = Field(min_length=1, description="Your script, or a part of it")
    gender: str | None = Field(None, description="Male / Female, or empty for any")


class AutoResult(BaseModel):
    language: str | None
    language_name: str | None
    voices: list[Voice]


class DesignRequest(BaseModel):
    description: str = Field(min_length=20, max_length=1000)
    text: str | None = Field(None, max_length=1000, description="What the samples say")


class SaveDesignRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=1000)
    generated_id: str


def _eleven_error(err: ElevenLabsError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(err))


@router.get("")
async def list_voices(refresh: bool = False) -> list[Voice]:
    """Every voice: all Microsoft Edge voices, plus your ElevenLabs voices if a key is set."""
    voices = await all_voices(settings.cache_dir, refresh)
    if settings.elevenlabs_api_key:
        try:
            voices = elevenlabs.list_voices(settings.elevenlabs_api_key) + voices
        except ElevenLabsError:
            pass  # still show the free voices
    return voices


@router.post("/auto")
async def auto_voice(body: AutoRequest) -> AutoResult:
    """Find the script's language and suggest the voices that speak it best."""
    language = detect_language(body.text)
    if not language:
        return AutoResult(language=None, language_name=None, voices=[])
    voices = suggest_voices(await all_voices(settings.cache_dir), language, body.gender)
    name = voices[0].language.split(" (")[0] if voices else None
    return AutoResult(language=language, language_name=name, voices=voices[:6])


@router.get("/{voice_id}/preview")
async def preview_voice(voice_id: str, text: str | None = None) -> FileResponse:
    """A short sample of a voice (or of your own text). Made once, then reused."""
    if voice_id.startswith(ELEVEN_PREFIX):
        if not text:
            raise HTTPException(status_code=400, detail="Type a sentence to hear this voice")
    elif not EDGE_ID.match(voice_id):
        raise HTTPException(status_code=404, detail=f"Unknown voice '{voice_id}'")
    if text is not None:
        text = text.strip()[:400]
        if not text:
            raise HTTPException(status_code=400, detail="Type something for the voice to say")
    sample = text or PREVIEW_TEXT.get(voice_id.split("-")[0], PREVIEW_TEXT["en"])
    key = hashlib.sha1(f"{voice_id}|{sample}".encode()).hexdigest()[:16]
    path = settings.cache_dir / "voice_previews" / f"{key}.mp3"
    if not path.is_file():
        # made under another name, then put in place: two previews of the same voice and
        # text never see (or write) each other's half-finished file
        part = path.with_name(f"{path.stem}.{uuid.uuid4().hex[:8]}.part.mp3")
        try:
            await synthesize(sample, voice_id, part)
            part.replace(path)
        except (VoiceError, ElevenLabsError) as err:
            part.unlink(missing_ok=True)
            raise HTTPException(status_code=502, detail=str(err)) from None
        except Exception as err:
            part.unlink(missing_ok=True)
            raise HTTPException(
                status_code=502, detail=f"Voice service error: {type(err).__name__}: {err}"
            ) from None
    return FileResponse(path, media_type="audio/mpeg")


@router.post("/clone")
def clone_voice(
    name: Annotated[str, Form(min_length=1, max_length=80)],
    consent: Annotated[bool, Form(description="You own this voice or have permission")],
    files: Annotated[list[UploadFile], File(description="Clean recordings of the voice")],
    description: Annotated[str, Form()] = "",
    remove_noise: Annotated[bool, Form()] = True,
) -> Voice:
    """Make a copy of a voice from recordings. Only with the speaker's permission."""
    if not consent:
        raise HTTPException(
            status_code=400,
            detail="Please confirm this is your voice, or that you have the speaker's permission",
        )
    folder = settings.cache_dir / "clone_uploads" / uuid.uuid4().hex
    folder.mkdir(parents=True)
    try:
        samples = []
        for number, upload in enumerate(files, start=1):
            suffix = "." + (upload.filename or "").rsplit(".", 1)[-1].lower()
            if suffix not in SAMPLE_TYPES:
                raise HTTPException(status_code=400, detail=f"Not an audio file: {upload.filename}")
            path = folder / f"sample_{number}{suffix}"
            with open(path, "wb") as out:
                shutil.copyfileobj(upload.file, out)
            samples.append(path)
        return elevenlabs.clone_voice(
            settings.elevenlabs_api_key, name, samples, description, remove_noise
        )
    except ElevenLabsError as err:
        raise _eleven_error(err) from None
    finally:
        shutil.rmtree(folder, ignore_errors=True)


@router.post("/design")
def design_voice(body: DesignRequest) -> dict:
    """Three sample voices made from your description. Listen, then save the best one."""
    try:
        previews = elevenlabs.design_voice(settings.elevenlabs_api_key, body.description, body.text)
    except ElevenLabsError as err:
        raise _eleven_error(err) from None
    folder = settings.cache_dir / "voice_design"
    folder.mkdir(parents=True, exist_ok=True)
    result = []
    for preview in previews:
        if not DESIGN_ID.match(preview["id"]):
            continue
        (folder / f"{preview['id']}.mp3").write_bytes(preview["audio"])
        result.append({"id": preview["id"], "url": f"/api/voices/design/{preview['id']}.mp3"})
    return {"previews": result}


@router.get("/design/{generated_id}.mp3")
def design_sample(generated_id: str) -> FileResponse:
    path = settings.cache_dir / "voice_design" / f"{generated_id}.mp3"
    if not DESIGN_ID.match(generated_id) or not path.is_file():
        raise HTTPException(status_code=404, detail="Sample not found")
    return FileResponse(path, media_type="audio/mpeg")


@router.post("/design/save")
def save_designed(body: SaveDesignRequest) -> Voice:
    if not DESIGN_ID.match(body.generated_id):
        raise HTTPException(status_code=400, detail="Not a valid sample")
    try:
        return elevenlabs.save_designed_voice(
            settings.elevenlabs_api_key, body.name, body.description, body.generated_id
        )
    except ElevenLabsError as err:
        raise _eleven_error(err) from None


@router.delete("/{voice_id}")
def delete_voice(voice_id: str) -> dict:
    """Delete one of your ElevenLabs voices (the free voices can't be deleted)."""
    if not voice_id.startswith(ELEVEN_PREFIX):
        raise HTTPException(status_code=400, detail="Only your ElevenLabs voices can be deleted")
    try:
        elevenlabs.delete_voice(settings.elevenlabs_api_key, voice_id)
    except ElevenLabsError as err:
        raise _eleven_error(err) from None
    return {"deleted": voice_id}


class VoiceCheck(BaseModel):
    voice: str = Field(max_length=120)
    text: str = Field(min_length=1, max_length=6000)


@router.post("/check", dependencies=[Depends(local_only)])
async def check_voice(body: VoiceCheck) -> dict:
    """Speak this text with this voice and say exactly what happened, request by request.

    For finding out why a scene fails: paste the scene's text. Nothing is saved to a project;
    Microsoft voices need no key, and ElevenLabs voices are not used here (they cost credits)."""
    if body.voice.startswith(ELEVEN_PREFIX):
        raise HTTPException(
            status_code=400,
            detail="The voice check is for Microsoft voices: ElevenLabs voices cost credits",
        )
    folder = settings.cache_dir / "voice_check"
    path = folder / f"{uuid.uuid4().hex[:10]}.mp3"
    trace: list[dict] = []
    try:
        await synthesize(body.text, body.voice, path, trace=trace)
        try:
            seconds: float | None = round(probe_duration(path), 1)
        except MediaError:
            seconds = None
        return {"ok": True, "problem": "", "seconds": seconds, "fragments": trace}
    except (VoiceError, ElevenLabsError) as err:
        return {"ok": False, "problem": str(err), "seconds": None, "fragments": trace}
    finally:
        for stray in folder.glob(f"{path.stem}*"):
            stray.unlink(missing_ok=True)
