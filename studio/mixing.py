"""Mix the voiceover with music and sound effects.

Everything becomes one FFmpeg audio graph:

    voice ──────────────┬──────────────────────────────┐
                        └─(key)─┐                       ├─ amix ─ limiter ─ out
    music (duck=True) ─────── compressor ("ducking") ──┤
    sound FX / other music ────────────────────────────┘

"Ducking": a compressor listens to the voice and turns the music down while
someone is speaking, then lets it come back up in the pauses.
"""

import re
from pathlib import Path

from studio.media import probe_duration
from studio.models import AudioClip, Project

AUDIO_FORMAT = "aformat=sample_rates=48000:channel_layouts=stereo"


def clip_length(clip: AudioClip, folder: Path, total: float) -> float:
    """How many seconds of this clip are heard in a video of `total` seconds."""
    room = total - clip.start
    if room <= 0:
        return 0.0
    if clip.loop:
        length = clip.duration or room
    else:
        available = probe_duration(folder / clip.path) - clip.offset
        length = min(clip.duration or available, available)
    return max(0.0, min(length, room))


def build_mix(
    project: Project, folder: Path, total: float, first_input: int = 1
) -> tuple[list[str], str, str]:
    """FFmpeg inputs, filter graph and output label for the finished soundtrack.

    Input number `first_input` must be the voiceover; the music and sound files
    are added after it. Returns ([...input args], "filter graph", "[label]").
    """
    inputs: list[str] = ["-i", str(folder / project.audio)]
    hidden = set(project.hidden_tracks)
    voice_volume = 0.0 if "voice" in hidden else project.voice_volume
    delay = round(project.voice_start * 1000)
    late = f",adelay={delay}|{delay}" if delay else ""
    chains = [f"[{first_input}:a]{AUDIO_FORMAT},volume={voice_volume:.3f}{late}[voice]"]
    ducked, plain = [], []

    n = first_input
    for clip in project.audio_clips:
        if clip.kind in hidden:  # muted track
            continue
        length = clip_length(clip, folder, total)
        if length < 0.05:
            continue
        n += 1
        if clip.loop:
            # repeat the file forever; atrim below cuts it to the right length
            inputs += ["-stream_loop", "-1"]
        inputs += ["-i", str(folder / clip.path)]

        fade_in = min(clip.fade_in, length / 2)
        fade_out = min(clip.fade_out, length / 2)
        delay = round(clip.start * 1000)
        steps = [
            f"atrim=start={clip.offset:.3f}:duration={length:.3f}",
            "asetpts=PTS-STARTPTS",
            AUDIO_FORMAT,
            f"volume={clip.volume:.3f}",
        ]
        if fade_in > 0:
            steps.append(f"afade=t=in:d={fade_in:.3f}")
        if fade_out > 0:
            steps.append(f"afade=t=out:st={length - fade_out:.3f}:d={fade_out:.3f}")
        steps.append(f"adelay={delay}|{delay}")
        label = f"c{n}"
        chains.append(f"[{n}:a]{','.join(steps)}[{label}]")
        (ducked if clip.duck and clip.kind == "music" else plain).append(label)

    voice_mix = "voice"
    if ducked:
        chains[0] = chains[0].replace("[voice]", "[voice0]")
        chains.append("[voice0]asplit=2[voice][vkey]")
        if len(ducked) > 1:
            joined = "".join(f"[{d}]" for d in ducked)
            chains.append(f"{joined}amix=inputs={len(ducked)}:normalize=0[duckin]")
            source = "duckin"
        else:
            source = ducked[0]
        chains.append(
            f"[{source}][vkey]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[ducked]"
        )
        plain = ["ducked", *plain]

    labels = [voice_mix, *plain]
    if len(labels) == 1:
        chains.append("[voice]alimiter=limit=0.95[aout]")
    else:
        joined = "".join(f"[{label}]" for label in labels)
        chains.append(
            f"{joined}amix=inputs={len(labels)}:duration=first:dropout_transition=0:normalize=0,"
            "alimiter=limit=0.95[aout]"
        )
    return inputs, ";".join(chains), "[aout]"


def credits_text(project: Project) -> str:
    """Attribution lines for music and stickers that need it (for the video description)."""
    lines = []
    for clip in project.audio_clips:
        if clip.credit and clip.credit not in lines:
            lines.append(clip.credit)
    text = ""
    if lines:
        text = "Music & sounds:\n" + "\n".join(f"• {line}" for line in lines) + "\n"
    emoji = re.compile(r"images/sticker-[0-9a-f-]+\.png")  # the app's own stickers: no credit
    if any(emoji.fullmatch(o.media) for o in project.overlays):
        text += (
            "Emoji stickers: Twemoji by Twitter, Inc. and other contributors, "
            "CC-BY 4.0 (https://github.com/jdecked/twemoji)\n"
        )
    return text
