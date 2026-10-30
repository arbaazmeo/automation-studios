"""Hand edits from the timeline editor.

The editor works on a copy of the project in the browser (so dragging is instant)
and sends the whole edited timeline here to be saved. Everything is checked before
anything is written: an edit is saved completely or not at all.

What the timeline can change:
- scenes: when each one starts, which picture it shows, its transition and motion
- audio_clips: music and sound effects (start, trim, volume, fades…)
- overlays: pictures and clips on top of the scenes (with their size, colour, chroma key…)
- words: caption word timings and text
"""

import array
import hashlib
import json
import subprocess
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError

from studio.caption_styles import STYLES_BY_NAME
from studio.captions import load_words, save_words
from studio.effects import FX, MOTIONS, TRANSITIONS
from studio.media import MediaError, probe_duration
from studio.models import (
    AudioClip,
    CaptionSettings,
    EffectClip,
    Overlay,
    Project,
    Scene,
    TextClip,
    TrackName,
)
from studio.projects import ProjectStore
from studio.video_effects import EFFECTS_BY_ID
from studio.voice import Word

MIN_SCENE = 0.2  # seconds; shorter scenes can't be seen anyway
PEAKS_PER_SECOND = 50


class TimelineError(ValueError):
    pass


class TimelineEdit(BaseModel):
    scenes: list[Scene] = Field(min_length=1)
    audio_clips: list[AudioClip] = Field(default_factory=list)
    overlays: list[Overlay] | None = Field(None, description="None = leave overlays alone")
    effects: list[EffectClip] | None = Field(None, description="None = leave effects alone")
    texts: list[TextClip] | None = Field(None, description="None = leave texts alone")
    words: list[Word] | None = Field(None, description="None = leave the captions alone")
    voice_volume: float | None = Field(None, ge=0, le=2)
    captions: CaptionSettings | None = Field(None, description="None = leave them alone")
    voice_start: float | None = Field(None, ge=0, le=3600)
    hidden_tracks: list[TrackName] | None = None
    fx: list[str] | None = Field(None, description="Colour look / FX of the whole video")
    style_preset: str | None = Field(None, description="The theme in use ('' = none)")


def _inside(folder: Path, relative: str) -> bool:
    target = (folder / relative).resolve()
    return target.is_relative_to(folder.resolve()) and target.is_file()


def apply_edit(store: ProjectStore, slug: str, edit: TimelineEdit) -> Project:
    """Check the edited timeline and save it. Raises TimelineError with a clear message."""
    project = store.load(slug)
    folder = store.folder(slug)
    voice_start = project.voice_start if edit.voice_start is None else edit.voice_start
    total = voice_start + project.audio_duration if project.audio_duration else None

    scenes = sorted(edit.scenes, key=lambda s: s.start)
    scenes[0] = scenes[0].model_copy(update={"start": 0.0})  # the first picture starts at 0
    for i, scene in enumerate(scenes, start=1):
        if scene.media and not _inside(folder, scene.media):
            raise TimelineError(f"Scene {i}: the picture '{scene.media}' isn't in this project")
        if scene.transition not in TRANSITIONS:
            raise TimelineError(f"Scene {i}: unknown transition '{scene.transition}'")
        if scene.motion not in MOTIONS:
            raise TimelineError(f"Scene {i}: unknown motion '{scene.motion}'")
    for i, (a, b) in enumerate(zip(scenes, scenes[1:], strict=False), start=1):
        if b.start - a.start < MIN_SCENE - 1e-6:
            raise TimelineError(f"Scene {i} is too short (at least {MIN_SCENE}s)")
    if total and total - scenes[-1].start < MIN_SCENE - 1e-6:
        raise TimelineError("The last scene starts after (or right at) the end of the voiceover")

    overlays = project.overlays if edit.overlays is None else edit.overlays
    for n, layer in enumerate(overlays, start=1):
        if not _inside(folder, layer.media):
            raise TimelineError(f"Overlay {n}: '{layer.media}' isn't in this project")
        if total and layer.start >= total:
            raise TimelineError(f"Overlay {n} starts after the end of the video")

    effects = project.effects if edit.effects is None else edit.effects
    for n, effect in enumerate(effects, start=1):
        if effect.kind not in EFFECTS_BY_ID:
            raise TimelineError(f"Effect {n}: unknown effect '{effect.kind}'")
        if total and effect.start >= total:
            raise TimelineError(f"Effect {n} starts after the end of the video")

    texts = project.texts if edit.texts is None else edit.texts
    for n, text in enumerate(texts, start=1):
        if total and text.start >= total:
            raise TimelineError(f"Text {n} starts after the end of the video")

    for clip in edit.audio_clips:
        if not _inside(folder, clip.path):
            raise TimelineError(f"The sound '{clip.name or clip.path}' isn't in this project")

    unknown_fx = [name for name in edit.fx or [] if name not in FX]
    if unknown_fx:
        raise TimelineError(f"Unknown FX: {', '.join(unknown_fx)}")
    if edit.captions and edit.captions.style not in STYLES_BY_NAME:
        raise TimelineError(f"Unknown caption style '{edit.captions.style}'")

    try:
        updated = Project.model_validate(
            {
                **project.model_dump(),
                "scenes": [s.model_dump() for s in scenes],
                "audio_clips": [c.model_dump() for c in edit.audio_clips],
                "overlays": [o.model_dump() for o in overlays],
                "effects": [e.model_dump() for e in effects],
                "texts": [t.model_dump() for t in texts],
                "captions": (edit.captions or project.captions).model_dump(),
                "voice_start": voice_start,
                "fx": project.fx if edit.fx is None else edit.fx,
                "style_preset": project.style_preset
                if edit.style_preset is None
                else edit.style_preset or None,
                "hidden_tracks": project.hidden_tracks
                if edit.hidden_tracks is None
                else sorted(set(edit.hidden_tracks)),
                "voice_volume": edit.voice_volume
                if edit.voice_volume is not None
                else project.voice_volume,
            }
        )
    except ValidationError as err:
        raise TimelineError(err.errors()[0]["msg"]) from None

    words = None
    if edit.words is not None:
        words = []
        for word in sorted(edit.words, key=lambda w: w.start):
            text = word.text.strip()
            if not text:
                continue
            start = max(0.0, word.start)
            end = max(start, word.end)
            if total:
                start, end = min(start, total), min(end, total)
            timing = {"text": text, "start": round(start, 3), "end": round(end, 3)}
            words.append(word.model_copy(update=timing))  # keeps the word's look

    store.save(updated)
    if words is not None:
        save_words(store, slug, words)
    return updated


def timeline_words(store: ProjectStore, slug: str) -> list[Word]:
    return load_words(store, slug)


# ------------------------------------------------------------------ waveforms


def waveform(folder: Path, relative: str) -> dict:
    """Loudness peaks of an audio file (0-100, 50 per second) for drawing it.

    Made once per file version and kept in the project's .previews folder.
    """
    if not _inside(folder, relative):
        raise TimelineError("Audio file not found")
    source = (folder / relative).resolve()
    stamp = f"{relative}|{source.stat().st_mtime_ns}|{source.stat().st_size}"
    cache = folder / ".previews" / f"wave-{hashlib.sha1(stamp.encode()).hexdigest()[:16]}.json"
    if cache.is_file():
        return json.loads(cache.read_text("utf-8"))

    rate = 2000  # samples per second is plenty for a drawing
    result = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(source), "-ac", "1", "-ar", str(rate),
         "-f", "s16le", "-"],
        capture_output=True, check=False,
    )  # fmt: skip
    if result.returncode != 0:
        raise MediaError(f"Couldn't read {relative}")
    samples = array.array("h")
    samples.frombytes(result.stdout[: len(result.stdout) // 2 * 2])
    step = rate // PEAKS_PER_SECOND
    peaks = []
    for i in range(0, len(samples), step):
        chunk = samples[i : i + step]
        peaks.append(max(abs(min(chunk)), abs(max(chunk))) if chunk else 0)
    loudest = max(peaks, default=0) or 1
    data = {
        "duration": round(probe_duration(source), 3),
        "per_second": PEAKS_PER_SECOND,
        "peaks": [round(p * 100 / loudest) for p in peaks],
    }
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(data), "utf-8")
    return data
