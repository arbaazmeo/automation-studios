"""The visual style library: transitions, camera motions, atmosphere FX and templates.

Everything here is plain FFmpeg filters, so it costs nothing extra and works offline.
To add a new look, add one line to the right dictionary below.
"""

import functools
import re
import subprocess

from pydantic import BaseModel

# ---------------------------------------------------------------- transitions

# Friendly name → FFmpeg "xfade" transition. "cut" means no transition at all.
TRANSITIONS: dict[str, str | None] = {
    "cut": None,
    # fades
    "fade": "fade",
    "fade-fast": "fadefast",
    "fade-slow": "fadeslow",
    "fade-black": "fadeblack",
    "fade-white": "fadewhite",
    "fade-grays": "fadegrays",
    "pixel-dissolve": "dissolve",
    "distance": "distance",
    # wipes
    "wipe-left": "wipeleft",
    "wipe-right": "wiperight",
    "wipe-up": "wipeup",
    "wipe-down": "wipedown",
    "wipe-top-left": "wipetl",
    "wipe-top-right": "wipetr",
    "wipe-bottom-left": "wipebl",
    "wipe-bottom-right": "wipebr",
    # slides and pushes
    "slide-left": "slideleft",
    "slide-right": "slideright",
    "slide-up": "slideup",
    "slide-down": "slidedown",
    "smooth-left": "smoothleft",
    "smooth-right": "smoothright",
    "smooth-up": "smoothup",
    "smooth-down": "smoothdown",
    "cover-left": "coverleft",
    "cover-right": "coverright",
    "cover-up": "coverup",
    "cover-down": "coverdown",
    "reveal-left": "revealleft",
    "reveal-right": "revealright",
    "reveal-up": "revealup",
    "reveal-down": "revealdown",
    # shapes
    "circle-open": "circleopen",
    "circle-close": "circleclose",
    "circle-crop": "circlecrop",
    "rect-crop": "rectcrop",
    "radial": "radial",
    "vertical-open": "vertopen",
    "vertical-close": "vertclose",
    "horizontal-open": "horzopen",
    "horizontal-close": "horzclose",
    # diagonals
    "diagonal-top-left": "diagtl",
    "diagonal-top-right": "diagtr",
    "diagonal-bottom-left": "diagbl",
    "diagonal-bottom-right": "diagbr",
    # slices and wind
    "slices-left": "hlslice",
    "slices-right": "hrslice",
    "slices-up": "vuslice",
    "slices-down": "vdslice",
    "wind-left": "hlwind",
    "wind-right": "hrwind",
    "wind-up": "vuwind",
    "wind-down": "vdwind",
    # effects
    "pixelize": "pixelize",
    "blur": "hblur",
    "zoom-in": "zoomin",
    "squeeze-horizontal": "squeezeh",
    "squeeze-vertical": "squeezev",
    # made by the app (studio/video_effects.transition_graph), not by xfade
    "flash": "@flash",
    "glitch": "@glitch",
    "spin": "@spin",
    "pull-in": "@pull-in",
    "pull-out": "@pull-out",
    "zoom-blur": "@zoom-blur",
}

# Transitions every FFmpeg from version 5 has, used if detection fails
_SAFE = {
    "fade", "fadeblack", "fadewhite", "dissolve", "wipeleft", "wiperight", "slideleft",
    "slideright", "slideup", "slidedown", "circleopen", "circleclose", "radial",
    "smoothleft", "smoothright", "pixelize", "hblur", "zoomin", "diagtl", "squeezeh",
}  # fmt: skip


@functools.cache
def _ffmpeg_xfade_names() -> set[str]:
    """Ask this computer's FFmpeg which xfade transitions it knows (older versions know fewer)."""
    try:
        text = subprocess.run(
            ["ffmpeg", "-hide_banner", "-h", "filter=xfade"],
            capture_output=True, text=True, check=False, timeout=20,
        ).stdout  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return _SAFE
    names = set(re.findall(r"^\s+(\w+)\s+-?\d+\s", text, flags=re.MULTILINE))
    return names if "fade" in names else _SAFE


def available_transitions() -> list[str]:
    """Friendly names of the transitions this computer's FFmpeg can do."""
    known = _ffmpeg_xfade_names()
    return [
        name for name, xfade in TRANSITIONS.items()
        if xfade is None or xfade.startswith("@") or xfade in known
    ]  # fmt: skip


def xfade_name(transition: str) -> str | None:
    """FFmpeg name for a transition; unknown or unsupported ones become a plain fade."""
    if transition not in TRANSITIONS:
        return "fade"
    xfade = TRANSITIONS[transition]
    if xfade is not None and not xfade.startswith("@") and xfade not in _ffmpeg_xfade_names():
        return "fade"
    return xfade


# ---------------------------------------------------------------- camera motions

# "auto" picks a different motion for each scene from this list
AUTO_MOTIONS = ["zoom-in", "pan-right", "zoom-out", "pan-left", "ken-burns", "diagonal-down"]

MOTIONS = [
    "auto", "zoom-in", "zoom-out", "zoom-in-fast", "zoom-out-fast", "slow-zoom",
    "pan-left", "pan-right", "pan-up", "pan-down", "diagonal-down", "diagonal-up",
    "ken-burns", "drift", "pulse", "shake", "none",
]  # fmt: skip


def motion_exprs(motion: str, progress: str, frame: str, fps: int) -> tuple[str, str, str]:
    """FFmpeg zoompan expressions (zoom, x, y) for a camera motion.

    progress goes from 0 to 1 over the scene; frame counts frames from the scene's start.
    """
    cx, cy = "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"  # keep the picture centred
    room_x, room_y = "(iw-iw/zoom)", "(ih-ih/zoom)"  # how far the camera can move
    seconds = f"({frame}/{fps})"
    table = {
        "zoom-in": (f"1+0.15*{progress}", cx, cy),
        "zoom-out": (f"1.15-0.15*{progress}", cx, cy),
        "zoom-in-fast": (f"1+0.35*{progress}", cx, cy),
        "zoom-out-fast": (f"1.35-0.35*{progress}", cx, cy),
        "slow-zoom": (f"1+0.06*{progress}", cx, cy),
        "pan-left": ("1.12", f"{room_x}*(1-{progress})", cy),
        "pan-right": ("1.12", f"{room_x}*{progress}", cy),
        "pan-up": ("1.12", cx, f"{room_y}*(1-{progress})"),
        "pan-down": ("1.12", cx, f"{room_y}*{progress}"),
        "diagonal-down": ("1.15", f"{room_x}*{progress}", f"{room_y}*{progress}"),
        "diagonal-up": ("1.15", f"{room_x}*(1-{progress})", f"{room_y}*(1-{progress})"),
        "ken-burns": (f"1+0.12*{progress}", f"{room_x}*{progress}", cy),
        "drift": (
            "1.1",
            f"{room_x}*(0.5+0.4*sin({seconds}*0.6))",
            f"{room_y}*(0.5+0.3*cos({seconds}*0.45))",
        ),
        "pulse": (f"1.06+0.04*sin({seconds}*2.1)", cx, cy),
        "shake": (
            "1.08",
            f"{room_x}*(0.5+0.25*sin({seconds}*23))",
            f"{room_y}*(0.5+0.25*cos({seconds}*19))",
        ),
    }
    return table.get(motion, ("1", "0", "0"))


# ---------------------------------------------------------------- atmosphere FX

# Name → FFmpeg filters applied to the whole picture. Several can be combined.
FX: dict[str, str] = {
    # film texture
    "grain": "noise=alls=10:allf=t+u",
    "heavy-grain": "noise=alls=24:allf=t+u",
    "vignette": "vignette=PI/4.5",
    "strong-vignette": "vignette=PI/3",
    "flicker": "eq=brightness='0.025*sin(2*PI*t*7)':eval=frame",
    "letterbox": (
        "drawbox=x=0:y=0:w=iw:h=ih*0.1:color=black:t=fill,"
        "drawbox=x=0:y=ih*0.9:w=iw:h=ih*0.1:color=black:t=fill"
    ),
    "sharpen": "unsharp=5:5:0.8",
    "soft-glow": (
        "split=2[fxa][fxb];[fxb]gblur=sigma=8[fxc];[fxa][fxc]blend=all_mode=screen:all_opacity=0.25"
    ),
    "dreamy": (
        "split=2[fxa][fxb];[fxb]gblur=sigma=16[fxc];[fxa][fxc]blend=all_mode=screen:all_opacity=0.4"
    ),
    "vhs": "rgbashift=rh=3:bh=-3,noise=alls=8:allf=t,eq=saturation=1.25",
    # colour looks
    "warm": "colorbalance=rs=0.08:gs=0.02:bs=-0.08",
    "cool": "colorbalance=rs=-0.06:bs=0.08",
    "teal-orange": "colorbalance=rs=-0.08:bs=0.08:rh=0.08:bh=-0.08",
    "golden-hour": "colorbalance=rm=0.1:gm=0.04:bm=-0.1,eq=saturation=1.1",
    "night": "colorbalance=bs=0.15:bm=0.08,eq=brightness=-0.08:saturation=0.8",
    "sepia": "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131",
    "black-white": "hue=s=0",
    "faded": "eq=contrast=0.85:saturation=0.8:brightness=0.03",
    "vivid": "eq=saturation=1.35:contrast=1.08",
    "dark-moody": "eq=brightness=-0.06:contrast=1.15:saturation=0.75",
    "horror": "hue=s=0.3,eq=contrast=1.25:brightness=-0.05",
    "old-film": (
        "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131,"
        "noise=alls=18:allf=t+u,eq=brightness='0.03*sin(2*PI*t*6)':eval=frame,vignette=PI/3.5"
    ),
}


def fx_filter(names: list[str]) -> str | None:
    """One FFmpeg filter chain for a list of FX names (unknown names are ignored)."""
    parts = [FX[name] for name in names if name in FX]
    # "soft-glow" and "dreamy" use inner labels, so only one of them can run at a time
    blends = [p for p in parts if "split=" in p]
    parts = [p for p in parts if "split=" not in p] + blends[:1]
    if not parts:
        return None
    # A blend has to come first in a chain that uses labels, so put it first
    parts.sort(key=lambda p: "split=" not in p)
    return ",".join(parts)


# ---------------------------------------------------------------- templates


class Template(BaseModel):
    """A ready-made style: one transition, one camera motion and some FX."""

    name: str
    description: str
    transition: str
    motion: str
    fx: list[str]


TEMPLATES = [
    Template(name="documentary", description="Calm, warm and classic",
             transition="fade", motion="ken-burns", fx=["warm", "vignette", "grain"]),
    Template(name="bedtime-story", description="Soft, glowing and slow",
             transition="fade-slow", motion="slow-zoom", fx=["dreamy", "warm", "vignette"]),
    Template(name="horror", description="Dark, shaky and grainy",
             transition="fade-black", motion="shake",
             fx=["horror", "heavy-grain", "strong-vignette"]),
    Template(name="old-history", description="Like an old film reel",
             transition="fade", motion="auto", fx=["old-film"]),
    Template(name="cinematic", description="Movie look with black bars",
             transition="fade-black", motion="auto", fx=["teal-orange", "letterbox", "grain"]),
    Template(name="energetic-shorts", description="Punchy zooms for Shorts/Reels",
             transition="zoom-in", motion="zoom-in-fast", fx=["vivid", "sharpen"]),
    Template(name="clean-explainer", description="Simple and modern",
             transition="slide-left", motion="slow-zoom", fx=[]),
    Template(name="retro-vhs", description="80s tape look",
             transition="pixelize", motion="drift", fx=["vhs", "grain"]),
    Template(name="noir", description="Black and white detective style",
             transition="fade", motion="slow-zoom", fx=["black-white", "strong-vignette", "grain"]),
    Template(name="nature", description="Bright colours, gentle pans",
             transition="smooth-left", motion="pan-right", fx=["vivid", "golden-hour"]),
    Template(name="mystery", description="Moody and slowly drifting",
             transition="circle-close", motion="drift", fx=["dark-moody", "vignette", "cool"]),
    Template(name="kids", description="Bright and bouncy",
             transition="circle-open", motion="pulse", fx=["vivid", "soft-glow"]),
]  # fmt: skip
