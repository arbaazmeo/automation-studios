"""The video's cover picture (thumbnail), like CapCut's "Edit cover".

A cover is a moment of the video (the scene picture at that time) or a picture you
add, filling the frame, with an optional title drawn in one of the text templates.
It is shown in the editor, put on the first frames of the video when you ask for it,
and stored inside MP4/MOV files so Explorer and players show it as the thumbnail.
"""

import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

from studio.captions import CAPTION_STYLES, build_ass
from studio.media import MediaError
from studio.models import AspectRatio, Cover, Project, TextClip
from studio.render import FONTS_DIR, IMAGE_EXTENSIONS
from studio.text_styles import with_texts

SIZES: dict[AspectRatio, tuple[int, int]] = {
    "16:9": (1280, 720),
    "9:16": (720, 1280),
    "1:1": (1080, 1080),
}


class CoverError(ValueError):
    pass


def cover_picture(project: Project, folder: Path, cover: Cover) -> tuple[Path | None, float]:
    """(picture or clip, seconds into it) the cover is made from; None = black."""
    if cover.source == "image":
        if not cover.image or not (folder / cover.image).is_file():
            raise CoverError("Choose a picture for the cover first")
        return folder / cover.image, 0.0
    scenes = [s for s in project.scenes if s.start <= cover.time] or project.scenes[:1]
    if not scenes or not scenes[-1].media:
        return None, 0.0
    scene = scenes[-1]
    media = folder / scene.media
    seconds = 0.0 if media.suffix.lower() in IMAGE_EXTENSIONS else (cover.time - scene.start)
    return media, max(0.0, seconds * scene.speed)


def make_cover(
    project: Project, folder: Path, aspect: AspectRatio, out: Path,
    cover: Cover | None = None, size: tuple[int, int] | None = None,
) -> Path:  # fmt: skip
    """Draw the cover as a PNG at `out` (size: the video's size, or a preview size)."""
    cover = cover or project.cover
    w, h = size or SIZES[aspect]
    picture, seconds = cover_picture(project, folder, cover)
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        if picture is None:
            source = ["-f", "lavfi", "-i", f"color=c=black:s={w}x{h}"]
        elif picture.suffix.lower() in IMAGE_EXTENSIONS:
            source = ["-loop", "1", "-framerate", "10", "-i", str(picture)]
        else:  # a moment of a video clip: that frame, held still
            source = ["-ss", f"{seconds:.3f}", "-i", str(picture)]
        fill = (
            f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1,"
            "tpad=stop_mode=clone:stop_duration=3,fps=10"
        )
        title = ""
        if cover.text.strip():
            clip = TextClip(
                text=cover.text, start=0, duration=5, template=cover.template, look=cover.look
            )
            ass = build_ass([], CAPTION_STYLES[0], w, h, aspect)
            (work / "cover.ass").write_text(with_texts(ass, [clip], w, h, aspect), "utf-8")
            shutil.copytree(FONTS_DIR, work / "fonts", ignore=shutil.ignore_patterns("licenses"))
            title = ",ass=cover.ass:fontsdir=fonts"
        target = work / "cover.png"
        result = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", *source, "-vf", f"{fill}{title}",
             "-ss", "1", "-frames:v", "1", str(target)],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            check=False, cwd=work,
        )  # fmt: skip
        if result.returncode != 0 or not target.is_file():
            lines = "\n".join(result.stderr.strip().splitlines()[-4:])
            raise MediaError(f"Couldn't make the cover:\n{lines}")
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(target, out)
    return out


def cover_preview(project: Project, folder: Path, aspect: AspectRatio, cover: Cover) -> Path:
    """A small cover for the editor, kept in .previews and reused while nothing changes."""
    w, h = SIZES[aspect]
    picture, _ = cover_picture(project, folder, cover)
    stamp = picture.stat().st_mtime if picture else 0
    key = hashlib.sha1(f"{cover.model_dump_json()}{aspect}{picture}{stamp}".encode()).hexdigest()
    out = folder / ".previews" / f"cover_{key[:16]}.png"
    if not out.is_file():
        make_cover(project, folder, aspect, out, cover, size=(w // 2 // 2 * 2, h // 2 // 2 * 2))
    return out
