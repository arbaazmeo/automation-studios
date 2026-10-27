"""Short sample videos showing a caption style on your own project.

When you point at a caption style, the page asks for a preview: the first few
seconds of your video, small and fast, with that style. Previews are saved in
the project's .previews folder, so pointing at the same style again is instant.
They work before you've made captions for the whole video.
"""

import hashlib
import json
import threading
from pathlib import Path

from studio.captions import (
    STYLES_BY_NAME,
    CaptionError,
    load_words,
    words_from_script,
    words_from_voice,
)
from studio.models import AspectRatio, CaptionSettings, Project, Scene
from studio.projects import ProjectStore
from studio.render import render_project
from studio.voice import Word

SECONDS = 5.0
SIZES: dict[AspectRatio, tuple[int, int]] = {
    "16:9": (640, 360),
    "9:16": (360, 640),
    "1:1": (480, 480),
}
KEEP = 60  # how many preview files to keep per project
_one_at_a_time = threading.Lock()


def _sample_words(seconds: float) -> list[Word]:
    text = "This is how your captions will look in the video".split()
    step = seconds / len(text)
    return [
        Word(text=t, start=round(i * step, 3), end=round((i + 0.9) * step, 3))
        for i, t in enumerate(text)
    ]


def preview_words(store: ProjectStore, project: Project, seconds: float) -> list[Word]:
    """Words for the preview: the real captions if made, else the best quick guess."""
    words = load_words(store, project.slug)
    if not words:
        try:
            words = words_from_voice(store, project)
        except CaptionError:
            try:
                words = words_from_script(project)
            except CaptionError:
                words = []
    words = [w for w in words if w.start < seconds]
    return words or _sample_words(seconds)


def make_preview(
    store: ProjectStore,
    slug: str,
    settings: CaptionSettings,
    aspect: AspectRatio | None = None,
) -> Path:
    """Render (or reuse) a short preview and return its path."""
    project = store.load(slug)
    if not project.audio or not project.audio_duration:
        raise CaptionError("Add a voiceover first")
    if settings.style not in STYLES_BY_NAME:
        raise CaptionError(f"Unknown caption style '{settings.style}'")
    aspect = aspect or project.formats[0]
    seconds = min(SECONDS, project.audio_duration)
    words = preview_words(store, project, seconds)
    scenes = [s for s in project.scenes if s.start < seconds] or [Scene(start=0)]

    sample = project.model_copy(
        update={
            "audio_duration": seconds,
            "scenes": scenes,
            "captions": settings.model_copy(update={"enabled": True}),
        },
        deep=True,
    )
    key = hashlib.sha1(
        json.dumps(
            {
                "settings": settings.model_dump(),
                "aspect": aspect,
                "words": [w.model_dump() for w in words],
                "scenes": [s.model_dump() for s in scenes],
                "fx": project.fx,
                "audio": project.audio,
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()[:16]
    folder = store.folder(slug)
    output = folder / ".previews" / f"caption-{key}.mp4"
    if output.is_file():
        return output

    output.parent.mkdir(exist_ok=True)
    with _one_at_a_time:  # previews share the CPU with everything else
        if not output.is_file():
            render_project(
                sample, folder, aspect, "preview",
                size=SIZES[aspect], fps=24, output=output, caption_words=words,
            )  # fmt: skip
    _tidy(output.parent)
    return output


def _tidy(folder: Path) -> None:
    files = sorted(folder.glob("caption-*.mp4"), key=lambda f: f.stat().st_mtime)
    for old in files[:-KEEP]:
        old.unlink(missing_ok=True)
