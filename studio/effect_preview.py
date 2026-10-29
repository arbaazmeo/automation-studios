"""Short sample videos of an effect or a transition, on your own pictures.

Pointing at an effect or transition in the editor plays one of these. They're small
and quick to make, saved in the project's .previews folder and reused next time.
"""

import hashlib
import json
import subprocess
import threading
from pathlib import Path

from studio.effects import TRANSITIONS
from studio.models import AspectRatio, EffectClip, Project, Scene
from studio.projects import ProjectStore
from studio.render import render_project
from studio.video_effects import EFFECTS_BY_ID

SIZES: dict[AspectRatio, tuple[int, int]] = {
    "16:9": (384, 216),
    "9:16": (216, 384),
    "1:1": (288, 288),
}
SECONDS = 2.4
KEEP = 120
_one_at_a_time = threading.Lock()


class PreviewError(ValueError):
    pass


def _helpers(folder: Path) -> tuple[str, str]:
    """A silent soundtrack and a test picture (for projects without pictures yet)."""
    previews = folder / ".previews"
    previews.mkdir(exist_ok=True)
    silence, card = previews / "silence.mp3", previews / "testcard.png"
    if not silence.is_file():
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=22050:cl=mono",
             "-t", str(SECONDS + 0.5), "-c:a", "libmp3lame", "-b:a", "32k", str(silence)],
            check=True,
        )  # fmt: skip
    if not card.is_file():
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360",
             "-frames:v", "1", str(card)],
            check=True,
        )  # fmt: skip
    return ".previews/silence.mp3", ".previews/testcard.png"


def _pictures(project: Project, at: float, card: str) -> tuple[str, str]:
    """The picture at `at` seconds and the next one (for transitions)."""
    with_media = [s for s in project.scenes if s.media]
    if not with_media:
        return card, card
    current = max(
        (s for s in with_media if s.start <= at), key=lambda s: s.start, default=with_media[0]
    )
    later = [s for s in with_media if s.start > current.start]
    return current.media, (later[0].media if later else with_media[0].media)


def _render(folder: Path, sample: Project, aspect: AspectRatio, key: dict) -> Path:
    name = hashlib.sha1(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]
    output = folder / ".previews" / f"fx-{name}.mp4"
    if output.is_file():
        return output
    with _one_at_a_time:
        if not output.is_file():
            render_project(
                sample, folder, aspect, "preview", size=SIZES[aspect], fps=15, output=output
            )
    files = sorted(output.parent.glob("fx-*.mp4"), key=lambda f: f.stat().st_mtime)
    for old in files[:-KEEP]:
        old.unlink(missing_ok=True)
    return output


def effect_preview(store: ProjectStore, slug: str, kind: str, intensity: float = 60,
                   aspect: AspectRatio = "16:9", at: float = 0) -> Path:  # fmt: skip
    if kind not in EFFECTS_BY_ID:
        raise PreviewError(f"Unknown effect '{kind}'")
    project = store.load(slug)
    folder = store.folder(slug)
    silence, card = _helpers(folder)
    picture, _ = _pictures(project, at, card)
    sample = Project(
        slug=slug, title="preview", audio=silence, audio_duration=SECONDS,
        scenes=[Scene(start=0, media=picture, motion="none")],
        effects=[EffectClip(kind=kind, start=0.25, duration=SECONDS - 0.5, intensity=intensity)],
    )  # fmt: skip
    key = {"effect": kind, "intensity": intensity, "aspect": aspect, "picture": picture}
    return _render(folder, sample, aspect, key)


def transition_preview(store: ProjectStore, slug: str, name: str,
                       aspect: AspectRatio = "16:9", at: float = 0) -> Path:  # fmt: skip
    if name not in TRANSITIONS:
        raise PreviewError(f"Unknown transition '{name}'")
    project = store.load(slug)
    folder = store.folder(slug)
    silence, card = _helpers(folder)
    first, second = _pictures(project, at, card)
    if second == first:
        second = card if first != card else first
    sample = Project(
        slug=slug, title="preview", audio=silence, audio_duration=SECONDS,
        scenes=[Scene(start=0, media=first, motion="none"),
                Scene(start=SECONDS / 2 + 0.2, media=second, motion="none", transition=name)],
    )  # fmt: skip
    key = {"transition": name, "aspect": aspect, "pictures": [first, second]}
    return _render(folder, sample, aspect, key)
