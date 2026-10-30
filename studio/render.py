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
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from studio.cancel import NEVER, CancelToken
from studio.captions import CAPTION_STYLES, build_ass, caption_file
from studio.effects import (
    AUTO_MOTIONS,
    MOTIONS,
    colour_fx_filter,
    frame_fx_filter,
    motion_exprs,
    xfade_name,
)
from studio.masks import apply_mask, make_mask
from studio.media import MediaError, detect_encoder, probe_size
from studio.mixing import build_mix, credits_text
from studio.models import AspectRatio, EffectClip, Project, Visual
from studio.text_styles import with_texts
from studio.video_effects import effect_graph, transition_graph
from studio.visuals import (
    BLEND_MODES,
    fit_filter,
    key_filters,
    look_filters,
    move_filters,
    needs_layering,
    place_on_black,
    position,
)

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
ANIMATED_STICKER = ".apng"  # loops forever, like a picture (the app's own stickers)
COVER_FRAMES = 3  # an export's cover is shown on this many first frames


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
    visual: Visual = field(default_factory=Visual)
    speed: float = 1.0
    mask_file: str | None = None  # made in the work folder by render_project

    @property
    def kind(self) -> str:
        if self.media is None:
            return "blank"
        return "image" if self.media.suffix.lower() in IMAGE_EXTENSIONS else "video"


@dataclass
class OverlaySpan:
    """A picture or clip drawn on top of the scenes, in frames (end is exclusive)."""

    media: Path
    first: int
    end: int
    offset: float  # seconds into a video clip at `first`
    layer: int
    visual: Visual
    speed: float = 1.0
    anim_in: str = "none"
    anim_out: str = "none"
    in_seconds: float = 0.5
    out_seconds: float = 0.5
    mask_file: str | None = None
    content: tuple[int, int] | None = None  # exact picture size when masked

    @property
    def is_video(self) -> bool:
        return self.media.suffix.lower() not in (*IMAGE_EXTENSIONS, ANIMATED_STICKER)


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
class EffectSpan:
    """A video effect, in frames (end is exclusive), with its exact times in seconds."""

    clip: EffectClip
    first: int
    end: int
    start_s: float
    end_s: float


@dataclass
class RenderPlan:
    width: int
    height: int
    fps: int
    total_frames: int
    spans: list[SceneSpan]
    pieces: list[Piece] = field(default_factory=list)
    overlays: list[OverlaySpan] = field(default_factory=list)
    effects: list[EffectSpan] = field(default_factory=list)
    fx: str | None = None  # FFmpeg filters applied to every frame (atmosphere FX)
    colour: str | None = None  # colour-only looks, applied to each scene's picture
    cover: str | None = None  # a picture shown on the first frames (the export's cover)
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
    if not project.audio or not project.video_duration:
        raise RenderError("Add a voiceover first: the video's length comes from it")
    if not project.scenes:
        raise RenderError("The project has no scenes")
    if project.scenes[-1].start >= project.video_duration:
        raise RenderError("The last scene starts after the voiceover has ended")

    missing = [s.media for s in project.scenes if s.media and not (folder / s.media).is_file()]
    if missing:
        raise RenderError(f"Missing media files: {', '.join(missing)}")
    lost_layers = [o.media for o in project.overlays if not (folder / o.media).is_file()]
    if lost_layers:
        raise RenderError(f"Missing overlay files: {', '.join(lost_layers)}")
    lost_sounds = [c.name or c.path for c in project.audio_clips if not (folder / c.path).is_file()]
    if lost_sounds:
        raise RenderError(f"Missing music/sound files: {', '.join(lost_sounds)}")
    has_words = (folder / "captions" / "words.json").is_file()
    if project.captions.enabled and need_caption_file and not has_words:
        raise RenderError("Captions are on but haven't been made yet: press 'Make captions'")

    width, height = size or SIZES[quality][aspect]
    fps = fps or FPS[quality]
    total = round(project.video_duration * fps)
    hidden = set(project.hidden_tracks)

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
                media=(folder / scene.media) if scene.media and "picture" not in hidden else None,
                first=starts[i] - fades[i],
                end=ends[i],
                motion=motion,
                visual=scene.visual,
                speed=scene.speed,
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

    overlays = []
    for o in sorted(
        [] if "overlays" in hidden else project.overlays, key=lambda o: (o.layer, o.start)
    ):
        first = round(o.start * fps)
        end = min(total, round((o.start + o.duration) * fps))
        if end > first:
            overlays.append(
                OverlaySpan(
                    folder / o.media, first, end, o.offset, o.layer, o.visual, o.speed,
                    o.anim_in, o.anim_out, o.anim_in_duration, o.anim_out_duration,
                )
            )  # fmt: skip

    effects = []
    for e in sorted([] if "effects" in hidden else project.effects, key=lambda e: e.start):
        end_s = min(e.start + e.duration, total / fps)
        first, end = round(e.start * fps), round(end_s * fps)
        if end > first:
            effects.append(EffectSpan(e, first, end, e.start, end_s))

    return RenderPlan(
        width, height, fps, total, spans, pieces,
        overlays=overlays, effects=effects, fx=frame_fx_filter(project.fx),
        colour=colour_fx_filter(project.fx),
    )  # fmt: skip


# ---------------------------------------------------------------- filters


def _fit_filter(media: Path, width: int, height: int, tag: str, fit: str = "auto") -> str:
    """Make a picture exactly width×height (see visuals.fit_filter)."""
    ratio = None
    if fit == "auto":
        image_w, image_h = probe_size(media)
        ratio = (image_w / image_h) / (width / height)
    return fit_filter(fit, width, height, tag, ratio)


def _scene_chain(
    span: SceneSpan, piece: Piece, plan: RenderPlan, label: str, out: str, mask: str | None = None
) -> str:
    """Filter chain that draws one scene's frames for one piece."""
    w, h, fps, frames = plan.width, plan.height, plan.fps, piece.frames
    v = span.visual
    look = look_filters(v, span.kind == "video")
    tail = ",".join([f"setsar=1,settb=1/{fps},trim=end_frame={frames},setpts=PTS-STARTPTS", *look])
    if needs_layering(v):
        # draw the scene, then key / mask / move / scale / fade it over black
        layered = place_on_black(v, w, h, fps, frames / fps, f"{out}r", out, mask=mask)
        return _scene_frames(span, piece, plan, label, f"{out}r", tail) + ";" + layered
    return _scene_frames(span, piece, plan, label, out, tail)


def _scene_frames(
    span: SceneSpan, piece: Piece, plan: RenderPlan, label: str, out: str, tail: str
) -> str:
    w, h, fps, frames = plan.width, plan.height, plan.fps, piece.frames
    fit_mode = span.visual.fit

    colour = f"{plan.colour}," if plan.colour else ""
    if span.kind == "image":
        # Work on a bigger copy so slow zooms stay smooth instead of jittery: twice the
        # size up to 1080p, 1.5× for 2K / 4K (already plenty of pixels to move between)
        grow = 2 if w * h <= 1920 * 1088 else 1.5
        big_w, big_h = round(w * grow / 2) * 2, round(h * grow / 2) * 2
        # How far through the scene's movement each output frame is (0 → 1),
        # so the motion continues smoothly from one piece to the next
        length = max(span.end - span.first - 1, 1)
        frame = f"({piece.start - span.first}+on)"  # frame number within the scene
        progress = f"({frame}/{length})"
        zoom, x, y = motion_exprs(span.motion, progress, frame, fps)
        fit = _fit_filter(span.media, big_w, big_h, tag=out, fit=fit_mode)
        # The picture is still: its colour look and the conversion to video colours
        # (yuv420p) are done once here, not on every frame the zoom makes (≈4× faster,
        # same result: the video is yuv420p in the end anyway).
        return (
            f"[{label}]{fit},{colour}format=yuv420p,"
            f"zoompan=z='{zoom}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},"
            f"{tail}[{out}]"
        )
    if span.kind == "video":
        # clips fill the frame unless you choose otherwise
        fit = fit_filter("fill" if fit_mode == "auto" else fit_mode, w, h, tag=out)
        speed = f"setpts=(PTS-STARTPTS)/{span.speed:.4f}," if span.speed != 1 else ""
        return f"[{label}]{speed}fps={fps},{fit},{colour}{tail}[{out}]"
    return f"[{label}]{colour}{tail}[{out}]"  # blank: black frames


def _scene_input(span: SceneSpan, piece: Piece, plan: RenderPlan) -> list[str]:
    if span.kind == "image":
        return ["-i", str(span.media)]
    if span.kind == "video":
        # Start the clip where this piece is in the scene; loop short clips
        offset = (piece.start - span.first) / plan.fps * span.speed
        return ["-stream_loop", "-1", "-ss", f"{offset:.3f}", "-i", str(span.media)]
    color = f"color=c=black:s={plan.width}x{plan.height}:r={plan.fps}"
    return ["-f", "lavfi", "-i", color]


def _overlay_input(o: OverlaySpan, piece: Piece, plan: RenderPlan) -> list[str]:
    from_frame = max(o.first, piece.start)
    seconds = (min(o.end, piece.end) - from_frame) / plan.fps
    if o.media.suffix.lower() == ANIMATED_STICKER:  # play the sticker's loop over and over
        return ["-f", "apng", "-ignore_loop", "0", "-t", f"{seconds:.3f}", "-i", str(o.media)]
    if not o.is_video:
        return [
            "-loop",
            "1",
            "-framerate",
            str(plan.fps),
            "-t",
            f"{seconds:.3f}",
            "-i",
            str(o.media),
        ]
    skip = o.offset + (from_frame - o.first) / plan.fps * o.speed
    return ["-ss", f"{skip:.3f}", "-t", f"{seconds * o.speed:.3f}", "-i", str(o.media)]


def _mask_input(mask_file: str, piece: Piece, plan: RenderPlan) -> list[str]:
    seconds = piece.frames / plan.fps + 1
    return ["-loop", "1", "-framerate", str(plan.fps), "-t", f"{seconds:.3f}", "-i", mask_file]


# Where a sliding overlay comes from / goes to (in frame widths and heights)
_SLIDES = {"slide-left": (1, 0), "slide-right": (-1, 0), "slide-up": (0, 1), "slide-down": (0, -1)}


def _overlay_motion(o: OverlaySpan, a: float, b: float) -> tuple[list[str], str, str]:
    """In / out animations: (layer filters, extra x, extra y). a, b: on / off time."""
    filters, dx, dy = [], "", ""
    din, dout = min(o.in_seconds, (b - a) / 2), min(o.out_seconds, (b - a) / 2)
    p_in = f"clip((t-{a:.4f})/{din:.4f},0,1)"
    p_out = f"clip((t-{b - dout:.4f})/{dout:.4f},0,1)"
    if o.anim_in == "fade":
        filters.append(f"fade=t=in:st={max(0, a):.4f}:d={max(0.04, din + min(0, a)):.4f}:alpha=1")
    if o.anim_out == "fade":
        filters.append(f"fade=t=out:st={max(0, b - dout):.4f}:d={dout:.4f}:alpha=1")
    grow = []
    if o.anim_in == "zoom":
        grow.append(f"(0.3+0.7*{p_in})")
    if o.anim_in == "pop":
        grow.append(f"if(lt({p_in},0.7),0.5+0.6*{p_in}/0.7,1.1-0.1*({p_in}-0.7)/0.3)")
    if o.anim_out in ("zoom", "pop"):
        grow.append(f"(1-0.95*{p_out})")
    if grow:
        f = "*".join(grow)
        filters.append(
            f"scale=w='max(2,trunc(iw*{f}/2)*2)':h='max(2,trunc(ih*{f}/2)*2)':eval=frame"
        )
    if o.anim_in in _SLIDES:
        sx, sy = _SLIDES[o.anim_in]
        dx += f"+{sx}*W*(1-{p_in})" if sx else ""
        dy += f"+{sy}*H*(1-{p_in})" if sy else ""
    if o.anim_out in _SLIDES:
        sx, sy = _SLIDES[o.anim_out]
        dx += f"-{sx}*W*{p_out}" if sx else ""
        dy += f"-{sy}*H*{p_out}" if sy else ""
    return filters, dx, dy


def _overlay_chain(
    o: OverlaySpan, piece: Piece, plan: RenderPlan, label: str, base: str, out: str,
    mask: str | None = None,
) -> str:  # fmt: skip
    """Draw one overlay over [base] while it's on screen in this piece."""
    w, h, fps = plan.width, plan.height, plan.fps
    v = o.visual
    start = (max(o.first, piece.start) - piece.start) / fps
    end = (min(o.end, piece.end) - piece.start) / fps
    when = f"between(t,{start:.4f},{end - 0.0001:.4f})"
    fit = v.fit if v.fit != "auto" else "fit"
    if o.content:  # masked: exactly the size the mask was made for
        size = f"scale={o.content[0]}:{o.content[1]}"
    elif fit == "fit":
        size = f"scale={w}:{h}:force_original_aspect_ratio=decrease"  # whole picture, no bars
    else:
        size = fit_filter(fit, w, h, tag=f"{out}f")
    look = ",".join(look_filters(v, o.is_video)) or "null"
    mode = BLEND_MODES.get(v.blend)
    moves = move_filters(v, use_alpha_for_opacity=mode is None)
    shift = f"setpts=PTS-STARTPTS+{start:.4f}/TB"  # appear at the right moment
    on_at = (o.first - piece.start) / fps  # may be before this piece: animations continue
    off_at = (o.end - piece.start) / fps
    animate, dx, dy = _overlay_motion(o, on_at, off_at)
    tail = ",".join([*moves, shift, *animate])
    speed = f"setpts=(PTS-STARTPTS)/{o.speed:.4f}," if o.is_video and o.speed != 1 else ""
    keyed = f"[{label}]{speed}fps={fps},setsar=1,{size},{look},{','.join(key_filters(v))}"
    if mask:
        layer = (
            f"{keyed}[{out}k];{apply_mask(f'{out}k', mask, o.content, f'{out}m')};"
            f"[{out}m]{tail}[{out}l]"
        )
    else:
        layer = f"{keyed},{tail}[{out}l]"
    x, y = position(v)
    x, y = x + dx, y + dy
    if mode is None:
        return (
            f"{layer};[{base}][{out}l]overlay=x='{x}':y='{y}':enable='{when}':eof_action=pass"
            f":format=auto,format=yuv420p[{out}]"
        )
    # Blend modes work on whole frames: put the layer on a neutral background first
    name, neutral = mode
    seconds = piece.frames / fps
    return (
        f"{layer};color=c={neutral}:s={w}x{h}:r={fps}:d={seconds + 1:.3f},format=rgba[{out}c];"
        f"[{out}c][{out}l]overlay=x='{x}':y='{y}':eof_action=pass:format=auto,format=gbrp,"
        f"trim=end_frame={piece.frames}[{out}p];"
        f"[{base}]format=gbrp[{out}b];"  # blend in RGB, or colours mix up
        f"[{out}b][{out}p]blend=all_mode={name}:all_opacity={v.opacity:.3f}:enable='{when}',"
        f"format=yuv420p[{out}]"
    )


def _encoder_args(encoder: str, quality: Quality) -> list[str]:
    if encoder == "qsv":
        level = "22" if quality == "final" else "30"
        return ["-c:v", "h264_qsv", "-global_quality", level, "-pix_fmt", "nv12"]
    preset, crf = ("veryfast", "20") if quality == "final" else ("ultrafast", "28")
    return ["-c:v", "libx264", "-preset", preset, "-crf", crf, "-pix_fmt", "yuv420p"]


def piece_command(
    plan: RenderPlan, piece: Piece, output: Path, encoder: str, quality: Quality,
    video_args: list[str] | None = None,
) -> list[str]:  # fmt: skip
    """The ffmpeg command line that renders one piece (`video_args`: your own encoder)."""
    args = ["ffmpeg", "-y", "-v", "error"]
    chains = []
    for n, scene_index in enumerate(piece.scenes):
        span = plan.spans[scene_index]
        index = args.count("-i")
        args += _scene_input(span, piece, plan)
        mask = None
        if span.mask_file:
            mask = f"{args.count('-i')}:v"
            args += _mask_input(span.mask_file, piece, plan)
        chains.append(_scene_chain(span, piece, plan, f"{index}:v", f"s{n}", mask))

    if piece.transition and piece.transition.startswith("@"):
        seconds = piece.frames / plan.fps
        name = piece.transition[1:]
        chains.append(transition_graph(name, seconds, plan.width, plan.height, plan.fps))
    elif piece.transition:
        seconds = piece.frames / plan.fps
        chains.append(
            f"[s0][s1]xfade=transition={piece.transition}:duration={seconds:.4f}:offset=0,"
            # make sure the piece has exactly the right number of frames
            f"tpad=stop_mode=clone:stop=2,trim=end_frame={piece.frames}[mix]"
        )
    else:
        chains.append("[s0]null[mix]")
    # Overlays (picture-in-picture, green screen…) on top of the scenes
    base = "mix"
    for k, layer in enumerate(
        o for o in plan.overlays if o.first < piece.end and o.end > piece.start
    ):
        index = args.count("-i")
        args += _overlay_input(layer, piece, plan)
        mask = None
        if layer.mask_file:
            mask = f"{args.count('-i')}:v"
            args += _mask_input(layer.mask_file, piece, plan)
        chains.append(_overlay_chain(layer, piece, plan, f"{index}:v", base, f"ov{k}", mask))
        base = f"ov{k}"
    # From here on the piece runs on the whole video's clock, so effects and captions
    # know exactly when they are; it's shifted back at the end.
    offset = piece.start / plan.fps
    chains.append(f"[{base}]setpts=PTS+{offset:.6f}/TB[clock]")
    base = "clock"
    active = [e for e in plan.effects if e.first < piece.end and e.end > piece.start]
    for k, e in enumerate(active):
        chains.append(
            effect_graph(
                e.clip, base, f"fx{k}", e.start_s, e.end_s, plan.width, plan.height,
                plan.fps, piece.frames / plan.fps, offset,
            )
        )  # fmt: skip
        base = f"fx{k}"
    # Atmosphere FX (grain, vignette, flicker...) go over the finished picture
    chains.append(f"[{base}]{plan.fx}[look]" if plan.fx else f"[{base}]null[look]")
    # Captions on top of everything
    captions = f"ass={plan.captions}:fontsdir=fonts," if plan.captions else ""
    if plan.cover and piece.start == 0:
        # the export's cover on the first frames (what platforms show before play)
        cover = args.count("-i")
        args += ["-i", plan.cover]
        chains.append(f"[look]{captions}setpts=PTS-STARTPTS[pre]")
        chains.append(f"[pre][{cover}:v]overlay=enable='lt(n,{COVER_FRAMES})'[v]")
    else:
        chains.append(f"[look]{captions}setpts=PTS-STARTPTS[v]")

    return args + [
        "-filter_complex", ";".join(chains), "-map", "[v]",
        "-frames:v", str(piece.frames), "-r", str(plan.fps),
        *(video_args or _encoder_args(encoder, quality)), "-an", str(output),
    ]  # fmt: skip


def _run_ffmpeg(args: list[str], cwd: Path | None = None, cancel: CancelToken = NEVER) -> None:
    result = cancel.run(args, cwd=cwd)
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
    workers: int | None = None,
    size: tuple[int, int] | None = None,
    fps: int | None = None,
    encoder: str | None = None,
    output: Path | None = None,
    caption_words: list | None = None,
    video_args: list[str] | None = None,
    cancel: CancelToken = NEVER,
    cover: Path | None = None,
) -> Path:
    """Render the project to renders/<quality>_<aspect>.mp4 and return its path.

    `output` renders somewhere else (the export folder, short previews); `caption_words`
    uses these words instead of the project's captions/words.json; `video_args` are
    FFmpeg's video encoder options (the export window's codec and bit rate).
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
    # the pieces use the video's own container (RLE only fits in .mov)
    paths = [work / f"piece_{n:04d}{output.suffix}" for n in range(len(plan.pieces))]
    if cover:
        plan.cover = str(cover.resolve())
    tmp_output = output.with_suffix(f".tmp{output.suffix}")

    show_captions = project.captions.enabled and "captions" not in project.hidden_tracks
    texts = [] if "text" in project.hidden_tracks else project.texts
    if show_captions or texts:
        if show_captions:
            ass = caption_file(project, folder, aspect, plan.width, plan.height, caption_words)
            if caption_words is None:
                # keep a copy next to the other caption files, e.g. for editing in Aegisub
                (folder / "captions").mkdir(exist_ok=True)
                (folder / "captions" / f"captions_{aspect.replace(':', 'x')}.ass").write_text(
                    ass, encoding="utf-8"
                )
        else:  # titles only: an empty caption file to add them to
            ass = build_ass([], CAPTION_STYLES[0], plan.width, plan.height, aspect)
        ass = with_texts(ass, texts, plan.width, plan.height, aspect)
        (work / "captions.ass").write_text(ass, encoding="utf-8")
        # the subtitle engine loads the bundled fonts from this folder
        shutil.copytree(FONTS_DIR, work / "fonts", ignore=shutil.ignore_patterns("licenses"))
        plan.captions = "captions.ass"

    # Mask pictures, one per masked scene / overlay (in the shape of that picture)
    for span in plan.spans:
        if span.visual.mask.shape != "none" and span.media is not None:
            span.mask_file = make_mask(span.visual.mask, plan.width / plan.height, work)
    for o in plan.overlays:
        if o.visual.mask.shape == "none":
            continue
        if (o.visual.fit if o.visual.fit != "auto" else "fit") == "fit":
            mw, mh = probe_size(o.media)
            k = min(plan.width / mw, plan.height / mh)
            o.content = (max(2, round(mw * k / 2) * 2), max(2, round(mh * k / 2) * 2))
        else:
            o.content = (plan.width, plan.height)
        o.mask_file = make_mask(o.visual.mask, o.content[0] / o.content[1], work)

    def render_piece(n: int) -> None:
        command = piece_command(plan, plan.pieces[n], paths[n], encoder, quality, video_args)
        _run_ffmpeg(command, cwd=work, cancel=cancel)

    try:
        # Most filters use one processor core each, so several pieces at once keep every
        # core busy: one piece per core (at least 2, at most 6 so memory stays fine)
        workers = workers or max(2, min(os.cpu_count() or 2, 6))
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            for _ in pool.map(render_piece, range(len(plan.pieces))):
                done += 1
                report()

        list_file = work / "pieces.txt"
        list_file.write_text(
            "\n".join(f"file '{p.resolve().as_posix()}'" for p in paths), encoding="utf-8"
        )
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
            ],
            cancel=cancel,
        )  # fmt: skip
        os.replace(tmp_output, output)
        credits = credits_text(project)
        if credits:  # music that asks for credit: ready to paste into the description
            (folder / "meta").mkdir(exist_ok=True)
            (folder / "meta" / "credits.txt").write_text(credits, encoding="utf-8")
        done += 1
        report()
    finally:  # a failed render (e.g. a full drive) leaves nothing half-written behind
        shutil.rmtree(work, ignore_errors=True)
        tmp_output.unlink(missing_ok=True)
    return output
