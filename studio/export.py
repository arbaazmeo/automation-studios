"""The export window's settings and the export itself (like CapCut's Export).

One export can make several files at once, all named after the video and saved in the
chosen folder: the video (resolution, bit rate, codec, format, frame rate), the
soundtrack on its own (MP3, WAV, AAC, FLAC), a GIF, and the captions (SRT, VTT, TXT).
"""

import json
import os
import re
import shutil
import subprocess
from collections.abc import Callable
from functools import cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from studio.cancel import NEVER, CancelToken
from studio.captions import build_srt, group_words
from studio.cover import make_cover
from studio.media import MediaError
from studio.mixing import build_mix, credits_text
from studio.models import AspectRatio, Project
from studio.render import plan_render, render_project
from studio.sound_library import SOUNDS_BY_ID
from studio.storage import BAD_NAME, check_space
from studio.voice import Word

Resolution = Literal["480p", "720p", "1080p", "2K", "4K"]
Codec = Literal["h264", "hevc", "av1", "rle"]
FrameRate = Literal["24", "25", "29.97", "30", "50", "59.94", "60"]

# the short side of the picture for each resolution (9:16 and 1:1 too)
SHORT_SIDE = {"480p": 480, "720p": 720, "1080p": 1080, "2K": 1440, "4K": 2160}
# "Recommended" bit rate (kbit/s) at 30 fps; Lower ×0.6, Higher ×1.6
RECOMMENDED_KBPS = {"480p": 2500, "720p": 5000, "1080p": 10000, "2K": 16000, "4K": 35000}
BITRATE_FACTOR = {"lower": 0.6, "recommended": 1.0, "higher": 1.6}
# the same picture quality needs fewer bits with newer codecs
CODEC_FACTOR = {"h264": 1.0, "hevc": 0.6, "av1": 0.5}
FRACTIONAL = {"29.97": "30000/1001", "59.94": "60000/1001"}
GIF_SHORT_SIDE = {"240p": 240, "320p": 320, "480p": 480}
AUDIO = {
    "mp3": (".mp3", ["-c:a", "libmp3lame", "-b:a", "320k"]),
    "wav": (".wav", ["-c:a", "pcm_s16le"]),
    "aac": (".m4a", ["-c:a", "aac", "-b:a", "256k"]),
    "flac": (".flac", ["-c:a", "flac"]),
}


class VideoExport(BaseModel):
    enabled: bool = True
    resolution: Resolution = "1080p"
    bitrate: Literal["lower", "recommended", "higher", "custom"] = "recommended"
    custom_kbps: int = Field(10000, ge=300, le=200_000, description="With bitrate 'custom'")
    codec: Codec = "h264"
    format: Literal["mp4", "mov"] = "mp4"
    fps: FrameRate = "30"


class AudioExport(BaseModel):
    enabled: bool = False
    format: Literal["mp3", "wav", "aac", "flac"] = "mp3"


class GifExport(BaseModel):
    enabled: bool = False
    resolution: Literal["240p", "320p", "480p"] = "240p"


class CaptionsExport(BaseModel):
    enabled: bool = False
    format: Literal["srt", "vtt", "txt"] = "srt"


class ExportSettings(BaseModel):
    name: str = Field("", max_length=120, description="File name without extension")
    folder: str | None = None  # None: the project's renders folder
    aspect: AspectRatio = "16:9"
    video: VideoExport = Field(default_factory=VideoExport)
    audio: AudioExport = Field(default_factory=AudioExport)
    gif: GifExport = Field(default_factory=GifExport)
    captions: CaptionsExport = Field(default_factory=CaptionsExport)
    cover_at_start: bool = True


class ExportError(ValueError):
    pass


# ---------------------------------------------------------------- what this computer can do


@cache
def _encoders() -> str:
    try:
        return subprocess.run(
            ["ffmpeg", "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        ).stdout
    except OSError:
        return ""


def codec_encoder(codec: Codec) -> str | None:
    """The FFmpeg encoder used for a codec, or None if this FFmpeg can't make it."""
    choices = {
        "h264": ["libx264"],
        "hevc": ["libx265", "hevc_qsv"],
        "av1": ["libsvtav1", "libaom-av1"],
        "rle": ["qtrle"],
    }[codec]
    listed = _encoders()
    return next((name for name in choices if f" {name} " in listed), None)


def available_codecs() -> dict[str, bool]:
    return {
        codec: codec_encoder(codec) is not None
        or (codec != "rle" and gpu_encoder(codec) is not None)
        for codec in ("h264", "hevc", "av1", "rle")
    }


# ---------------------------------------------------------------- sizes and encoder options


def frame_size(resolution: str, aspect: AspectRatio) -> tuple[int, int]:
    short = SHORT_SIDE[resolution]
    long = round(short * 16 / 9 / 2) * 2
    return {"16:9": (long, short), "9:16": (short, long), "1:1": (short, short)}[aspect]


def video_kbps(v: VideoExport) -> int:
    """The bit rate the video is made with (RLE has none: it is lossless and huge)."""
    if v.bitrate == "custom":
        return v.custom_kbps
    base = RECOMMENDED_KBPS[v.resolution] * BITRATE_FACTOR[v.bitrate]
    fast = 1.5 if float(v.fps) > 30 else 1.0
    return round(base * fast * CODEC_FACTOR.get(v.codec, 1.0))


def estimate_bytes(settings: ExportSettings, seconds: float) -> int:
    """Roughly how big the files will be (shown at the bottom of the export window)."""
    total = 0.0
    v = settings.video
    if v.enabled:
        if v.codec == "rle":
            w, h = frame_size(v.resolution, settings.aspect)
            total += w * h * 3 * float(v.fps) * seconds * 0.25  # RLE squeezes very little
        else:
            total += video_kbps(v) * 1000 / 8 * seconds
        total += 192_000 / 8 * seconds  # its sound
    if settings.audio.enabled:
        per_second = {"mp3": 40_000, "wav": 176_400, "aac": 32_000, "flac": 90_000}
        total += per_second[settings.audio.format] * seconds
    if settings.gif.enabled:
        short = GIF_SHORT_SIDE[settings.gif.resolution]
        total += short * short * 1.8 * 12 * seconds * 0.12
    return int(total)


def _cpu_args(name: str, k: int) -> list[str]:
    rate = ["-b:v", f"{k}k", "-maxrate", f"{round(k * 1.5)}k", "-bufsize", f"{k * 2}k"]
    if name == "libx264":
        return ["-c:v", "libx264", "-preset", "veryfast", *rate, "-pix_fmt", "yuv420p"]
    if name == "libx265":  # hvc1: so iPhones, Macs and Windows' player recognise it
        return [
            "-c:v",
            "libx265",
            "-preset",
            "fast",
            *rate,
            "-pix_fmt",
            "yuv420p",
            "-tag:v",
            "hvc1",
        ]
    if name == "hevc_qsv":
        return ["-c:v", "hevc_qsv", *rate, "-tag:v", "hvc1"]
    if name == "libsvtav1":
        return ["-c:v", "libsvtav1", "-preset", "8", "-b:v", f"{k}k", "-pix_fmt", "yuv420p"]
    return ["-c:v", "libaom-av1", "-cpu-used", "6", "-row-mt", "1", "-b:v", f"{k}k",
            "-pix_fmt", "yuv420p"]  # fmt: skip


# Graphics-card encoders, tried in this order: NVIDIA (NVENC), Intel (Quick Sync), AMD
# (AMF). At the same bit rate their quality-first presets look as good as the CPU's
# "veryfast" x264 the app uses, and they encode many times faster.
GPU_VENDORS = ("nvenc", "qsv", "amf")
GPU_CODEC = {"h264": "h264", "hevc": "hevc", "av1": "av1"}


def _gpu_args(name: str, k: int) -> list[str]:
    rate = ["-b:v", f"{k}k", "-maxrate", f"{round(k * 1.5)}k", "-bufsize", f"{k * 2}k"]
    tag = ["-tag:v", "hvc1"] if name.startswith("hevc") else []
    if name.endswith("_nvenc"):
        return ["-c:v", name, "-preset", "p6", "-tune", "hq", "-rc", "vbr", *rate,
                "-spatial-aq", "1", "-pix_fmt", "yuv420p", *tag]  # fmt: skip
    if name.endswith("_qsv"):
        return ["-c:v", name, "-preset", "medium", *rate, "-pix_fmt", "nv12", *tag]
    return ["-c:v", name, "-quality", "quality", "-rc", "vbr_peak", *rate,
            "-pix_fmt", "nv12", *tag]  # fmt: skip


@cache
def gpu_encoder(codec: str) -> str | None:
    """The graphics-card encoder that really works on this computer for `codec`
    (tried with a tiny test video, with the same options as a real export), or None.
    STUDIO_VIDEO_ENCODER=x264 (or cpu) in .env turns graphics-card encoding off."""
    if os.environ.get("STUDIO_VIDEO_ENCODER", "auto").lower() in ("x264", "cpu"):
        return None
    listed = _encoders()
    for vendor in GPU_VENDORS:
        name = f"{GPU_CODEC[codec]}_{vendor}"
        if f" {name} " not in listed:
            continue
        test = subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=0.5",
             *_gpu_args(name, 2000), "-f", "null", "-"],
            capture_output=True, check=False,
        )  # fmt: skip
        if test.returncode == 0:
            return name
    return None


def encoder_args(v: VideoExport, cpu_only: bool = False) -> list[str]:
    """FFmpeg options for the chosen codec and bit rate: the graphics card when it can,
    otherwise the processor."""
    if v.codec == "rle":
        if codec_encoder("rle") is None:
            raise ExportError("This computer's FFmpeg can't make RLE videos")
        return ["-c:v", "qtrle", "-pix_fmt", "rgb24"]
    k = video_kbps(v)
    gpu = None if cpu_only else gpu_encoder(v.codec)
    if gpu:
        return _gpu_args(gpu, k)
    name = codec_encoder(v.codec)
    if name is None:
        raise ExportError(
            f"This computer's FFmpeg can't make {v.codec.upper()} videos. "
            "Choose H.264, or install the full FFmpeg build (gyan.dev 'full')."
        )
    return _cpu_args(name, k)


def uses_gpu(args: list[str]) -> bool:
    return any(a.endswith(("_nvenc", "_qsv", "_amf")) for a in args)


# ---------------------------------------------------------------- the files


def output_names(settings: ExportSettings, folder: Path) -> dict[str, Path]:
    """Where each file goes: {"video": …, "audio": …, "gif": …, "captions": …}."""
    name = BAD_NAME.sub("", settings.name).strip(" .") or "video"
    v = settings.video
    files = {}
    if v.enabled:
        files["video"] = folder / f"{name}.{'mov' if v.codec == 'rle' else v.format}"
    if settings.audio.enabled:
        files["audio"] = folder / f"{name}{AUDIO[settings.audio.format][0]}"
    if settings.gif.enabled:
        files["gif"] = folder / f"{name}.gif"
    if settings.captions.enabled:
        files["captions"] = folder / f"{name}.{settings.captions.format}"
    if not files:
        raise ExportError("Tick at least one thing to export: video, audio, GIF or captions")
    return files


def captions_text(words: list[Word], kind: str) -> str:
    if kind == "srt":
        return build_srt(words)
    groups = group_words(words, max_words=8)
    if kind == "txt":
        return "\n".join(" ".join(w.text for w in g) for g in groups) + "\n"

    def stamp(seconds: float) -> str:
        ms = max(0, round(seconds * 1000))
        h, rest = divmod(ms, 3_600_000)
        m, rest = divmod(rest, 60_000)
        s, ms = divmod(rest, 1000)
        return f"{h:02d}:{m:02d}:{s:02d}.{ms:03d}"

    cues = [
        f"{stamp(g[0].start)} --> {stamp(g[-1].end)}\n{' '.join(w.text for w in g)}" for g in groups
    ]
    return "WEBVTT\n\n" + "\n\n".join(cues) + "\n"


def _run(args: list[str], what: str, cancel: CancelToken = NEVER) -> None:
    result = cancel.run(args)
    if result.returncode != 0:
        lines = "\n".join(result.stderr.strip().splitlines()[-6:])
        raise MediaError(f"FFmpeg failed ({what}):\n{lines}")


def only_main(args: list[str]) -> list[str]:
    """Encoder options for the main picture only (stream 0), not the cover thumbnail."""
    per_stream = {"-c:v", "-b:v", "-maxrate", "-bufsize", "-pix_fmt", "-tag:v"}
    return [f"{a}:0" if a in per_stream and a.endswith(":v") else
            f"{a}:v:0" if a in per_stream else a for a in args]  # fmt: skip


def _finish_video(
    raw: Path, target: Path, v: VideoExport, cover: Path | None, cancel: CancelToken = NEVER,
) -> None:  # fmt: skip
    """The finished video from the rendered one. Usually just a copy (no new encoding:
    the pieces were made with the chosen codec and the cover is already on the first
    frames) that adds the cover as the file's thumbnail. Only 29.97 / 59.94 fps
    needs encoding again (the pieces are made at 30 / 60)."""
    needs_encode = v.fps in FRACTIONAL
    tmp = target.with_name(f"{target.stem}.tmp{target.suffix}")

    def command(encoding: list[str]) -> list[str]:
        args = ["ffmpeg", "-y", "-v", "error", "-i", str(raw)]
        if cover:
            args += ["-i", str(cover)]
        if needs_encode:
            args += ["-filter_complex", f"[0:v]fps={FRACTIONAL[v.fps]}[vf]", "-map", "[vf]"]
            args += only_main(encoding)
        else:
            args += ["-map", "0:v", "-c:v", "copy"]
            if v.codec == "hevc":
                args += ["-tag:v:0", "hvc1"]  # so iPhones, Macs and Windows' player play it
        args += ["-map", "0:a?", "-c:a", "aac" if needs_encode else "copy", "-b:a", "192k"]
        if cover and target.suffix in (".mp4", ".mov"):
            # the cover as the file's thumbnail (Explorer, Finder and players show it)
            args += ["-map", "1:v", "-c:v:1", "mjpeg", "-disposition:v:1", "attached_pic"]
        return [*args, "-movflags", "+faststart", str(tmp)]

    encoding = encoder_args(v) if needs_encode else []
    try:
        try:
            _run(command(encoding), "finishing the video", cancel)
        except MediaError:
            if not uses_gpu(encoding):
                raise
            # the graphics card failed: encode on the processor instead
            _run(command(encoder_args(v, cpu_only=True)), "finishing the video", cancel)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)


def run_export(
    project: Project, folder: Path, settings: ExportSettings, target: Path,
    on_progress: Callable[[int, int], None] | None = None, encoder: str | None = None,
    cancel: CancelToken = NEVER,
) -> dict[str, Path]:  # fmt: skip
    """Make every ticked file in `target` (a folder). Returns {kind: file}."""
    folder = folder.resolve()
    files = output_names(settings, target)
    v = settings.video
    seconds = project.video_duration or 0
    if v.enabled or settings.gif.enabled:
        plan_render(project, folder, settings.aspect, "final")  # quick checks first
    check_space(target, estimate_bytes(settings, seconds) * 2 + 80_000_000)

    last = [0]  # steps of the video render; one more step for everything after it

    def progress(done: int, total: int) -> None:
        last[0] = total
        if on_progress:
            on_progress(done, total + 1)

    made: dict[str, Path] = {}
    work = target / f".export_{BAD_NAME.sub('', settings.name) or 'video'}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        video = files.get("video")
        if video or "gif" in files:
            render_fps = round(float(v.fps))
            size = frame_size(v.resolution if video else "480p", settings.aspect)
            raw = work / f"raw{video.suffix if video else '.mp4'}"
            cover = None
            if video:
                try:
                    cover = make_cover(
                        project, folder, settings.aspect, work / "cover.png", size=size
                    )
                except (ValueError, MediaError):
                    cover = None  # no cover possible (e.g. its picture was deleted): skip it
            # The pieces are made straight in the chosen codec and bit rate (one encoding
            # only), except for 29.97 / 59.94 fps: then a near-lossless copy first.
            final_args = encoder_args(v) if video else None
            if video and v.fps not in FRACTIONAL:
                video_args = final_args
            else:
                video_args = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
                              "-pix_fmt", "yuv420p"]  # fmt: skip

            def render(args: list[str]) -> None:
                render_project(
                    project, folder, settings.aspect, "final", on_progress=progress,
                    size=size, fps=render_fps, encoder=encoder, output=raw, cancel=cancel,
                    video_args=args, cover=cover if settings.cover_at_start else None,
                )  # fmt: skip

            try:
                render(video_args)
            except MediaError:
                if not uses_gpu(video_args):
                    raise
                # the graphics card failed (old driver, busy...): do it on the processor
                render(encoder_args(v, cpu_only=True))
            if video:
                _finish_video(raw, video, v, cover, cancel)
                made["video"] = video
            if "gif" in files:
                short = GIF_SHORT_SIDE[settings.gif.resolution]
                scale = f"scale=-2:{short}" if settings.aspect != "9:16" else f"scale={short}:-2"
                _run(
                    ["ffmpeg", "-y", "-v", "error", "-i", str(raw), "-filter_complex",
                     f"fps=12,{scale}:flags=lanczos,split[a][b];[a]palettegen=max_colors=128[p];"
                     "[b][p]paletteuse=dither=bayer:bayer_scale=4",
                     "-loop", "0", str(work / "out.gif")],
                    "making the GIF", cancel,
                )  # fmt: skip
                os.replace(work / "out.gif", files["gif"])  # only finished files reach the folder
                made["gif"] = files["gif"]
        if "audio" in files:
            ext, codec = AUDIO[settings.audio.format]
            inputs, graph, out = build_mix(project, folder, seconds, first_input=0)
            _run(
                ["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", graph, "-map", out,
                 "-t", f"{seconds:.3f}", *codec, str(work / f"out{ext}")],
                "making the soundtrack", cancel,
            )  # fmt: skip
            os.replace(work / f"out{ext}", files["audio"])
            made["audio"] = files["audio"]
        if "captions" in files:
            words_file = folder / "captions" / "words.json"
            if not words_file.is_file():
                raise ExportError("There are no captions yet: make them in the Captions step")
            words = [Word(**w) for w in json.loads(words_file.read_text("utf-8"))]
            files["captions"].write_text(captions_text(words, settings.captions.format), "utf-8")
            made["captions"] = files["captions"]
        credits = credits_text(project)
        if credits:
            (folder / "meta").mkdir(exist_ok=True)
            (folder / "meta" / "credits.txt").write_text(credits, encoding="utf-8")
        if on_progress:
            on_progress(last[0] + 1, last[0] + 1)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    return made


# ---------------------------------------------------------------- copyright check


class RightsItem(BaseModel):
    name: str
    kind: str  # music, sound, sticker
    status: Literal["ok", "credit", "check"]
    note: str


def copyright_report(project: Project) -> list[RightsItem]:
    """What each sound and sticker is allowed for, from where it came from.

    Built-in sounds and the app's stickers are free; library music under Creative
    Commons needs its credit (which the app writes for you); files you brought
    yourself can't be checked: make sure you have the rights.
    """
    items = []
    for clip in project.audio_clips:
        name = clip.name or Path(clip.path).name
        kind = "music" if clip.kind == "music" else "sound"
        builtin = re.sub(r"-\d+$", "", Path(clip.path).stem) in SOUNDS_BY_ID
        if builtin and not clip.credit:
            items.append(
                RightsItem(name=name, kind=kind, status="ok", note="Made by the app: free to use")
            )
        elif clip.credit:
            items.append(
                RightsItem(
                    name=name, kind=kind, status="credit", note=f"Free with credit: {clip.credit}"
                )
            )
        else:
            items.append(
                RightsItem(
                    name=name,
                    kind=kind,
                    status="check",
                    note="Your own file: only use it if you made it or have the rights",
                )  # fmt: skip
            )
    for o in project.overlays:
        file = Path(o.media).name
        if file.startswith("sticker-") and file.endswith(".apng"):
            items.append(
                RightsItem(
                    name=file[8:-5],
                    kind="sticker",
                    status="ok",
                    note="Made by the app: free to use",
                )
            )
        elif file.startswith("sticker-"):
            items.append(
                RightsItem(
                    name=file[8:-4],
                    kind="sticker",
                    status="credit",
                    note="Twemoji emoji, CC-BY 4.0: credit added",
                )
            )
    return items
