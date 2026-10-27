"""Turn a project (scenes + voiceover) into an MP4 with FFmpeg.

How it works, in three steps:

1. PLAN: work out, frame by frame, when each scene is on screen and where the
   transitions are. Everything is counted in whole frames, so the picture can
   never drift away from the voice.
2. PIECES: render the video in small pieces: the calm "body" of each scene and
   each transition between two scenes. A piece only ever uses one or two images,
   so memory stays low even for a 135-scene video, and two pieces can render at
   the same time.
3. JOIN: glue the pieces together without re-encoding them and add the voiceover.
"""

import os
import shutil
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from studio.captions import caption_file
from studio.effects import AUTO_MOTIONS, MOTIONS, fx_filter, motion_exprs, xfade_name
from studio.media import MediaError, detect_encoder, probe_size
from studio.mixing import build_mix, credits_text
from studio.models import AspectRatio, Project

Quality = Literal["preview", "final"]

# Free fonts that ship with the app (see assets/fonts/licenses)
FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"

# Output size and frame rate per aspect ratio and quality
SIZES: dict[Quality, dict[AspectRatio, tuple[int, int]]] = {
    "final": {"16:9": (1920, 1080), "9:16": (1080, 1920), "1:1": (1080, 1080)},
    "preview": {"16:9": (854, 480), "9:16": (480, 854), "1:1": (480, 480)},
}
FPS: dict[Quality, int] = {"final": 30, "preview": 24}

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


class RenderError(Exception):
    """The project can't be rendered (missing voiceover, missing images...)."""


@dataclass
class SceneSpan:
    """When one scene's picture is visible, in frames (end is exclusive)."""

    index: int
    media: Path | None
    first: int  # first frame it is visible (fading in)
    end: int  # frame after the last one it is visible
    motion: str

    @property
    def kind(self) -> str:
        if self.media is None:
            return "blank"
        return "image" if self.media.suffix.lower() in IMAGE_EXTENSIONS else "video"


@dataclass
class Piece:
    """A short stretch of the final video, rendered on its own."""

    start: int  # first frame (in the whole video)
    end: int  # frame after the last one
    scenes: tuple[int, ...]  # one scene (body) or two (transition)
    transition: str | None = None  # FFmpeg xfade name for transitions

    @property
    def frames(self) -> int:
        return self.end - self.start


@dataclass
class RenderPlan:
    width: int
    height: int
    fps: int
    total_frames: int
    spans: list[SceneSpan]
    pieces: list[Piece] = field(default_factory=list)
    fx: str | None = None  # FFmpeg filters applied to every frame (atmosphere FX)
    captions: str | None = None  # .ass subtitle file name (inside the work folder)


def plan_render(
    project: Project,
    folder: Path,
    aspect: AspectRatio,
    quality: Quality = "final",
    transition_seconds: float = 0.6,
    size: tuple[int, int] | None = None,
    fps: int | None = None,
    need_caption_file: bool = True,
) -> RenderPlan:
    """Work out every scene's frames and the list of pieces to render."""
    if not project.audio or not project.audio_duration:
        raise RenderError("Add a voiceover first: the video's length comes from it")
    if not project.scenes:
        raise RenderError("The project has no scenes")
    if project.scenes[-1].start >= project.audio_duration:
        raise RenderError("The last scene starts after the voiceover has ended")

    missing = [s.media for s in project.scenes if s.media and not (folder / s.media).is_file()]
    if missing:
        raise RenderError(f"Missing media files: {', '.join(missing)}")
    lost_sounds = [c.name or c.path for c in project.audio_clips if not (folder / c.path).is_file()]
    if lost_sounds:
        raise RenderError(f"Missing music/sound files: {', '.join(lost_sounds)}")
    has_words = (folder / "captions" / "words.json").is_file()
    if project.captions.enabled and need_caption_file and not has_words:
        raise RenderError("Captions are on but haven't been made yet: press 'Make captions'")

    width, height = size or SIZES[quality][aspect]
    fps = fps or FPS[quality]
    total = round(project.audio_duration * fps)

    # Frame where each scene starts. The first picture always starts at frame 0.
    starts = [0] + [round(s.start * fps) for s in project.scenes[1:]]
    ends = starts[1:] + [total]

    # Transition length (in frames) into each scene; never more than half of
    # either neighbouring scene, so short scenes still get a moment on their own.
    wanted = round(transition_seconds * fps)
    fades = [0]
    for i in range(1, len(starts)):
        name = xfade_name(project.scenes[i].transition)
        if name is None or wanted == 0:
            fades.append(0)
        else:
            longest = min(starts[i] - starts[i - 1], ends[i] - starts[i]) // 2
            fades.append(max(0, min(wanted, longest)))

    spans = []
    for i, scene in enumerate(project.scenes):
        motion = scene.motion if scene.motion in MOTIONS else "auto"
        if motion == "auto":
            motion = AUTO_MOTIONS[i % len(AUTO_MOTIONS)]
        spans.append(
            SceneSpan(
                index=i,
                media=(folder / scene.media) if scene.media else None,
                first=starts[i] - fades[i],
                end=ends[i],
                motion=motion,
            )
        )

    pieces = []
    for i in range(len(spans)):
        body_end = ends[i] - (fades[i + 1] if i + 1 < len(spans) else 0)
        if body_end > starts[i]:
            pieces.append(Piece(start=starts[i], end=body_end, scenes=(i,)))
        if i + 1 < len(spans) and fades[i + 1] > 0:
            name = xfade_name(project.scenes[i + 1].transition)
            pieces.append(Piece(start=body_end, end=ends[i], scenes=(i, i + 1), transition=name))

    return RenderPlan(width, height, fps, total, spans, pieces, fx=fx_filter(project.fx))


# ---------------------------------------------------------------- filters


def _fit_filter(media: Path, width: int, height: int, tag: str) -> str:
    """Make a picture exactly width×height.

    If the picture's shape is close to the video's, crop the edges ("cover").
    If it's very different (a landscape image in a vertical Short), show it whole
    on top of a blurred, zoomed copy of itself instead of cutting most of it off.
    """
    image_w, image_h = probe_size(media)
    ratio = (image_w / image_h) / (width / height)
    cover = f"scale={width}:{height}:force_original_aspect_ratio=increase,crop={width}:{height}"
    if 0.75 <= ratio <= 1.33:
        return cover
    # `tag` keeps the inner labels unique when two scenes share one filter graph
    return (
        f"split=2[{tag}bg][{tag}fg];[{tag}bg]{cover},boxblur=20:2[{tag}bgb];"
        f"[{tag}fg]scale={width}:{height}:force_original_aspect_ratio=decrease[{tag}fgs];"
        f"[{tag}bgb][{tag}fgs]overlay=(W-w)/2:(H-h)/2"
    )


def _scene_chain(span: SceneSpan, piece: Piece, plan: RenderPlan, label: str, out: str) -> str:
    """Filter chain that draws one scene's frames for one piece."""
    w, h, fps, frames = plan.width, plan.height, plan.fps, piece.frames
    tail = f"setsar=1,settb=1/{fps},trim=end_frame={frames},setpts=PTS-STARTPTS"

    if span.kind == "image":
        # Work on a bigger copy (×2) so slow zooms stay smooth instead of jittery
        big_w, big_h = w * 2, h * 2
        # How far through the scene's movement each output frame is (0 → 1),
        # so the motion continues smoothly from one piece to the next
        length = max(span.end - span.first - 1, 1)
        frame = f"({piece.start - span.first}+on)"  # frame number within the scene
        progress = f"({frame}/{length})"
        zoom, x, y = motion_exprs(span.motion, progress, frame, fps)
        fit = _fit_filter(span.media, big_w, big_h, tag=out)
        return (
            f"[{label}]{fit},zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},"
            f"{tail}[{out}]"
        )
    if span.kind == "video":
        cover = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
        return f"[{label}]fps={fps},{cover},{tail}[{out}]"
    return f"[{label}]{tail}[{out}]"  # blank: black frames


def _scene_input(span: SceneSpan, piece: Piece, plan: RenderPlan) -> list[str]:
    if span.kind == "image":
        return ["-i", str(span.media)]
    if span.kind == "video":
        # Start the clip where this piece is in the scene; loop short clips
        offset = (piece.start - span.first) / plan.fps
        return ["-stream_loop", "-1", "-ss", f"{offset:.3f}", "-i", str(span.media)]
    color = f"color=c=black:s={plan.width}x{plan.height}:r={plan.fps}"
    return ["-f", "lavfi", "-i", color]


def _encoder_args(encoder: str, quality: Quality) -> list[str]:
    if encoder == "qsv":
        level = "22" if quality == "final" else "30"
        return ["-c:v", "h264_qsv", "-global_quality", level, "-pix_fmt", "nv12"]
    preset, crf = ("veryfast", "20") if quality == "final" else ("ultrafast", "28")
    return ["-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p"]


def piece_command(
    plan: RenderPlan, piece: Piece, output: Path, encoder: str, quality: Quality
) -> list[str]:
    """The ffmpeg command line that renders one piece."""
    args = ["ffmpeg", "-y", "-v", "error"]
    chains = []
    for n, scene_index in enumerate(piece.scenes):
        span = plan.spans[scene_index]
        args += _scene_input(span, piece, plan)
        chains.append(_scene_chain(span, piece, plan, f"{n}:v", f"s{n}"))

    if piece.transition:
        seconds = piece.frames / plan.fps
        chains.append(
            f"[s0][s1]xfade=transition={piece.transition}:duration={seconds:.4f}:offset=0,"
            # make sure the piece has exactly the right number of frames
            f"tpad=stop_mode=clone:stop=2,trim=end_frame={piece.frames}[mix]"
        )
    else:
        chains.append("[s0]null[mix]")
    # Atmosphere FX (grain, colour looks...) go over the finished picture
    chains.append(f"[mix]{plan.fx}[look]" if plan.fx else "[mix]null[look]")
    if plan.captions:
        # Captions on top of everything. The subtitles use the whole video's clock,
        # so shift this piece to its real time, draw them, then shift it back.
        offset = piece.start / plan.fps
        chains.append(
            f"[look]setpts=PTS+{offset:.6f}/TB,ass={plan.captions}:fontsdir=fonts,"
            "setpts=PTS-STARTPTS[v]"
        )
    else:
        chains.append("[look]null[v]")

    return args + [
        "-filter_complex", ";".join(chains), "-map", "[v]",
        "-frames:v", str(piece.frames), "-r", str(plan.fps),
        *_encoder_args(encoder, quality), "-an", str(output),
    ]  # fmt: skip


def _run_ffmpeg(args: list[str], cwd: Path | None = None) -> None:
    result = subprocess.run(args, capture_output=True, text=True, check=False, cwd=cwd)
    if result.returncode != 0:
        lines = "\n".join(result.stderr.strip().splitlines()[-6:])
        raise MediaError(f"FFmpeg failed:\n{lines}")


# ---------------------------------------------------------------- render


def render_project(
    project: Project,
    folder: Path,
    aspect: AspectRatio,
    quality: Quality = "final",
    on_progress: Callable[[int, int], None] | None = None,
    workers: int = 2,
    size: tuple[int, int] | None = None,
    fps: int | None = None,
    encoder: str | None = None,
    output: Path | None = None,
    caption_words: list | None = None,
) -> Path:
    """Render the project to renders/<quality>_<aspect>.mp4 and return its path.

    `output` renders somewhere else (used for short previews); `caption_words`
    uses these words instead of the project's captions/words.json.
    """
    folder = folder.resolve()  # FFmpeg runs inside the work folder, so use full paths
    plan = plan_render(
        project, folder, aspect, quality, size=size, fps=fps,
        need_caption_file=caption_words is None,
    )  # fmt: skip
    encoder = encoder or detect_encoder()
    name = f"{'video' if quality == 'final' else 'preview'}_{aspect.replace(':', 'x')}"
    output = output or folder / "renders" / f"{name}.mp4"
    work = output.parent / f".work_{output.stem}"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    total_steps = len(plan.pieces) + 1  # +1 for the final join
    done = 0

    def report() -> None:
        if on_progress:
            on_progress(done, total_steps)

    report()
    paths = [work / f"piece_{n:04d}.mp4" for n in range(len(plan.pieces))]

    if project.captions.enabled:
        ass = caption_file(project, folder, aspect, plan.width, plan.height, caption_words)
        (work / "captions.ass").write_text(ass, encoding="utf-8")
        if caption_words is None:
            # keep a copy next to the other caption files, e.g. for editing in Aegisub
            (folder / "captions" / f"captions_{aspect.replace(':', 'x')}.ass").write_text(
                ass, encoding="utf-8"
            )
        # the subtitle engine loads the bundled fonts from this folder
        shutil.copytree(FONTS_DIR, work / "fonts", ignore=shutil.ignore_patterns("licenses"))
        plan.captions = "captions.ass"

    def render_piece(n: int) -> None:
        command = piece_command(plan, plan.pieces[n], paths[n], encoder, quality)
        _run_ffmpeg(command, cwd=work)

    try:
        # Two pieces at a time keeps a 4-core laptop busy without running out of memory
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            for _ in pool.map(render_piece, range(len(plan.pieces))):
                done += 1
                report()

        list_file = work / "pieces.txt"
        list_file.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in paths), encoding="utf-8"
        )
        tmp_output = output.with_suffix(".tmp.mp4")
        total_seconds = plan.total_frames / plan.fps
        # Voice + music + sound effects, mixed into one soundtrack
        audio_inputs, audio_graph, audio_out = build_mix(project, folder, total_seconds)
        _run_ffmpeg(
            [
                "ffmpeg", "-y", "-v", "error",
                "-f", "concat", "-safe", "0", "-i", str(list_file),
                *audio_inputs,
                "-filter_complex", audio_graph,
                "-map", "0:v", "-map", audio_out, "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k",
                "-t", f"{total_seconds:.3f}",
                "-movflags", "+faststart", str(tmp_output),
            ]
        )  # fmt: skip
        os.replace(tmp_output, output)
        credits = credits_text(project)
        if credits:  # music that asks for credit: ready to paste into the description
            (folder / "meta").mkdir(exist_ok=True)
            (folder / "meta" / "credits.txt").write_text(credits, encoding="utf-8")
        done += 1
        report()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return output
