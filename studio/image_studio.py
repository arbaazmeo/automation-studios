"""Image Studio: a picture for every scene, in one consistent look (Whisk-style).

You keep characters, places and art styles in a library as reference pictures. A
project's "look" picks some: up to 3 characters, a setting and a style, plus the style
in words. Every scene is then drawn by Gemini's image model from its picture prompt
with those references, so the whole video looks like one piece. Candidates are kept;
you approve one per scene (it becomes the scene's picture), or let "Make all" do it.
"""

import base64
import json
import mimetypes
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from studio import whisk
from studio.config import settings
from studio.models import AspectRatio, ImageLook, Project
from studio.net import USER_AGENT, error_detail
from studio.projects import ProjectStore
from studio.rules import SAFE_RULES, SAFE_SHORT, clean_prompt, found_blocked

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
BACKUP_MODEL = "gemini-2.5-flash-image"  # when the account can't use the newer model
AI_FOLDER = "images/ai"
PICTURE_TYPES = {".png", ".jpg", ".jpeg", ".webp"}
KIND = Literal["subject", "scene", "style"]


class ImageError(Exception):
    """A picture couldn't be made (no key, refused, network...)."""


# ---------------------------------------------------------------- the library


class Reference(BaseModel):
    id: str
    kind: KIND
    name: str = Field(max_length=80)
    notes: str = Field("", max_length=500, description="What matters about it, in words")
    file: str  # inside the library's refs folder


def library() -> Path:
    folder = settings.library_dir
    (folder / "refs").mkdir(parents=True, exist_ok=True)
    return folder


def load_refs() -> list[Reference]:
    index = library() / "refs.json"
    if not index.is_file():
        return []
    return [Reference(**r) for r in json.loads(index.read_text("utf-8"))]


def _save_refs(refs: list[Reference]) -> None:
    data = json.dumps([r.model_dump() for r in refs], indent=1, ensure_ascii=False)
    (library() / "refs.json").write_text(data, "utf-8")


def add_ref(kind: KIND, name: str, notes: str, data: bytes, suffix: str) -> Reference:
    suffix = suffix.lower()
    if suffix not in PICTURE_TYPES:
        raise ImageError("Use a PNG, JPG or WEBP picture")
    if len(data) > 15_000_000:
        raise ImageError("That picture is too big (15 MB at most)")
    ref = Reference(id=uuid.uuid4().hex[:10], kind=kind, name=name.strip() or kind, notes=notes,
                    file=f"{uuid.uuid4().hex[:12]}{suffix}")  # fmt: skip
    (library() / "refs" / ref.file).write_bytes(data)
    _save_refs([*load_refs(), ref])
    return ref


def delete_ref(ref_id: str) -> None:
    refs = load_refs()
    gone = [r for r in refs if r.id == ref_id]
    if not gone:
        raise ImageError("No such reference")
    (library() / "refs" / gone[0].file).unlink(missing_ok=True)
    _save_refs([r for r in refs if r.id != ref_id])


# ---------------------------------------------------------------- talking to Gemini


def _image_part(path: Path) -> dict:
    mime = mimetypes.guess_type(path.name)[0] or "image/png"
    return {"inlineData": {"mimeType": mime, "data": base64.b64encode(path.read_bytes()).decode()}}


def call_gemini(model: str, body: dict) -> dict:
    """One generateContent request (replaced by a fake in the tests)."""
    request = urllib.request.Request(
        API.format(model=model), data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "x-goog-api-key": settings.gemini_api_key,
                 "User-Agent": USER_AGENT},
    )  # fmt: skip
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")
        if err.code == 404:
            raise ModelMissing(detail) from None
        if err.code in (400, 401, 403) and "API_KEY" in detail:
            raise ImageError("Gemini didn't accept your API key: check it in Settings") from None
        if err.code == 429:
            raise ImageError(quota_message(detail)) from None
        raise ImageError(f"Gemini error ({err.code}): {error_detail(detail)}") from None
    except (urllib.error.URLError, TimeoutError):
        raise ImageError("Can't reach Gemini: check your internet connection") from None


NO_QUOTA = (
    "Your Gemini API key has no allowance for picture models. Google's free API tier "
    "doesn't include them, and the Gemini app's Pro plan doesn't pay for the API: turn on "
    "billing for this key in Google AI Studio (Dashboard → Billing), or switch on Free "
    "mode on the Settings page to draw with Cloudflare / Pollinations instead."
)


def quota_message(detail: str) -> str:
    """A 429 from Gemini: "no allowance at all" (free tier) or "too fast, wait"."""
    text = detail.lower()
    if "limit: 0" in text or "free_tier" in text or "freetier" in text:
        return NO_QUOTA
    return (
        f"Gemini's limit for now is reached: wait a minute and try again ({error_detail(detail)})"
    )


class ModelMissing(ImageError):
    pass


def _picture_from(answer: dict) -> tuple[bytes, str]:
    """The image in Gemini's answer, or a plain-words reason why there isn't one."""
    blocked = answer.get("promptFeedback", {}).get("blockReason")
    if blocked:
        raise ImageError("Gemini refused this prompt (safety). Try describing it differently.")
    for candidate in answer.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            data = part.get("inlineData") or part.get("inline_data")
            if data and data.get("data"):
                return base64.b64decode(data["data"]), data.get("mimeType", "image/png")
        reason = candidate.get("finishReason", "")
        if "SAFETY" in reason or "PROHIBITED" in reason:
            raise ImageError("Gemini refused this picture (safety). Try a different prompt.")
    raise ImageError("Gemini sent no picture back: try again")


def _gemini(parts: list[dict], aspect: AspectRatio) -> tuple[bytes, str]:
    body = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "responseModalities": ["IMAGE"],
            "imageConfig": {"aspectRatio": aspect},
        },
    }
    try:
        return _picture_from(call_gemini(settings.image_model, body))
    except ModelMissing:
        if settings.image_model == BACKUP_MODEL:
            raise ImageError(f"Gemini doesn't know the model {BACKUP_MODEL}") from None
        return _picture_from(call_gemini(BACKUP_MODEL, body))


# Free picture services. They draw from words only (no reference pictures), so the
# references' names and notes go into the prompt instead.
SIZES = {"16:9": (1344, 768), "9:16": (768, 1344), "1:1": (1024, 1024)}


class ServiceError(ImageError):
    """A service answered with an error (`code`); `wait` = seconds it asks us to wait."""

    def __init__(self, message: str, code: int, wait: float | None = None):
        super().__init__(message)
        self.code, self.wait = code, wait


def retry_after(detail: str, headers) -> float | None:
    """How long a busy service asks us to wait ("Retry after 45s" or a Retry-After header)."""
    found = re.search(r"retry after (\d+(?:\.\d+)?)\s*s", detail, re.IGNORECASE)
    if found:
        return float(found.group(1))
    try:
        return float(headers.get("Retry-After")) if headers and headers.get("Retry-After") else None
    except (TypeError, ValueError):
        return None


def fetch(request: urllib.request.Request, service: str) -> tuple[bytes, str]:
    """Download an answer: (bytes, content type). Replaced by a fake in the tests."""
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            return response.read(), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as err:
        detail = error_detail(err.read(), limit=300)
        wait = retry_after(detail, err.headers)
        if err.code == 401:
            raise ServiceError(
                f"{service} didn't accept your key: check it in Settings", 401
            ) from None
        if err.code in (402, 429, 503) and wait is not None:
            raise ServiceError(f"{service} is busy: {detail}", err.code, wait) from None
        if err.code == 429:
            raise ServiceError(f"{service}'s free limit is used up for now", 429) from None
        raise ServiceError(f"{service} error ({err.code}): {detail}", err.code) from None
    except (urllib.error.URLError, TimeoutError):
        raise ImageError(f"Can't reach {service}: check your internet connection") from None


def _cloudflare(prompt: str, aspect: AspectRatio) -> tuple[bytes, str]:
    """Cloudflare Workers AI (FLUX schnell): a free daily allowance with a free account."""
    w, h = SIZES[aspect]
    url = (
        f"https://api.cloudflare.com/client/v4/accounts/{settings.cloudflare_account_id}"
        f"/ai/run/{settings.cloudflare_image_model}"
    )
    body = {"prompt": prompt[:2000], "width": w, "height": h, "num_steps": 8}
    request = urllib.request.Request(
        url, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": USER_AGENT,
                 "Authorization": f"Bearer {settings.cloudflare_api_key}"},
    )  # fmt: skip
    data, kind = fetch(request, "Cloudflare")
    if kind.startswith("image/"):  # some models send the picture itself
        return data, kind
    try:
        answer = json.loads(data)
        return base64.b64decode(answer["result"]["image"]), "image/jpeg"
    except (ValueError, KeyError, TypeError):
        raise ImageError("Cloudflare sent no picture back: try again") from None


def _gateway(prompt: str, aspect: AspectRatio) -> tuple[bytes, str]:
    """An OpenAI-compatible gateway's /images/generations (OmniRoute, LiteLLM...)."""
    w, h = SIZES[aspect]
    body = {
        "model": settings.gateway_image_model, "prompt": prompt[:3000], "n": 1,
        "size": f"{w}x{h}", "response_format": "b64_json",
    }  # fmt: skip
    headers = {"Content-Type": "application/json", "User-Agent": USER_AGENT}
    if settings.gateway_api_key:
        headers["Authorization"] = f"Bearer {settings.gateway_api_key}"
    url = settings.gateway_url.rstrip("/") + "/images/generations"
    data, kind = fetch(
        urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers=headers),
        "Gateway",
    )
    if kind.startswith("image/"):
        return data, kind
    try:
        item = json.loads(data)["data"][0]
        if item.get("b64_json"):
            return base64.b64decode(item["b64_json"]), "image/png"
        if item.get("url"):
            return fetch(
                urllib.request.Request(item["url"], headers={"User-Agent": USER_AGENT}), "Gateway"
            )
    except (ValueError, KeyError, IndexError, TypeError):
        pass
    raise ImageError("The gateway sent no picture back: check the picture model name")


POLLINATIONS_KEYED = "https://gen.pollinations.ai/image/{prompt}"  # needs a (free) key
POLLINATIONS_FREE = "https://image.pollinations.ai/prompt/{prompt}"  # no key: 1 picture / 45 s
FREE_GAP = 46.0  # seconds between pictures without a key
_pollinations_turn = threading.Lock()  # one Pollinations picture at a time
_pollinations_last = [0.0]
_key_without_budget = [False]  # set when the key couldn't pay; reset when keys are saved


def short_prompt(words: str, limit: int = 600) -> str:
    """One line, no slashes: free services take the prompt inside the web address."""
    text = " ".join(words.replace("/", " ").replace("\n", ". ").split())
    return text[:limit]


def _pollinations(prompt: str, aspect: AspectRatio) -> tuple[bytes, str]:
    """Pollinations.ai: free. Without a key it allows one picture every 45 seconds per
    computer, so pictures wait their turn (and wait again when it says "retry after")."""
    w, h = SIZES[aspect]
    text = urllib.parse.quote(short_prompt(prompt), safe="")
    keyed = bool(settings.pollinations_api_key) and not _key_without_budget[0]
    with _pollinations_turn:
        for attempt in range(4):
            address = POLLINATIONS_KEYED if keyed else POLLINATIONS_FREE
            headers = {"User-Agent": USER_AGENT}
            if keyed:
                headers["Authorization"] = f"Bearer {settings.pollinations_api_key}"
            if not keyed:  # keep the free pace
                pause = _pollinations_last[0] + FREE_GAP - time.monotonic()
                if pause > 0:
                    sleep(pause)
            seed = uuid.uuid4().int % 1_000_000
            url = (
                address.format(prompt=text)
                + f"?width={w}&height={h}&seed={seed}&nologo=true&model=flux&safe=true"
            )
            try:
                data, kind = fetch(urllib.request.Request(url, headers=headers), "Pollinations")
            except ServiceError as err:
                _pollinations_last[0] = time.monotonic()
                if keyed and err.code in (401, 402) and err.wait is None:
                    # the key can't pay (no budget on the key, empty wallet, wrong key):
                    # carry on with the free keyless address instead of failing
                    _key_without_budget[0] = True
                    keyed = False
                    continue
                if err.wait is None or attempt == 3:
                    raise
                sleep(min(err.wait + 1, 120))  # it told us how long: wait, then try again
                continue
            _pollinations_last[0] = time.monotonic()
            if kind.startswith("image/") and len(data) >= 1000:
                return data, kind
            raise ImageError("Pollinations sent no picture back: try again")
    raise ImageError("Pollinations is busy: try again in a few minutes")


def sleep(seconds: float) -> None:
    """(Replaced in the tests, so they don't really wait.)"""
    time.sleep(seconds)


def services(needs_picture_input: bool = False) -> list[str]:
    """The picture services to try, in order. Free mode never uses Gemini's paid model."""
    if settings.use_whisk and not needs_picture_input:
        return ["Whisk"]  # your own Whisk plan draws everything, with no other service
    found = []
    if settings.gateway_images and settings.gateway_url and settings.gateway_image_model:
        if not needs_picture_input:
            found.append("Gateway")
    if settings.gemini_api_key and not settings.free_only:
        found.append("Gemini")
    if not needs_picture_input:
        if settings.cloudflare_api_key and settings.cloudflare_account_id:
            found.append("Cloudflare")
        found.append("Pollinations")  # needs nothing, always there as the last try
    return found


def draw(
    parts: list[dict], aspect: AspectRatio, needs_picture_input: bool = False
) -> tuple[bytes, str]:
    """Draw with the first service that works; the others are tried if one fails."""
    chain = services(needs_picture_input)
    if not chain:
        raise ImageError(
            "Restyling a picture needs Gemini's image model (paid): it's off in free mode"
            if settings.free_only else "Add your Gemini API key on the Settings page first"
        )  # fmt: skip
    words = "\n".join(p["text"] for p in parts if "text" in p)
    errors = []
    for service in chain:
        try:
            if service == "Whisk":
                try:
                    return whisk.draw(whisk.compact_prompt(parts), aspect)
                except whisk.WhiskError as err:
                    raise ImageError(str(err)) from None
            if service == "Gateway":
                return _gateway(words, aspect)
            if service == "Gemini":
                return _gemini(parts, aspect)
            if service == "Cloudflare":
                return _cloudflare(words, aspect)
            return _pollinations(words, aspect)
        except ImageError as err:
            errors.append(f"{service}: {err}")
    raise ImageError(" · ".join(errors))


# ---------------------------------------------------------------- one scene


def scene_prompt(project: Project, index: int) -> str:
    scene = project.scenes[index]
    text = scene.image_prompt.strip() or f"An illustration of: {scene.text.strip()}"
    return clean_prompt(text)  # never a word from your block list


def _quote(text: str, limit: int = 300) -> str:
    text = " ".join(text.split())
    return f"\u201c{text[:limit]}{'…' if len(text) > limit else ''}\u201d"


def voice_context(project: Project, index: int) -> str:
    """Where this picture sits in the story: what the narrator says during it, just
    before and just after. Keeps the pictures in step with the voice, in order."""
    scenes = project.scenes
    lines = [f"This is picture {index + 1} of {len(scenes)} of one continuous video."]
    if index > 0 and scenes[index - 1].text.strip():
        lines.append(f"The narrator has just said: {_quote(scenes[index - 1].text, 200)}")
    if scenes[index].text.strip():
        lines.append(f"While this picture is on screen the narrator says: "
                     f"{_quote(scenes[index].text)}")  # fmt: skip
    if index + 1 < len(scenes) and scenes[index + 1].text.strip():
        lines.append(f"Next the narrator will say: {_quote(scenes[index + 1].text, 200)}")
    lines.append("Show exactly what is being said now, as the next shot of the same story.")
    return "\n".join(lines)


def build_parts(
    look: ImageLook,
    prompt: str,
    current: Path | None = None,
    context: str = "",
    project_rules: str = "",
) -> list[dict]:
    """References first (each labelled), then what to draw."""
    refs = {r.id: r for r in load_refs()}
    folder = library() / "refs"
    parts: list[dict] = []
    rules = []
    for ref_id in look.subjects:
        if ref := refs.get(ref_id):
            parts += [
                {"text": f"Character reference '{ref.name}'. {ref.notes}"},
                _image_part(folder / ref.file),
            ]
            rules.append(
                f"'{ref.name}' must look exactly like its reference (face, hair, clothes, colours)."
            )
    if look.scene and (ref := refs.get(look.scene)):
        parts += [
            {"text": f"Setting reference '{ref.name}'. {ref.notes}"},
            _image_part(folder / ref.file),
        ]
        rules.append("Set it in the place shown by the setting reference.")
    if look.style and (ref := refs.get(look.style)):
        parts += [
            {"text": f"Style reference '{ref.name}'. {ref.notes}"},
            _image_part(folder / ref.file),
        ]
        rules.append(
            "Copy only the art style, colours and lighting of the style reference, not its content."
        )
    if current:
        parts += [{"text": "The current picture of this scene, to redraw:"}, _image_part(current)]
        rules.append("Redraw the current picture (same content and layout) in the style asked for.")
    style = f"\nStyle: {look.style_text.strip()}" if look.style_text.strip() else ""
    told = look.instructions.strip()
    told = f"\nInstructions for every picture (follow them strictly): {told}" if told else ""
    project_told = project_rules.strip()
    told += f"\nProject instructions (follow them strictly): {project_told}" if project_told else ""
    story = f"\n{context.strip()}" if context.strip() else ""
    parts.append({
        "text": (
            "Make one picture for a scene of a video.\n"
            f"Scene: {prompt}{style}{told}{story}\n"
            + "".join(f"- {r}\n" for r in rules)
            + f"- {SAFE_RULES}\n"
            + "- No text, letters, captions, logos, watermarks or borders in the picture.\n"
            "- Fill the whole frame; cinematic, detailed, sharp."
        )
    })  # fmt: skip
    return parts


def candidates(folder: Path, index: int) -> list[str]:
    """Pictures made for scene `index` so far (paths inside the project), newest first."""
    ai = folder / AI_FOLDER
    found = sorted(
        ai.glob(f"scene-{index + 1:03d}-*"), key=lambda p: p.stat().st_mtime, reverse=True
    )
    return [p.relative_to(folder).as_posix() for p in found if p.suffix in PICTURE_TYPES]


def generate(
    store: ProjectStore, slug: str, index: int, count: int = 1, restyle: bool = False,
    aspect: AspectRatio | None = None,
) -> list[str]:  # fmt: skip
    """Make `count` pictures for one scene; returns their paths (also kept as candidates)."""
    project = store.load(slug)
    if not 0 <= index < len(project.scenes):
        raise ImageError(f"There is no scene {index + 1}")
    folder = store.folder(slug)
    current = None
    if restyle:
        media = project.scenes[index].media
        if not media or Path(media).suffix.lower() not in PICTURE_TYPES:
            raise ImageError("This scene has no picture to restyle yet")
        current = folder / media
    look = project.image_look
    context = voice_context(project, index) if look.follow_voice else ""
    parts = build_parts(look, scene_prompt(project, index), current, context, project.instructions)
    (folder / AI_FOLDER).mkdir(parents=True, exist_ok=True)
    made = []
    for _ in range(max(1, min(4, count))):
        data, mime = draw(parts, aspect or project.formats[0], needs_picture_input=restyle)
        ext = mimetypes.guess_extension(mime) or ".png"
        ext = ".jpg" if ext in (".jpe", ".jpeg") else ext
        path = folder / AI_FOLDER / f"scene-{index + 1:03d}-{uuid.uuid4().hex[:6]}{ext}"
        path.write_bytes(data)
        made.append(path.relative_to(folder).as_posix())
    return made


def approve(store: ProjectStore, slug: str, index: int, path: str) -> Project:
    project = store.load(slug)
    folder = store.folder(slug).resolve()
    target = (folder / path).resolve()
    if not 0 <= index < len(project.scenes):
        raise ImageError(f"There is no scene {index + 1}")
    if not target.is_relative_to(folder / AI_FOLDER) or not target.is_file():
        raise ImageError("That picture isn't one of this project's AI pictures")
    project.scenes[index].media = path
    store.save(project)
    return project


# ---------------------------------------------------------------- by hand (Whisk…)


def full_prompt(project: Project, index: int) -> str:
    """One scene's prompt with the look and the instructions, ready to paste into
    another picture maker (Google Whisk, ChatGPT…): each one stands on its own."""
    look = project.image_look
    refs = {r.id: r for r in load_refs()}
    text = scene_prompt(project, index).rstrip(". ") + "."
    cast = [refs[i] for i in look.subjects if i in refs]
    if cast:
        text += (
            " Characters: "
            + "; ".join(
                f"{r.name}{f' ({r.notes.strip()})' if r.notes.strip() else ''}" for r in cast
            )
            + "."
        )
    if look.scene and look.scene in refs:
        place = refs[look.scene]
        text += f" Setting: {place.name}{f' ({place.notes.strip()})' if place.notes else ''}."
    if look.style_text.strip():
        text += f" Style: {look.style_text.strip().rstrip('.')}."
    if look.instructions.strip():
        text += f" {look.instructions.strip().rstrip('.')}."
    if project.instructions.strip():
        text += f" {' '.join(project.instructions.split()).rstrip('.')}."
    shape = {"16:9": "Wide 16:9 picture.", "9:16": "Tall 9:16 picture.", "1:1": "Square picture."}
    return clean_prompt(f"{text} {SAFE_SHORT} {shape[project.formats[0]]}")


def prompt_sheet(project: Project) -> str:
    """Every scene's prompt, in the order the narrator speaks, for copying in one go."""
    look = project.image_look
    lines = [
        f"Picture prompts for \u201c{project.title}\u201d ({len(project.scenes)} scenes, "
        f"{project.formats[0]}), in the order of the voiceover.",
        "Make them in this order and save them as 1.png, 2.png, 3.png… then use "
        "\u201cImport pictures\u201d in the Image Studio: they go on the scenes in order.",
    ]
    if look.subjects or look.scene or look.style:
        lines.append(
            "In Google Whisk: put your character pictures under Subject, the setting "
            "under Scene and the art style under Style, for every prompt."
        )
    lines.append("")
    for i, scene in enumerate(project.scenes):
        lines.append(f"--- Scene {i + 1} ({_clock(scene.start)}) ---")
        if scene.text.strip():
            lines.append(f"Voice: {_quote(scene.text, 400)}")
        lines += [full_prompt(project, i), ""]
    return "\n".join(lines).rstrip() + "\n"


def _clock(seconds: float) -> str:
    whole = int(seconds)
    return f"{whole // 3600}:{whole // 60 % 60:02d}:{whole % 60:02d}" if whole >= 3600 else (
        f"{whole // 60}:{whole % 60:02d}")  # fmt: skip


MAX_PICTURE = 15 * 1024 * 1024


def _looks_like_picture(data: bytes) -> bool:
    return (
        data.startswith(b"\x89PNG")
        or data.startswith(b"\xff\xd8\xff")  # JPEG
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


def import_pictures(
    store: ProjectStore, slug: str, files: list[tuple[str, bytes]], first: int = 0
) -> list[int]:
    """Put pictures made elsewhere on the scenes in order: the first file on scene
    `first`, the next on the scene after… Each is also kept as a candidate. Returns
    the scene numbers (0-based) that got a picture."""
    project = store.load(slug)
    if not 0 <= first < len(project.scenes):
        raise ImageError(f"There is no scene {first + 1}")
    if not files:
        raise ImageError("Choose some pictures first")
    room = len(project.scenes) - first
    if len(files) > room:
        raise ImageError(
            f"{len(files)} pictures but only {room} scenes from scene {first + 1} on: "
            "remove some or start at an earlier scene"
        )
    for name, data in files:
        if Path(name).suffix.lower() not in PICTURE_TYPES or not _looks_like_picture(data):
            raise ImageError(f"\u201c{name}\u201d isn't a PNG, JPG or WEBP picture")
        if len(data) > MAX_PICTURE:
            raise ImageError(f"\u201c{name}\u201d is too big (15 MB at most)")
    folder = store.folder(slug)
    (folder / AI_FOLDER).mkdir(parents=True, exist_ok=True)
    done = []
    for offset, (name, data) in enumerate(files):
        index = first + offset
        ext = Path(name).suffix.lower()
        ext = ".jpg" if ext == ".jpeg" else ext
        path = folder / AI_FOLDER / f"scene-{index + 1:03d}-mine-{uuid.uuid4().hex[:6]}{ext}"
        path.write_bytes(data)
        project.scenes[index].media = path.relative_to(folder).as_posix()
        done.append(index)
    store.save(project)
    return done


_NUMBERED = re.compile(
    r"^\s*[*_#>\-\s]*(?:scene|prompt|image|picture|shot)?\s*#?\s*(\d{1,4})\s*[.):\-\u2013\u2014]\s*(.*)$",
    re.IGNORECASE,
)
_LABEL = re.compile(r"^\s*(?:image\s*)?prompt\s*[:\-]\s*", re.IGNORECASE)


def _tidy(text: str) -> str:
    text = " ".join(text.replace("*", " ").split()).strip(' "\u201c\u201d')
    return _LABEL.sub("", text).strip()


def parse_prompt_list(text: str) -> list[tuple[int | None, str]]:
    """Picture prompts pasted from a chat: "1. ...", "Scene 2: ..." (a prompt may run over
    several lines), or paragraphs / one per line. Returns (number or None, prompt)."""
    lines = [ln for ln in text.replace("\r", "").split("\n")]
    items: list[tuple[int | None, list[str]]] = []
    for line in lines:
        match = _NUMBERED.match(line)
        if match and match.group(2).strip():
            items.append((int(match.group(1)), [match.group(2)]))
        elif items and line.strip() and items[-1][0] is not None:
            items[-1][1].append(line)  # the prompt goes on
    numbered = [(n, _tidy(" ".join(parts))) for n, parts in items]
    if numbered:
        return [(n, t) for n, t in numbered if t]
    blocks = [b for b in re.split(r"\n\s*\n", text) if b.strip()]
    if len(blocks) == 1:  # no blank lines: every line is a prompt
        blocks = [ln for ln in blocks[0].split("\n") if ln.strip()]
    return [(None, t) for t in (_tidy(b) for b in blocks) if t]


class PromptsApplied(BaseModel):
    applied: list[int]  # scene numbers (0-based) that got a prompt
    warnings: list[str] = []


def apply_prompt_list(store: ProjectStore, slug: str, text: str, first: int = 0) -> PromptsApplied:
    """Put pasted prompts on the scenes in order. With numbers ("5. ...") the number
    is the scene; otherwise the first prompt goes on scene `first`, the next after it..."""
    project = store.load(slug)
    items = parse_prompt_list(text)
    if not items:
        raise ImageError(
            "No prompts found: paste one per scene, e.g. \u201c1. A Roman feast\u2026\u201d"
        )
    count = len(project.scenes)
    numbered = all(n is not None for n, _ in items)
    targets = [(n - 1 if numbered else first + i, t) for i, (n, t) in enumerate(items)]
    if len({i for i, _ in targets}) != len(targets):
        raise ImageError("Two prompts have the same number: check the list")
    outside = [i + 1 for i, _ in targets if not 0 <= i < count]
    if outside:
        raise ImageError(
            f"{len(items)} prompts don't fit: there is no scene {outside[0]} "
            f"(this video has {count} scenes)"
        )
    warnings = []
    for i, prompt in targets:
        project.scenes[i].image_prompt = prompt[:2000]
        if hit := found_blocked(prompt):
            warnings.append(f"Scene {i + 1} uses a blocked word ({', '.join(hit)}): it is left out")
    done = [i for i, _ in targets]
    if (missing := [i + 1 for i in range(count) if i not in done]) and first == 0 and not numbered:
        warnings.append(f"{len(missing)} scene(s) have no prompt yet (from scene {missing[0]})")
    store.save(project)
    return PromptsApplied(applied=done, warnings=warnings)


class _Prompts(BaseModel):
    prompts: list[str] = Field(description="One picture prompt per numbered scene, in order")


PLANNER = """You plan the pictures of a faceless video: one picture per scene, shown while
the narrator speaks that scene's line. Write one picture prompt per scene, in order.
- Each prompt shows exactly what is being said at that moment (concrete subject,
  action, place, time of day, camera framing), as the next shot of one continuous story.
- Keep everything consistent from picture to picture: describe recurring characters
  with the SAME words every time (age, face, hair, clothes, colours), and the same
  places the same way. Never rename or redesign them.
- Follow the user's instructions strictly; they win over everything else.
- Safe for all audiences: never nudity, anything sexual or suggestive, gore, vulgar
  or obscene content; people are always fully and modestly dressed.
- 25-60 words each. No text, captions, logos or watermarks in the pictures."""

PLAN_CHUNK = 30  # scenes per request (long videos are planned in parts)


def match_prompts(store: ProjectStore, slug: str) -> tuple[Project, str]:
    """Rewrite every scene's picture prompt with the AI writer so the pictures follow
    the voiceover in order and keep the same characters, places and style."""
    from studio import script_writer  # (the AI writers: Claude, or free Groq / Gemini)

    project = store.load(slug)
    if not project.scenes:
        raise ImageError("This project has no scenes yet")
    look = project.image_look
    refs = {r.id: r for r in load_refs()}
    cast = [refs[i] for i in [*look.subjects, look.scene] if i and i in refs]
    rules = "".join(f"\n- {r.name}: {r.notes or 'as in its reference picture'}" for r in cast)
    rules = f"\nCharacters and places (use these names and descriptions):{rules}" if rules else ""
    style = f"\nArt style: {look.style_text.strip()}" if look.style_text.strip() else ""
    told = "\n".join(
        f"Instructions: {text}"
        for text in (project.instructions, look.instructions)
        if text.strip()
    )
    told = f"\n{told}" if told else ""
    written: list[str] = []
    used = ""
    for start in range(0, len(project.scenes), PLAN_CHUNK):
        part = project.scenes[start : start + PLAN_CHUNK]
        so_far = ""
        if written:  # keep later parts in step with the earlier ones
            so_far = "\nPrompts already written for the scenes before (keep them consistent):\n"
            so_far += "\n".join(f"{start - len(written[-3:]) + n + 1}. {p}"
                                 for n, p in enumerate(written[-3:]))  # fmt: skip
        numbered = "\n".join(
            f"{start + n + 1}. Narration: {s.text.strip() or '(silent)'}"
            + (f"\n   Current idea: {s.image_prompt.strip()}" if s.image_prompt.strip() else "")
            for n, s in enumerate(part)
        )
        prompt = (
            f"Video: {project.title} ({project.formats[0]}){style}{rules}{told}{so_far}\n\n"
            f"Write exactly {len(part)} prompts, for scenes {start + 1}-{start + len(part)}:\n"
            f"{numbered}"
        )
        try:
            answer, used = script_writer._ask(PLANNER, prompt, _Prompts)
        except script_writer.ScriptError as err:
            raise ImageError(str(err)) from None
        prompts = [" ".join(p.split()) for p in answer.prompts]
        if len(prompts) < len(part):  # a short answer: keep the old prompts for the rest
            prompts += [s.image_prompt for s in part[len(prompts) :]]
        written += prompts[: len(part)]
    for scene, prompt in zip(project.scenes, written, strict=True):
        if prompt.strip():
            scene.image_prompt = clean_prompt(prompt)[:2000]
    store.save(project)
    return project, used


# ---------------------------------------------------------------- "Make all"


class BulkStatus(BaseModel):
    state: Literal["idle", "running", "done", "cancelled", "error"] = "idle"
    done: int = 0
    total: int = 0
    failed: list[str] = []  # "Scene 4: reason"


_bulk: dict[str, BulkStatus] = {}
_stop: dict[str, threading.Event] = {}
_lock = threading.Lock()


def bulk_status(slug: str) -> BulkStatus:
    with _lock:
        return _bulk.get(slug, BulkStatus()).model_copy()


def cancel_bulk(slug: str) -> BulkStatus:
    if slug in _stop:
        _stop[slug].set()
    return bulk_status(slug)


def start_bulk(store: ProjectStore, slug: str, only_missing: bool = True) -> BulkStatus:
    """Draw (and approve) a picture for every scene, two at a time, in the background."""
    project = store.load(slug)
    todo = [i for i, s in enumerate(project.scenes) if not (only_missing and s.media)]
    with _lock:
        if _bulk.get(slug) and _bulk[slug].state == "running":
            raise ImageError("Pictures are already being made for this project")
        _bulk[slug] = BulkStatus(state="running", total=len(todo))
        _stop[slug] = stop = threading.Event()

    def one(index: int) -> None:
        if stop.is_set():
            return
        try:
            made = generate(store, slug, index)
            with _lock:  # one save at a time
                approve(store, slug, index, made[0])
        except ImageError as err:
            with _lock:
                _bulk[slug].failed.append(f"Scene {index + 1}: {err}")
        with _lock:
            _bulk[slug].done += 1

    def run() -> None:
        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(one, todo))
        with _lock:
            status = _bulk[slug]
            status.state = (
                "cancelled"
                if stop.is_set()
                else "error"
                if status.failed and len(status.failed) == status.total
                else "done"
            )

    threading.Thread(target=run, daemon=True, name=f"images-{slug}").start()
    return bulk_status(slug)
