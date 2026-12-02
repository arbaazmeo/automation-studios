"""Turn a project's script into a voiceover, or attach a voiceover you already have.

Two ways to make a video:

1. Script first: write narration per scene → generate_voiceover() speaks every
   scene, joins them into audio/voice.mp3 and sets each scene's start time from
   the real audio length. Sync is exact because we measured it.
2. Voiceover first: you already have an MP3 and timestamped images →
   import_voiceover() copies it in; scene start times come from the image names.
"""

import asyncio
import json
import re
import shutil
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

from studio.elevenlabs import ElevenLabsError
from studio.media import concat_audio, probe_duration, to_wav
from studio.models import Project, Scene
from studio.projects import ProjectStore
from studio.voice import VoiceError, Word, has_words, speakable, synthesize

AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".ogg", ".aac", ".flac"}
MAX_PARALLEL = 4  # how many scenes to request from the voice service at once

Synthesizer = Callable[[str, str, Path, str, str], Awaitable[list[Word]]]


def _summary(failures: list[Exception]) -> str:
    """Every failing scene, once per reason (a retired voice would otherwise repeat itself)."""
    by_reason: dict[str, list[str]] = {}
    for err in failures:
        match = re.match(r"Scene (\d+): (.*)", str(err), re.S)
        number, reason = (match.group(1), match.group(2)) if match else ("?", str(err))
        by_reason.setdefault(reason, []).append(number)
    lines = [
        f"{'Scene' if len(n) == 1 else 'Scenes'} {', '.join(n)}: {reason}"
        for reason, n in by_reason.items()
    ]
    shown = " | ".join(lines[:3])
    more = f" (and {len(lines) - 3} more different problems)" if len(lines) > 3 else ""
    return f"{len(failures)} scenes couldn't be spoken. {shown}{more}"


def _forget_captions(store: ProjectStore, project: Project) -> None:
    """A new voiceover makes old caption timings wrong, so remove them."""
    (store.folder(project.slug) / "captions" / "words.json").unlink(missing_ok=True)
    project.captions.enabled = False


def split_script(text: str) -> list[str]:
    """Split a script into scenes.

    Paragraphs separated by a blank line are scenes. If there are no blank lines
    at all, every line is its own scene (handy for one-sentence-per-line scripts).
    """
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) == 1:
        lines = [line.strip() for line in paragraphs[0].splitlines() if line.strip()]
        if len(lines) > 1:
            return lines
    return paragraphs


def set_script(store: ProjectStore, slug: str, text: str) -> Project:
    """Put one paragraph of narration on each scene, adding or removing scenes to match.

    Existing scenes keep their image and settings. Scenes with an image are never
    removed silently: if the script is shorter than that, it's an error. Start times
    stay as they are until a voiceover is generated, which sets the real ones.
    """
    paragraphs = split_script(text)
    if not paragraphs:
        raise ValueError("The script is empty")

    project = store.load(slug)
    old = project.scenes
    dropped_media = [s.media for s in old[len(paragraphs) :] if s.media]
    if dropped_media:
        raise ValueError(
            f"The script has {len(paragraphs)} scenes but the project has {len(old)} "
            f"(with images). Write one paragraph per image, or remove images first."
        )
    last_start = old[-1].start if old else -1.0
    scenes = []
    for i, paragraph in enumerate(paragraphs):
        if i < len(old):
            scenes.append(old[i].model_copy(update={"text": paragraph}))
        else:  # temporary start times after the existing scenes
            last_start += 1
            scenes.append(Scene(start=last_start, text=paragraph))

    project.scenes = scenes
    project = Project.model_validate(project.model_dump())
    store.save(project)
    return project


async def generate_voiceover(
    store: ProjectStore,
    slug: str,
    voice: str | None = None,
    rate: str | None = None,
    synth: Synthesizer | None = None,
    pitch: str | None = None,
) -> Project:
    """Speak every scene, join them into audio/voice.mp3 and re-time the scenes."""
    synth = synth or synthesize
    project = store.load(slug)
    if voice:
        project.voice = voice
    if rate:
        project.voice_rate = rate
    if pitch:
        project.voice_pitch = pitch
    project = Project.model_validate(project.model_dump())  # checks the rate and pitch

    if not project.scenes:
        raise ValueError("Add a script first: the project has no scenes")
    for number, scene in enumerate(project.scenes, start=1):
        if not scene.text.strip():
            raise ValueError(f"Scene {number} has no narration")
        if not project.voice.startswith("eleven:") and not has_words(speakable(scene.text)):
            raise ValueError(
                f"Scene {number} has nothing to read aloud (only symbols, emoji or "
                "punctuation): add words or remove the scene"
            )

    folder = store.folder(slug) / "audio"
    scene_dir = folder / "scenes"
    if scene_dir.exists():
        shutil.rmtree(scene_dir)  # remove clips from an older script
    scene_dir.mkdir(parents=True)

    # Ask for several scenes at the same time, but not too many
    limit = asyncio.Semaphore(MAX_PARALLEL)

    async def speak(number: int, scene: Scene) -> tuple[Path, list[Word]]:
        path = scene_dir / f"scene_{number:03d}.mp3"
        async with limit:
            try:
                words = await synth(
                    scene.text, project.voice, path, project.voice_rate, project.voice_pitch
                )
            except (VoiceError, ElevenLabsError) as err:  # say which scene (the service can't)
                raise type(err)(f"Scene {number}: {err}") from None
        return path, words

    outcomes = await asyncio.gather(
        *(speak(n, scene) for n, scene in enumerate(project.scenes, start=1)),
        return_exceptions=True,  # every scene finishes, so ALL the problems are reported at once
    )
    failed = [o for o in outcomes if isinstance(o, BaseException)]
    for problem in failed:
        if not isinstance(problem, (VoiceError, ElevenLabsError)):
            raise problem  # something unexpected is never hidden inside a summary
    if len(failed) == 1:
        raise failed[0]
    if failed:
        raise VoiceError(_summary(failed))
    results = outcomes  # (in scene order)

    # Each scene starts where the previous one's audio ended. We measure exact
    # WAV copies (see media.to_wav) so the times don't drift over many scenes.
    start = 0.0
    scenes: list[Scene] = []
    wavs: list[Path] = []
    all_words: list[dict] = []
    for number, (scene, (path, words)) in enumerate(zip(project.scenes, results, strict=True), 1):
        wav = path.with_suffix(".wav")
        to_wav(path, wav)
        wavs.append(wav)
        scenes.append(scene.model_copy(update={"start": round(start, 3)}))
        all_words += [
            {
                "scene": number,
                "text": w.text,
                "start": round(start + w.start, 3),
                "end": round(start + w.end, 3),
            }
            for w in words
        ]
        start += probe_duration(wav)

    voice_file = folder / "voice.mp3"
    concat_audio(wavs, voice_file)
    (folder / "words.json").write_text(json.dumps(all_words, indent=1), encoding="utf-8")

    project.scenes = scenes
    project.audio = "audio/voice.mp3"
    project.audio_duration = round(probe_duration(voice_file), 3)
    project.voice_start = 0.0  # a new voiceover starts at the beginning
    _forget_captions(store, project)
    project = Project.model_validate(project.model_dump())
    store.save(project)
    return project


def import_voiceover(store: ProjectStore, slug: str, source: str | Path) -> Project:
    """Copy an existing voiceover file into the project."""
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(f"File not found: {source}")
    if source.suffix.lower() not in AUDIO_EXTENSIONS:
        raise ValueError(f"Not an audio file: {source.name}")

    project = store.load(slug)
    duration = probe_duration(source)
    if project.scenes and duration <= project.scenes[-1].start:
        raise ValueError(
            f"This voiceover is {duration:.1f}s long, but the last scene starts at "
            f"{project.scenes[-1].start:.1f}s"
        )

    folder = store.folder(slug) / "audio"
    folder.mkdir(parents=True, exist_ok=True)
    old = store.folder(slug) / project.audio if project.audio else None
    target = folder / f"voiceover{source.suffix.lower()}"
    if target.exists():  # (maybe still open in the player: write next to it instead)
        target = folder / f"voiceover-{uuid.uuid4().hex[:6]}{source.suffix.lower()}"
    shutil.copyfile(source, target)
    if old and old.is_file() and old != target and old.parent == folder:
        try:
            old.unlink()
        except OSError:
            pass  # in use: it's only an old copy
    project.audio = target.relative_to(store.folder(slug)).as_posix()
    project.audio_duration = round(duration, 3)
    project.voice_start = 0.0  # a new voiceover starts at the beginning
    _forget_captions(store, project)
    store.save(project)
    return project
