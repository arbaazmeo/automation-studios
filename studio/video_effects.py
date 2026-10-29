"""Video effects you can drop on any part of the video, and the custom transitions.

Every effect is built from plain FFmpeg filters. In a rendered piece the picture runs on
the whole video's clock (see render.piece_command), so an effect between `start` and
`end` seconds is switched on with  enable='between(t,start,end)'.

`intensity` (0-100) makes each effect gentler or stronger.
"""

from pydantic import BaseModel

from studio.models import EffectClip


class EffectInfo(BaseModel):
    id: str
    name: str
    category: str
    description: str


# (id, name, category, description)
_TABLE = [
    ("fade-in-black", "Fade in (black)", "Basic", "Comes out of black"),
    ("fade-out-black", "Fade out (black)", "Basic", "Goes to black"),
    ("fade-in-white", "Fade in (white)", "Basic", "Comes out of white"),
    ("fade-out-white", "Fade out (white)", "Basic", "Goes to white"),
    ("flash", "Flash", "Basic", "A bright white flash"),
    ("strobe", "Strobe", "Basic", "Fast flashing light"),
    ("static", "TV static", "Retro", "Black-and-white noise"),
    ("black-noise", "Black noise", "Retro", "Dark, grainy noise"),
    ("vhs", "VHS", "Retro", "Old tape: scanlines, colour bleed"),
    ("old-film", "Old film", "Retro", "Sepia, grain and flicker"),
    ("glitch", "Glitch", "Glitch", "Digital glitches and jumps"),
    ("rgb-split", "RGB split", "Glitch", "Colours pulled apart"),
    ("pixelate", "Pixelate", "Glitch", "Big square pixels"),
    ("shake", "Shake", "Motion", "Camera shake"),
    ("zoom-pulse", "Zoom pulse", "Motion", "Beat-like zoom in and out"),
    ("zoom-in", "Zoom in", "Motion", "Pushes into the picture"),
    ("zoom-blur", "Zoom blur", "Motion", "Fast zoom with blur"),
    ("light-leak", "Light leak", "Light", "Warm light sweeping across"),
    ("film-burn", "Film burn", "Light", "Orange burning flares"),
    ("dream-glow", "Dream glow", "Light", "Soft, glowing picture"),
    ("black-white", "Black & white", "Color", "No colour"),
    ("sepia", "Sepia", "Color", "Warm brown, like old photos"),
    ("invert", "Invert", "Color", "Negative colours"),
    ("color-cycle", "Colour cycle", "Color", "Colours keep changing"),
    ("blur", "Blur", "Color", "Soft blur"),
    ("vignette", "Vignette", "Color", "Dark edges"),
    ("mirror", "Mirror", "Color", "Flipped left to right"),
    ("blink", "Blink", "Basic", "Eyelids closing and opening"),
    ("cinematic-bars", "Cinema bars", "Basic", "Black bars slide in, film look"),
    ("film-grain", "Film grain", "Retro", "Fine moving grain"),
    ("night-vision", "Night vision", "Retro", "Green, grainy night camera"),
    ("thermal", "Thermal", "Retro", "Heat camera colours"),
    ("posterize", "Posterize", "Retro", "Few flat colours, poster style"),
    ("rgb-shake", "RGB shake", "Glitch", "Colours jumping left and right"),
    ("earthquake", "Earthquake", "Motion", "Violent shaking"),
    ("heartbeat", "Heartbeat", "Motion", "Double zoom pulse like a heartbeat"),
    ("zoom-out", "Zoom out", "Motion", "Pulls back from the picture"),
    ("lens-flare", "Lens flare", "Light", "A bright flare sliding across"),
    ("sparkle", "Sparkle", "Light", "Twinkling sparkles"),
    ("glow-pulse", "Glow pulse", "Light", "Brightness gently pulsing"),
    ("neon-edges", "Neon edges", "Color", "Glowing coloured outlines"),
    ("sketch", "Sketch", "Color", "Pencil drawing"),
    ("kaleidoscope", "Kaleidoscope", "Color", "Four-way mirror"),
    ("split-screen", "Split screen", "Color", "Four copies in a grid"),
    ("flip-vertical", "Upside down", "Color", "Flipped top to bottom"),
    ("warm", "Warm", "Color", "Golden, warmer colours"),
    ("cool", "Cool", "Color", "Blue, colder colours"),
    ("duotone", "Duotone", "Color", "Two-colour pink and blue look"),
]  # fmt: skip
VIDEO_EFFECTS = [EffectInfo(id=i, name=n, category=c, description=d) for i, n, c, d in _TABLE]
EFFECTS_BY_ID = {e.id: e for e in VIDEO_EFFECTS}

SEPIA = "colorchannelmixer=.393:.769:.189:0:.349:.686:.168:0:.272:.534:.131"


def _n(v: float) -> str:
    return f"{v:.4f}".rstrip("0").rstrip(".") or "0"


def _random(t: str, speed: int, seed: float) -> str:
    """A different random number (0-1) every 1/speed seconds, the same on every computer."""
    x = f"sin(floor({t}*{speed})*{seed})*43758.5453"
    return f"({x}-floor({x}))"


def effect_graph(
    e: EffectClip, src: str, out: str, start: float, end: float,
    w: int, h: int, fps: int, seconds: float, offset: float,
) -> str:  # fmt: skip
    """Filters that draw effect `e` (on between `start` and `end`, video time) over [src].

    `seconds` is how long this piece is, `offset` where it starts in the video: extra
    pictures made here (colour layers, light leaks) start at the piece's real time.
    """
    k = e.intensity / 100
    length = max(0.04, end - start)
    on = f"between(t,{_n(start)},{_n(end)})"
    en = f":enable='{on}'"
    shift = f"setpts=PTS+{_n(offset)}/TB"
    layer_time = f"d={_n(seconds + 1)}"

    def plain(filters: str) -> str:
        return f"[{src}]{filters}[{out}]"

    def color_layer(color: str, fade: str, fade_len: float, peak: float) -> str:
        return (
            f"color=c={color}:s={w}x{h}:r={fps}:{layer_time},format=yuva420p,{shift},"
            f"fade=t={fade}:st={_n(start)}:d={_n(fade_len)}:alpha=1,"
            f"colorchannelmixer=aa={_n(peak)}[{out}l];"
            f"[{src}][{out}l]overlay=format=auto{en},format=yuv420p[{out}]"
        )

    def zoom(z: str, extra: str = "") -> str:
        # zoompan makes its own clock, so put the video's clock back afterwards
        return (
            f"[{src}]zoompan=z='if({on.replace('t,', 'it,')},{z},1)'"
            f":x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={w}x{h}:fps={fps},"
            f"setpts=PTS-STARTPTS+{_n(offset)}/TB,setsar=1{extra}[{out}]"
        )

    def light(r: str, g: str, b: str, mode: str = "screen") -> str:
        # drawn small (cheap), then stretched over the frame and blended on top
        return (
            f"nullsrc=s=160x90:r={fps}:{layer_time},{shift},format=gbrp,"
            f"geq=r='{r}':g='{g}':b='{b}',scale={w}:{h},format=gbrp[{out}l];"
            f"[{src}]format=gbrp[{out}b];"
            f"[{out}b][{out}l]blend=all_mode={mode}:all_opacity={_n(0.3 + 0.7 * k)}{en},"
            f"format=yuv420p[{out}]"
        )

    p = f"((T-{_n(start)})/{_n(length)})"  # 0 → 1 through the effect (in geq)
    kind = e.kind
    if kind == "fade-in-black":
        return color_layer("black", "out", length, 1)
    if kind == "fade-out-black":
        return color_layer("black", "in", length, 1)
    if kind == "fade-in-white":
        return color_layer("white", "out", length, 1)
    if kind == "fade-out-white":
        return color_layer("white", "in", length, 1)
    if kind == "flash":
        return color_layer("white", "out", min(0.5, length), 0.4 + 0.6 * k)
    if kind == "strobe":
        beat = 0.24
        expr = f"{_n(0.2 + 0.5 * k)}*{on}*lt(mod(t-{_n(start)},{beat}),{beat / 2})"
        return plain(f"eq=brightness='{expr}':eval=frame")
    if kind == "static":
        return plain(
            f"noise=alls={round(30 + 60 * k)}:allf=t+u{en},hue=s=0{en},"
            f"eq=contrast={_n(1 + 0.6 * k)}{en}"
        )
    if kind == "black-noise":
        return plain(
            f"eq=brightness={_n(-0.12 - 0.25 * k)}:contrast=1.2{en},"
            f"noise=alls={round(25 + 45 * k)}:allf=t+u{en},hue=s=0.2{en}"
        )
    if kind == "vhs":
        px = max(2, round(w * 0.004 * (0.5 + k)))
        return plain(
            f"rgbashift=rh=-{px}:bh={px}{en},noise=alls={round(8 + 14 * k)}:allf=t{en},"
            f"eq=saturation=1.35:contrast=1.1{en},"
            f"drawgrid=w=iw:h=4:t=1:c=black@{_n(0.12 + 0.25 * k)}{en},gblur=sigma=0.7{en}"
        )
    if kind == "old-film":
        flicker = f"{_n(0.04 + 0.06 * k)}*sin(t*37)*{on}"
        return plain(
            f"{SEPIA}{en},noise=alls={round(10 + 20 * k)}:allf=t{en},"
            f"vignette=angle={_n(0.5 + 0.4 * k)}{en},eq=brightness='{flicker}':eval=frame"
        )
    if kind == "glitch":
        burst = _random("t", 12, 12.9898)
        band = _random("t", 12, 78.233)
        jump = _random("t", 12, 37.719)
        hit = f"{on}*gt({burst},{_n(0.75 - 0.45 * k)})"
        px = max(4, round(w * 0.012 * (0.5 + k)))
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]crop=w=iw:h=ih/5:x=0:y='ih*0.8*{band}'[{out}c];"
            f"[{out}a][{out}c]overlay=x='({jump}-0.5)*W*0.12':y='H*0.8*{band}'"
            f":enable='{hit}',rgbashift=rh=-{px}:bh={px}:enable='{hit}',"
            f"noise=alls=40:allf=t:enable='{hit}'[{out}]"
        )
    if kind == "rgb-split":
        px = max(2, round(w * 0.012 * (0.3 + k)))
        return plain(f"rgbashift=rh=-{px}:bh={px}:gv={px // 2}{en}")
    if kind == "pixelate":
        block = max(4, round(w / (90 - 70 * k)))
        return plain(f"pixelize=w={block}:h={block}{en}")
    if kind == "shake":
        a = w * 0.025 * (0.3 + k)
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]scale=trunc(iw*1.1/2)*2:trunc(ih*1.1/2)*2[{out}z];"
            f"[{out}a][{out}z]overlay=x='-(w-W)/2+{_n(a)}*sin(t*53)'"
            f":y='-(h-H)/2+{_n(a)}*cos(t*47)'{en}[{out}]"
        )
    if kind == "zoom-pulse":
        return zoom(f"1+{_n(0.04 + 0.12 * k)}*abs(sin((it-{_n(start)})*PI*2))")
    if kind == "zoom-in":
        return zoom(f"1+{_n(0.15 + 0.45 * k)}*min(1,(it-{_n(start)})/{_n(length)})")
    if kind == "zoom-blur":
        sigma = _n(2 + 8 * k)
        return zoom(
            f"1+{_n(0.3 + 0.6 * k)}*min(1,(it-{_n(start)})/{_n(length)})",
            f",gblur=sigma={sigma}{en}",
        )
    if kind == "light-leak":
        blob = f"exp(-(pow(X-W*(-0.2+1.4*{p}),2)+pow(Y-H*0.3,2))/(2*pow(W*0.33,2)))"
        return light(f"255*{blob}", f"150*{blob}", f"50*{blob}")
    if kind == "film-burn":
        one = f"exp(-(pow(X-W*(0.1+0.3*{p}),2)+pow(Y-H*0.8,2))/(2*pow(W*0.22,2)))"
        two = f"exp(-(pow(X-W*(0.95-0.2*{p}),2)+pow(Y-H*0.15,2))/(2*pow(W*0.18,2)))"
        glow = f"min(1,({one}+{two})*(0.75+0.25*sin(T*23)))"
        return light(f"255*{glow}", f"120*{glow}", f"25*{glow}")
    if kind == "dream-glow":
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]gblur=sigma={_n(6 + 14 * k)},format=gbrp[{out}g];"
            f"[{out}a]format=gbrp[{out}p];"
            f"[{out}p][{out}g]blend=all_mode=screen:all_opacity={_n(0.25 + 0.45 * k)}{en},"
            f"format=yuv420p[{out}]"
        )
    if kind == "black-white":
        return plain(f"hue=s={_n(1 - k)}{en}")
    if kind == "sepia":
        return plain(f"{SEPIA}{en}")
    if kind == "invert":
        return plain(f"negate=enable='{on}'")
    if kind == "color-cycle":
        return plain(f"hue=h='t*{round(90 + 270 * k)}'{en}")
    if kind == "blur":
        return plain(f"gblur=sigma={_n(1 + 12 * k)}{en}")
    if kind == "vignette":
        return plain(f"vignette=angle={_n(0.3 + 0.95 * k)}{en}")
    if kind == "mirror":
        return plain(f"hflip=enable='{on}'")

    def swap(filters: str) -> str:
        """Effects that redraw the whole frame: made on a copy, shown only in their time."""
        return (
            f"[{src}]split[{out}a][{out}b];[{out}b]format=yuv420p,{filters},scale={w}:{h},setsar=1,"
            f"format=yuv420p[{out}t];[{out}a][{out}t]overlay=enable='{on}'[{out}]"
        )

    u = f"(t-{_n(start)})"
    if kind == "blink":
        lid = f"if(lt(mod({u},2),0.5),sin(PI*mod({u},2)/0.5),0)*{_n(0.5 + 0.5 * k)}"
        return plain(
            f"drawbox=x=0:y=0:w=iw:h='ih/2*{lid}':c=black:t=fill{en},"
            f"drawbox=x=0:y='ih-ih/2*{lid}':w=iw:h='ih/2*{lid}':c=black:t=fill{en}"
        )
    if kind == "cinematic-bars":
        bar = f"ih*{_n(0.06 + 0.08 * k)}*min(1,{u}/0.4)"
        return plain(
            f"drawbox=x=0:y=0:w=iw:h='{bar}':c=black:t=fill{en},"
            f"drawbox=x=0:y='ih-{bar}':w=iw:h='{bar}':c=black:t=fill{en}"
        )
    if kind == "film-grain":
        return plain(f"noise=alls={round(6 + 16 * k)}:allf=t{en}")
    if kind == "night-vision":
        return plain(
            f"hue=s=0{en},colorchannelmixer=.1:.3:.05:0:.3:.9:.2:0:.05:.2:.05{en},"
            f"noise=alls={round(12 + 20 * k)}:allf=t{en},vignette=angle=0.8{en}"
        )
    if kind == "thermal":
        return plain(f"pseudocolor=p=turbo:opacity={_n(0.4 + 0.6 * k)}{en}")
    if kind == "posterize":
        step = round(96 - 64 * k)
        q = f"floor(val/{step})*{step}+{step // 2}"
        return plain(f"lutrgb=r='{q}':g='{q}':b='{q}'{en}")
    if kind == "rgb-shake":
        px = max(3, round(w * 0.015 * (0.3 + k)))
        left = f"{on}*lt(mod(t*10,2),1)"
        right = f"{on}*gte(mod(t*10,2),1)"
        return plain(
            f"rgbashift=rh=-{px}:bh={px}:enable='{left}',rgbashift=rh={px}:bh=-{px}:enable='{right}'"
        )
    if kind == "earthquake":
        a = w * 0.06 * (0.4 + k)
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]scale=trunc(iw*1.25/2)*2:trunc(ih*1.25/2)*2[{out}z];"
            f"[{out}a][{out}z]overlay=x='-(w-W)/2+{_n(a)}*sin(t*71)*sin(t*13)'"
            f":y='-(h-H)/2+{_n(a)}*cos(t*67)*sin(t*11)'{en}[{out}]"
        )
    if kind == "heartbeat":
        beat = f"mod(it-{_n(start)},1)"
        pulse = (
            f"if(lt({beat},0.12),sin(PI*{beat}/0.12),"
            f"if(between({beat},0.2,0.32),0.7*sin(PI*({beat}-0.2)/0.12),0))"
        )
        return zoom(f"1+{_n(0.05 + 0.12 * k)}*{pulse}")
    if kind == "zoom-out":
        return zoom(f"1+{_n(0.15 + 0.45 * k)}*(1-min(1,(it-{_n(start)})/{_n(length)}))")
    if kind == "lens-flare":
        cx = f"W*(0.15+0.7*{p})"
        spot = f"exp(-(pow(X-{cx},2)+pow(Y-H*0.3,2))/(2*pow(W*0.06,2)))"
        streak = f"0.6*exp(-pow(Y-H*0.3,2)/(2*pow(H*0.02,2)))*exp(-pow(X-{cx},2)/(2*pow(W*0.4,2)))"
        glow = f"min(1,{spot}+{streak})"
        return light(f"255*{glow}", f"235*{glow}", f"190*{glow}")
    if kind == "sparkle":
        chance = _n(1 - 0.006 * (0.5 + k))
        return (
            f"nullsrc=s=320x180:r={fps}:{layer_time},{shift},format=gray,"
            f"geq=lum='255*gt(random(1),{chance})',gblur=sigma=0.6,format=gbrp,"
            f"scale={w}:{h}[{out}l];[{src}]format=gbrp[{out}b];"
            f"[{out}b][{out}l]blend=all_mode=screen{en},format=yuv420p[{out}]"
        )
    if kind == "glow-pulse":
        amount = f"{_n(0.05 + 0.15 * k)}*(0.5+0.5*sin(t*6))*{on}"
        return plain(f"eq=brightness='{amount}':saturation=1.1:eval=frame")
    if kind == "neon-edges":
        dim = "val*0.35"  # the picture darkened, so the coloured edges glow
        return (
            f"[{src}]split=3[{out}a][{out}b][{out}c];"
            f"[{out}b]format=yuv420p,edgedetect=mode=colormix:high=0.2:low=0.05,format=gbrp[{out}e];"
            f"[{out}c]format=gbrp,lutrgb=r='{dim}':g='{dim}':b='{dim}'[{out}d];"
            f"[{out}d][{out}e]blend=all_mode=screen,format=yuv420p[{out}n];"
            f"[{out}a][{out}n]overlay=enable='{on}'[{out}]"
        )
    if kind == "sketch":
        return swap("edgedetect=low=0.05:high=0.2,negate")
    if kind == "kaleidoscope":
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]crop=trunc(iw/4)*2:trunc(ih/4)*2:0:0,split[{out}q][{out}r];"
            f"[{out}r]hflip[{out}rf];[{out}q][{out}rf]hstack,split[{out}u][{out}v];"
            f"[{out}v]vflip[{out}vf];[{out}u][{out}vf]vstack,scale={w}:{h},setsar=1[{out}t];"
            f"[{out}a][{out}t]overlay=enable='{on}'[{out}]"
        )
    if kind == "split-screen":
        return (
            f"[{src}]split[{out}a][{out}b];"
            f"[{out}b]scale=trunc(iw/4)*2:trunc(ih/4)*2,split=4[{out}1][{out}2][{out}3][{out}4];"
            f"[{out}1][{out}2]hstack[{out}r1];[{out}3][{out}4]hstack[{out}r2];"
            f"[{out}r1][{out}r2]vstack,scale={w}:{h},setsar=1[{out}t];"
            f"[{out}a][{out}t]overlay=enable='{on}'[{out}]"
        )
    if kind == "flip-vertical":
        return plain(f"vflip=enable='{on}'")
    if kind == "warm":
        return plain(f"colortemperature=temperature={round(6500 - 3000 * k)}{en}")
    if kind == "cool":
        return plain(f"colortemperature=temperature={round(6500 + 5000 * k)}{en}")
    if kind == "duotone":
        mix = _n(k)
        return plain(
            f"hue=s=0{en},lutrgb=r='val*(1-{mix})+{mix}*(20+val*235/255)'"
            f":g='val*(1-{mix})+{mix}*(30+val*90/255)':b='val*(1-{mix})+{mix}*(90+val*110/255)'{en}"
        )
    return plain("null")  # unknown effects are skipped, never fatal


# ---------------------------------------------------------------- custom transitions


def transition_graph(name: str, seconds: float, w: int, h: int, fps: int, out: str = "mix") -> str:
    """Transitions FFmpeg's xfade can't do by itself. Inputs [s0] (old) and [s1] (new)."""
    d = _n(max(seconds, 0.04))
    frames = max(1, round(seconds * fps))
    finish = f"tpad=stop_mode=clone:stop=2,trim=end_frame={frames}"

    def zoomed(label: str, z: str) -> str:
        return (
            f"[{label}]zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
            f":d=1:s={w}x{h}:fps={fps},setpts=PTS-STARTPTS,settb=1/{fps},setsar=1[{label}z]"
        )

    xfade = f"xfade=transition=fade:duration={d}:offset=0"
    if name == "flash":
        return (
            f"[s0][s1]{xfade},eq=brightness='0.95*pow(sin(PI*t/{d}),4)':eval=frame,{finish}[{out}]"
        )
    if name == "glitch":
        hit = f"gt({_random('t', 15, 12.9898)},0.35)"
        return (
            f"[s0][s1]xfade=transition=pixelize:duration={d}:offset=0,"
            f"rgbashift=rh=-{max(4, w // 90)}:bh={max(4, w // 90)}:enable='{hit}',"
            f"noise=alls=45:allf=t:enable='{hit}',{finish}[{out}]"
        )
    if name == "spin":
        return (
            f"[s0]rotate='PI*t/{d}':c=black[s0r];[s1]rotate='-PI*(1-t/{d})':c=black[s1r];"
            f"[s0r][s1r]{xfade},{finish}[{out}]"
        )
    if name == "pull-in":
        return (
            f"{zoomed('s0', f'1+1.5*it/{d}')};{zoomed('s1', f'1.4-0.4*it/{d}')};"
            f"[s0z][s1z]{xfade},{finish}[{out}]"
        )
    if name == "pull-out":
        return f"{zoomed('s1', f'2.2-1.2*it/{d}')};[s0][s1z]{xfade},{finish}[{out}]"
    if name == "zoom-blur":
        return (
            f"{zoomed('s0', f'1+0.8*it/{d}')};[s0z][s1]xfade=transition=hblur:duration={d}"
            f":offset=0,{finish}[{out}]"
        )
    return f"[s0][s1]{xfade},{finish}[{out}]"


CUSTOM_TRANSITIONS = {"flash", "glitch", "spin", "pull-in", "pull-out", "zoom-blur"}
