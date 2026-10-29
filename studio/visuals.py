"""FFmpeg filters for a picture's look: size, place, colour, chroma key and clean-up.

Used for the main pictures (scenes) and for overlays. The editor's preview copies
these rules in the browser (frontend/src/timeline/visual.js), so what you see is
close to what you get.
"""

from studio.masks import apply_mask
from studio.models import Adjust, ChromaKey, Visual

# Blend modes: FFmpeg's name, and the "neutral" background colour that leaves the
# picture underneath unchanged where the overlay has no pixels
BLEND_MODES = {
    "screen": ("screen", "black"),
    "lighten": ("lighten", "black"),
    "addition": ("addition", "black"),
    "multiply": ("multiply", "white"),
    "darken": ("darken", "white"),
    "overlay": ("overlay", "0x808080"),
}


def _n(value: float) -> str:
    return f"{value:.4f}".rstrip("0").rstrip(".") or "0"


def fit_filter(fit: str, w: int, h: int, tag: str, auto_ratio: float | None = None) -> str:
    """Make a picture fill a w×h frame: crop it (fill), show it whole (fit), or put it on
    a blurred copy of itself (blur). "auto" picks fill or blur from the picture's shape.
    `tag` keeps labels unique when several pictures share one filter graph."""
    if fit == "auto":
        fit = "fill" if auto_ratio is None or 0.75 <= auto_ratio <= 1.33 else "blur"
    cover = f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h}"
    if fit == "fill":
        return cover
    contain = f"scale={w}:{h}:force_original_aspect_ratio=decrease"
    if fit == "fit":
        return f"{contain},pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black"
    return (
        f"split=2[{tag}bg][{tag}fg];[{tag}bg]{cover},boxblur=20:2[{tag}bgb];"
        f"[{tag}fg]{contain}[{tag}fgs];[{tag}bgb][{tag}fgs]overlay=(W-w)/2:(H-h)/2"
    )


def adjust_filters(a: Adjust) -> list[str]:
    out = []
    if a.brightness or a.contrast or a.saturation:
        out.append(
            f"eq=brightness={_n(a.brightness / 100 * 0.3)}"
            f":contrast={_n(1 + a.contrast / 100 * 0.6)}"
            f":saturation={_n(1 + a.saturation / 100)}"
        )
    if a.exposure:
        out.append(f"exposure=exposure={_n(a.exposure / 100 * 1.5)}")
    if a.temperature:
        # lower Kelvin = warmer (orange), higher = cooler (blue)
        out.append(f"colortemperature=temperature={round(6500 - a.temperature * 30)}")
    if a.sharpen:
        out.append(f"unsharp=5:5:{_n(a.sharpen / 100 * 1.5)}")
    if a.vignette:
        out.append(f"vignette=angle={_n(0.2 + a.vignette / 100 * 0.9)}")
    return out


def clean_filters(v: Visual, is_video: bool) -> list[str]:
    """Stabilise, remove flicker, reduce noise, motion blur and enhance."""
    out = []
    if is_video and v.stabilize:
        reach = 16 * (1 + round(v.stabilize / 100 * 3))  # FFmpeg wants 16, 32, 48 or 64
        out.append(f"deshake=rx={reach}:ry={reach}")
    if is_video and v.deflicker:
        out.append("deflicker=size=5")
    if v.denoise:
        s = v.denoise / 100 * 8
        out.append(f"hqdn3d={_n(s)}:{_n(s * 0.75)}:{_n(s * 1.5 * is_video)}:{_n(s * is_video)}")
    if v.motion_blur:
        out.append(f"tmix=frames={2 + round(v.motion_blur / 100 * 4)}")
    if v.enhance:
        out.append("unsharp=5:5:0.8:3:3:0.4,eq=contrast=1.05:saturation=1.08")
    return out


def look_filters(v: Visual, is_video: bool) -> list[str]:
    return clean_filters(v, is_video) + adjust_filters(v.adjust)


def chroma_filters(c: ChromaKey) -> list[str]:
    if not c.enabled:
        return []
    color = "0x" + c.color.lstrip("#").upper()
    similarity = 0.01 + c.intensity / 100 * 0.4
    blend = c.feather / 100 * 0.3
    out = [f"chromakey={color}:{_n(similarity)}:{_n(blend)}"]
    if c.cleanup:
        r, g, b = (int(c.color[i : i + 2], 16) for i in (1, 3, 5))
        kind = "blue" if b > g else "green"
        out.append(f"despill=type={kind}:mix={_n(c.cleanup / 100 * 0.8)}:expand=0")
    return out


def has_transform(v: Visual) -> bool:
    return (v.scale_x, v.scale_y, v.x, v.y, v.rotate, v.opacity) != (1, 1, 0, 0, 0, 1)


def key_filters(v: Visual) -> list[str]:
    """The layer as RGBA, with its chroma key colour made transparent."""
    return ["format=rgba", *chroma_filters(v.chroma)]


def move_filters(v: Visual, use_alpha_for_opacity: bool = True) -> list[str]:
    """Size, rotation and transparency of an RGBA layer."""
    out = []
    if v.scale_x != 1 or v.scale_y != 1:
        out.append(f"scale=trunc(iw*{_n(v.scale_x)}/2)*2:trunc(ih*{_n(v.scale_y)}/2)*2")
    if v.rotate:
        angle = f"{_n(v.rotate)}*PI/180"
        out.append(f"rotate={angle}:ow=rotw({angle}):oh=roth({angle}):c=none")
    if use_alpha_for_opacity and v.opacity < 1:
        out.append(f"colorchannelmixer=aa={_n(v.opacity)}")
    return out


def shape_filters(v: Visual, use_alpha_for_opacity: bool = True) -> list[str]:
    """Chroma key, size, rotation and transparency of a layer (as RGBA)."""
    return key_filters(v) + move_filters(v, use_alpha_for_opacity)


def position(v: Visual) -> tuple[str, str]:
    """overlay x/y that centre the layer, then move it by (x, y) frame sizes."""
    return f"(W-w)/2+{_n(v.x)}*W", f"(H-h)/2+{_n(v.y)}*H"


def place_on_black(
    v: Visual, w: int, h: int, fps: int, seconds: float, src: str, out: str,
    mask: str | None = None,
) -> str:  # fmt: skip
    """For a main picture: key / mask / move / scale / fade it, over a black frame."""
    x, y = position(v)
    moves = ",".join(move_filters(v)) or "null"
    if mask:
        shaped = (
            f"[{src}]{','.join(key_filters(v))}[{out}k];"
            f"{apply_mask(f'{out}k', mask, (w, h), f'{out}m')};"
            f"[{out}m]{moves}[{out}l];"
        )
    else:
        shaped = f"[{src}]{','.join(shape_filters(v))}[{out}l];"
    return (
        shaped + f"color=c=black:s={w}x{h}:r={fps}:d={_n(seconds + 1)},format=rgba[{out}c];"
        f"[{out}c][{out}l]overlay=x={x}:y={y}:shortest=1:format=auto,format=yuv420p[{out}]"
    )


def needs_layering(v: Visual) -> bool:
    return v.chroma.enabled or has_transform(v) or v.mask.shape != "none"
