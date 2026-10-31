"""Built-in music beds and sound effects, made by the app itself.

Every sound here is synthesised by FFmpeg from maths (sine waves, noise, envelopes),
so it needs no internet, has no licence to worry about and never needs a credit.
A sound is made the first time someone asks for it and kept in the cache folder.

Music beds loop seamlessly: each one repeats exactly every `LOOP` seconds, and we
render two loops and keep the second one, so echoes from the end flow into the start.
"""

import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from studio.media import MediaError

VERSION = 2  # bump when a recipe changes, so cached files are made again

Kind = Literal["music", "sfx"]


class Sound(BaseModel):
    id: str
    kind: Kind
    name: str
    category: str
    description: str
    duration: float


def _hz(midi: float) -> float:
    return 440 * 2 ** ((midi - 69) / 12)


def _f(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- music helpers
# x = time inside the current step, so every note starts fresh (no clicks, exact loops)


def _pad(chords: list[list[int]], seg: float, gain: float = 0.08, fade: float = 1.2) -> str:
    """Sustained chords, one every `seg` seconds, swelling in and out."""
    loop = seg * len(chords)
    x = f"mod(t,{_f(seg)})"
    env = f"min(1,{x}/{_f(fade)})*min(1,({_f(seg)}-{x})/{_f(fade)})"
    parts = []
    for i, chord in enumerate(chords):
        tones = "+".join(f"sin(2*PI*{_f(_hz(m))}*{x})" for m in chord)
        parts.append(f"eq(floor(mod(t,{_f(loop)})/{_f(seg)}),{i})*({tones})")
    return f"{_f(gain)}*{env}*({'+'.join(parts)})"


def _pluck(notes: list[int | None], step: float, gain: float = 0.12, decay: float = 6) -> str:
    """A plucked / bell-like note every `step` seconds (None = rest)."""
    loop = step * len(notes)
    x = f"mod(t,{_f(step)})"
    env = f"min(1,{x}*200)*exp(-{x}*{_f(decay)})"
    parts = []
    for i, m in enumerate(notes):
        if m is None:
            continue
        f = _hz(m)
        tone = f"(sin(2*PI*{_f(f)}*{x})+0.3*sin(4*PI*{_f(f)}*{x}))"
        parts.append(f"eq(floor(mod(t,{_f(loop)})/{_f(step)}),{i})*{tone}")
    return f"{_f(gain)}*{env}*({'+'.join(parts)})"


def _kick(step: float, gain: float = 0.5, pattern: str = "x") -> str:
    """A soft kick drum on the 'x' steps of a pattern like 'x...x.x.'."""
    loop = step * len(pattern)
    x = f"mod(t,{_f(step)})"
    hits = "+".join(
        f"eq(floor(mod(t,{_f(loop)})/{_f(step)}),{i})" for i, c in enumerate(pattern) if c == "x"
    )
    return f"{_f(gain)}*({hits})*sin(2*PI*(50*{x}+3*(1-exp(-{x}*30))))*exp(-{x}*9)"


def _hat(step: float, gain: float = 0.05, pattern: str = "x") -> str:
    loop = step * len(pattern)
    x = f"mod(t,{_f(step)})"
    hits = "+".join(
        f"eq(floor(mod(t,{_f(loop)})/{_f(step)}),{i})" for i, c in enumerate(pattern) if c == "x"
    )
    return f"{_f(gain)}*({hits})*(2*random(0)-1)*exp(-{x}*60)"


def _drone(notes: list[int], loop: float, gain: float = 0.1, lfo: float = 0) -> str:
    """Notes held for the whole loop. Frequencies are nudged so they loop exactly."""
    tones = "+".join(f"sin(2*PI*{_f(round(_hz(m) * loop) / loop)}*t)" for m in notes)
    swell = f"(0.75+0.25*sin(2*PI*{_f(lfo)}*t))" if lfo else "1"
    return f"{_f(gain)}*{swell}*({tones})"


# ---------------------------------------------------------------- music recipes
# (expression, loop seconds, extra filters)

C, D, E, F, G, A, B = 60, 62, 64, 65, 67, 69, 71  # middle-octave notes (MIDI numbers)


# chord progressions (MIDI note numbers, lowest first)
POP = [[48, 55, 64, 67], [43, 50, 59, 67], [45, 52, 60, 64], [41, 48, 57, 65]]  # C G Am F
JAZZY = [[50, 53, 57, 60], [43, 47, 50, 53], [48, 52, 55, 59], [45, 48, 52, 55]]  # Dm7 G7 C Am7
WARM = [[41, 48, 57, 64], [48, 55, 64, 67], [45, 52, 60, 67], [43, 50, 59, 65]]  # F C Am G


def _music_recipes() -> dict[str, tuple[str, float, str]]:
    return {
        "calm-ambient": (
            _pad([[48, 55, 64, 71], [45, 52, 60, 67], [41, 48, 57, 64], [43, 50, 59, 62]], 8)
            + "+"
            + _pluck([72, None, 76, 79, None, 76, 74, None], 1.0, 0.05, 3),
            32,
            "lowpass=f=3500,aecho=0.8:0.6:250|500:0.35|0.2",
        ),
        "dark-mystery": (
            _drone([33, 40, 45], 30, 0.12, lfo=1 / 10)
            + "+"
            + _pad([[57, 60, 64], [56, 60, 63], [57, 60, 64], [53, 57, 60]], 7.5, 0.05, 2.5),
            30,
            "lowpass=f=1400,aecho=0.8:0.7:400|800:0.4|0.25",
        ),
        "suspense-pulse": (
            _drone([38, 45], 16, 0.1, lfo=1 / 8)
            + "+"
            + _kick(0.5, 0.45, "x.x.x.x.x.x.x.xx")
            + "+"
            + _pluck([74, None, None, 73, None, None, 74, None], 1.0, 0.04, 2),
            16,
            "lowpass=f=2500,aecho=0.8:0.5:300:0.3",
        ),
        "uplifting": (
            _pad(POP, 4, 0.06, 0.4)
            + "+"
            + _pluck([C + 12, E + 12, G + 12, E + 12, B, D + 12, G + 12, D + 12,
                      A, C + 12, E + 12, C + 12, A, C + 12, F + 12, C + 12], 0.5, 0.06, 5)
            + "+" + _kick(0.5, 0.35, "x...x...") + "+" + _hat(0.25, 0.03, ".x.x.x.x"),
            16,
            "aecho=0.8:0.4:180:0.25",
        ),
        "lofi-chill": (
            _pad(JAZZY, 4, 0.06, 0.5)
            + "+" + _kick(0.375, 0.4, "x.....x.x.......")
            + "+" + _hat(0.375, 0.035, "..x...x...x...x."),
            24,
            "lowpass=f=2200,aecho=0.8:0.5:120:0.3",
        ),
        "epic-drone": (
            _drone([26, 33, 38, 45], 32, 0.09, lfo=1 / 16)
            + "+"
            + _kick(2, 0.8, "x...x...x...x.x.")
            + "+"
            + _pad([[62, 69, 74], [60, 67, 72], [58, 65, 70], [57, 64, 69]], 8, 0.04, 2),
            32,
            "aecho=0.8:0.7:350|700:0.4|0.3",
        ),
        "dreamy-bells": (
            _drone([48, 55], 32, 0.05, lfo=1 / 8)
            + "+"
            + _pluck([79, 84, 76, None, 81, 79, None, 74, 76, None, 84, 81, 79, None, 76, None],
                     1.0, 0.06, 1.8),
            32,
            "aecho=0.8:0.7:450|900:0.4|0.3",
        ),
        "documentary-warm": (
            _pad(WARM, 6, 0.05, 1.5)
            + "+"
            + _pluck([65, 69, 72, 76, 72, 69], 1.0, 0.05, 2.5),
            24,
            "lowpass=f=3000,aecho=0.8:0.6:300|600:0.3|0.2",
        ),
    }  # fmt: skip


MUSIC = [
    Sound(id="calm-ambient", kind="music", name="Calm Ambient", category="Calm",
          description="Soft chords and gentle notes", duration=32),
    Sound(id="dreamy-bells", kind="music", name="Dreamy Bells", category="Calm",
          description="Floating bell melody", duration=32),
    Sound(id="documentary-warm", kind="music", name="Warm Documentary", category="Documentary",
          description="Warm, thoughtful background", duration=24),
    Sound(id="dark-mystery", kind="music", name="Dark Mystery", category="Dark",
          description="Low drone, unsettling chords", duration=30),
    Sound(id="suspense-pulse", kind="music", name="Suspense Pulse", category="Suspense",
          description="Heartbeat pulse and tension", duration=16),
    Sound(id="epic-drone", kind="music", name="Epic Drone", category="Epic",
          description="Huge low drone with big hits", duration=32),
    Sound(id="uplifting", kind="music", name="Uplifting", category="Happy",
          description="Bright arpeggios with a beat", duration=16),
    Sound(id="lofi-chill", kind="music", name="Lo-fi Chill", category="Chill",
          description="Mellow chords and a lazy beat", duration=24),
]  # fmt: skip


# ---------------------------------------------------------------- sound effects
# (lavfi filter graph ending in [out], duration)
N = "anoisesrc=c=pink:r=44100:a=0.6"
W = "anoisesrc=c=white:r=44100:a=0.5"


def _ev(expr: str, d: float) -> str:
    return f"aevalsrc='{expr}':s=44100:d={_f(d)}"


SFX_RECIPES: dict[str, tuple[str, float]] = {
    "whoosh": (f"{N}:d=1.2,lowpass=f=2500,highpass=f=200,"
               "volume='pow(sin(PI*t/1.2),3)*3':eval=frame[out]", 1.2),
    "swipe": (f"{W}:d=0.35,highpass=f=1500,lowpass=f=8000,"
              "volume='pow(sin(PI*t/0.35),2)*2':eval=frame[out]", 0.35),
    "reverse-whoosh": (f"{N}:d=1.0,lowpass=f=3000,highpass=f=300,"
                       "volume='pow(t/1.0,3)*3':eval=frame,afade=t=out:st=0.95:d=0.05[out]", 1.0),
    "riser": (_ev("0.45*pow(t/3,2)*sin(2*PI*(150*t+120*t*t))+0.04*(t/3)*(2*random(0)-1)", 3)
              + ",highpass=f=120[out]", 3),
    "sub-drop": (_ev("0.9*exp(-t*1.8)*sin(2*PI*(30*t+40*(1-exp(-t*3))/3))", 1.8) + "[out]", 1.8),
    "boom": (_ev("0.9*exp(-t*3)*sin(2*PI*(40*t+3*(1-exp(-t*20))))"
                 "+0.5*exp(-t*14)*(2*random(0)-1)", 2) + ",lowpass=f=900,"
             "aecho=0.8:0.6:120|240:0.3|0.2[out]", 2),
    "hit": (_ev("0.8*exp(-t*12)*sin(2*PI*(70*t+4*(1-exp(-t*40))))"
                "+0.4*exp(-t*25)*(2*random(0)-1)", 0.6) + "[out]", 0.6),
    "kick": (_ev("0.9*exp(-t*9)*sin(2*PI*(50*t+3*(1-exp(-t*30))))", 0.5) + "[out]", 0.5),
    "pop": (_ev("0.7*min(1,t*400)*exp(-t*35)*sin(2*PI*(900*t-2500*t*t))", 0.15) + "[out]", 0.15),
    "click": (_ev("0.6*exp(-t*400)*(2*random(0)-1)+0.4*exp(-t*300)*sin(2*PI*2000*t)", 0.05)
              + "[out]", 0.05),
    "ding": (_ev("0.4*min(1,t*300)*exp(-t*2.5)*(sin(2*PI*1320*t)+0.5*sin(2*PI*2640*t)"
                 "+0.25*sin(2*PI*3960*t))", 1.6) + "[out]", 1.6),
    "notification": (_ev("0.35*min(1,mod(t,0.18)*300)*exp(-mod(t,0.18)*14)*"
                         "if(lt(t,0.18),sin(2*PI*880*t),sin(2*PI*1320*t))", 0.6) + "[out]", 0.6),
    "bell": (_ev("0.35*min(1,t*300)*(exp(-t*1.2)*sin(2*PI*523*t)+0.6*exp(-t*1.8)*sin(2*PI*1307*t)"
                 "+0.4*exp(-t*2.6)*sin(2*PI*1961*t)+0.25*exp(-t*3.5)*sin(2*PI*2737*t))", 3)
             + "[out]", 3),
    "camera-shutter": (_ev("0.7*(exp(-t*120)+if(gt(t,0.09),exp(-(t-0.09)*90),0))"
                           "*(2*random(0)-1)", 0.3) + ",highpass=f=800[out]", 0.3),
    "typing": (_ev("0.5*exp(-mod(t,0.13)*180)*(2*random(0)-1)*gt(sin(t*37),-0.6)", 1.6)
               + ",highpass=f=1200[out]", 1.6),
    "glitch": (_ev("0.4*gt(sin(floor(t*25)*12.9898)*43758.5453-floor(sin(floor(t*25)*12.9898)"
                   "*43758.5453),0.35)*sgn(sin(2*PI*(200+1800*abs(sin(floor(t*25)*7.13)))*t))",
                   0.8) + "[out]", 0.8),
    "static": (f"{W}:d=1.0,bandpass=f=3000:width_type=h:w=4000,volume=1.5,"
               "afade=t=in:d=0.05,afade=t=out:st=0.85:d=0.15[out]", 1.0),
    "laser": (_ev("0.35*exp(-t*5)*sgn(sin(2*PI*(1500*t-1500*t*t)))", 0.45)
              + ",lowpass=f=5000[out]", 0.45),
    "beep-countdown": (_ev("0.3*lt(mod(t,1),0.15)*sin(2*PI*if(gte(t,3),1760,880)*t)", 3.4)
                       + "[out]", 3.4),
    "heartbeat": (_ev("0.9*(exp(-mod(t,1.0)*18)*sin(2*PI*55*mod(t,1.0))"
                      "+0.7*if(gt(mod(t,1.0),0.25),exp(-(mod(t,1.0)-0.25)*18),0)"
                      "*sin(2*PI*50*mod(t,1.0)))", 3) + ",lowpass=f=300[out]", 3),
    "tick-tock": (_ev("0.5*exp(-mod(t,0.5)*250)*sin(2*PI*if(lt(mod(t,1),0.5),2400,1800)*t)", 4)
                  + "[out]", 4),
    "drum-roll": (_ev("(0.3+0.7*t/2.5)*exp(-mod(t,0.05)*60)*(2*random(0)-1)", 2.5)
                  + ",lowpass=f=3000[out]", 2.5),
}  # fmt: skip

SFX = [
    Sound(id="whoosh", kind="sfx", name="Whoosh", category="Transitions",
          description="Air rushing past", duration=1.2),
    Sound(id="swipe", kind="sfx", name="Swipe", category="Transitions",
          description="Quick, short swish", duration=0.35),
    Sound(id="reverse-whoosh", kind="sfx", name="Reverse Whoosh", category="Transitions",
          description="Sucks in, then stops", duration=1.0),
    Sound(id="riser", kind="sfx", name="Riser", category="Transitions",
          description="Rising tension before a reveal", duration=3),
    Sound(id="sub-drop", kind="sfx", name="Sub Drop", category="Impacts",
          description="Deep falling bass", duration=1.8),
    Sound(id="boom", kind="sfx", name="Boom", category="Impacts",
          description="Cinematic impact", duration=2.25),
    Sound(id="hit", kind="sfx", name="Hit", category="Impacts",
          description="Short punchy hit", duration=0.6),
    Sound(id="kick", kind="sfx", name="Kick", category="Impacts",
          description="Single kick drum", duration=0.5),
    Sound(id="pop", kind="sfx", name="Pop", category="UI & pops",
          description="Bubble pop for text and stickers", duration=0.15),
    Sound(id="click", kind="sfx", name="Click", category="UI & pops",
          description="Mouse click", duration=0.05),
    Sound(id="ding", kind="sfx", name="Ding", category="UI & pops",
          description="Bright ding", duration=1.6),
    Sound(id="notification", kind="sfx", name="Notification", category="UI & pops",
          description="Two-tone alert", duration=0.6),
    Sound(id="bell", kind="sfx", name="Bell", category="UI & pops",
          description="Ringing bell", duration=3),
    Sound(id="camera-shutter", kind="sfx", name="Camera Shutter", category="UI & pops",
          description="Photo snap", duration=0.3),
    Sound(id="typing", kind="sfx", name="Typing", category="UI & pops",
          description="Keyboard typing", duration=1.6),
    Sound(id="glitch", kind="sfx", name="Glitch", category="Glitch & tech",
          description="Digital glitch stutter", duration=0.8),
    Sound(id="static", kind="sfx", name="Static Noise", category="Glitch & tech",
          description="TV static burst", duration=1.0),
    Sound(id="laser", kind="sfx", name="Laser", category="Glitch & tech",
          description="Sci-fi zap", duration=0.45),
    Sound(id="beep-countdown", kind="sfx", name="Countdown Beeps", category="Glitch & tech",
          description="3, 2, 1, go", duration=3.4),
    Sound(id="heartbeat", kind="sfx", name="Heartbeat", category="Tension",
          description="Slow heartbeat", duration=3),
    Sound(id="tick-tock", kind="sfx", name="Tick Tock", category="Tension",
          description="Clock ticking", duration=4),
    Sound(id="drum-roll", kind="sfx", name="Drum Roll", category="Tension",
          description="Building drum roll", duration=2.5),
]  # fmt: skip

SOUNDS = MUSIC + SFX
SOUNDS_BY_ID = {s.id: s for s in SOUNDS}
_lock = threading.Lock()


class UnknownSound(KeyError):
    pass


def _ffmpeg(args: list[str]) -> None:
    result = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if result.returncode != 0:
        raise MediaError(f"Couldn't make the sound: {result.stderr.strip()[-300:]}")


def _make(sound: Sound, target: Path) -> None:
    temp = target.with_name(f"{target.stem}.{uuid.uuid4().hex[:8]}.tmp.mp3")
    encode = ["-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "192k", str(temp)]
    if sound.kind == "music":
        expr, loop, extra = _music_recipes()[sound.id]
        # work out one loop, play it twice, keep the second: its start already
        # carries the echo of the end, so it repeats without a seam
        graph = (
            f"aevalsrc='{expr}':s=44100:d={_f(loop)},"
            f"aloop=loop=1:size={round(loop * 44100)},{extra},"
            f"atrim=start={_f(loop)}:end={_f(loop * 2)},asetpts=PTS-STARTPTS,"
            "loudnorm=I=-18:TP=-2,aresample=44100[out]"
        )
    else:
        recipe, _ = SFX_RECIPES[sound.id]
        graph = f"{recipe.removesuffix('[out]')},alimiter=limit=0.9,aresample=44100[out]"
    try:
        _ffmpeg(["-filter_complex", graph, "-map", "[out]", *encode])
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)


def sound_file(sound_id: str, cache_dir: Path) -> Path:
    """The MP3 of a built-in sound, made now if it isn't in the cache yet."""
    sound = SOUNDS_BY_ID.get(sound_id)
    if sound is None:
        raise UnknownSound(sound_id)
    target = Path(cache_dir) / "sounds" / f"{sound.id}-v{VERSION}.mp3"
    if target.is_file():
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    with _lock:
        if not target.is_file():
            _make(sound, target)
    return target


def copy_into(sound_id: str, cache_dir: Path, folder: Path) -> Path:
    """Copy a built-in sound into a project folder (so the project stands on its own)."""
    source = sound_file(sound_id, cache_dir)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{sound_id}.mp3"
    n = 2
    while target.exists():
        target = folder / f"{sound_id}-{n}.mp3"
        n += 1
    shutil.copyfile(source, target)
    return target


def warm_cache(cache_dir: Path) -> None:
    """Make every built-in sound ahead of time, so the library opens instantly later."""
    for sound in SOUNDS:
        try:
            sound_file(sound.id, cache_dir)
        except (MediaError, OSError):
            pass  # it will be tried again (with a clear error) when someone picks it
