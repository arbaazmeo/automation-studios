"""Mask shapes: a grey image (white = show, black = hide) made once per render.

The picture's transparency is multiplied by the mask, so masks work together with the
chroma key. The mask has the picture's shape, so a circle stays round.
"""

import hashlib
import subprocess
from pathlib import Path

from studio.media import MediaError
from studio.models import Mask


def mask_expression(m: Mask) -> str:
    """geq expression (0-255) for the mask, using X, Y, W, H of the mask image."""
    r = f"({m.size:.4f}*min(W,H)/2)"
    edge = f"max(1,{m.feather / 100 * 0.25:.4f}*min(W,H))"
    dx, dy = "(X-W/2)", "(Y-H/2)"
    if m.shape == "circle":
        inside = f"({r}-hypot({dx},{dy}))"
    elif m.shape == "rectangle":
        hw, hh = f"({m.size:.4f}*W/2)", f"({m.size:.4f}*H/2)"
        rad = f"({m.round / 100:.4f}*min({hw},{hh}))"
        qx, qy = f"(abs({dx})-{hw}+{rad})", f"(abs({dy})-{hh}+{rad})"
        outside = f"(hypot(max({qx},0),max({qy},0))+min(max({qx},{qy}),0)-{rad})"
        inside = f"(-{outside})"
    elif m.shape == "heart":
        # signed distance to a heart (Inigo Quilez), in heart units of 1/k pixels
        k = f"(1.1/(2*{r}))"
        px, py = f"(abs({dx})*{k})", f"(0.5-{dy}*{k})"
        lobe = f"(hypot({px}-0.25,{py}-0.75)-0.35355)"
        tip = f"max({px}+{py},0)"
        body = (
            f"(sqrt(min(pow({px},2)+pow({py}-1,2),"
            f"pow({px}-0.5*{tip},2)+pow({py}-0.5*{tip},2)))*sgn({px}-{py}))"
        )
        inside = f"(-if(gt({py}+{px},1),{lobe},{body})/{k})"
    elif m.shape == "star":
        angle = f"atan2({dy},{dx})"
        point = f"pow(abs(cos(2.5*({angle}+PI/2))),4)"
        inside = f"({r}*(0.42+0.58*{point})-hypot({dx},{dy}))"
    elif m.shape == "split":
        inside = f"({m.size:.4f}*W-X)"  # the left part shows; size 0.5 = half
    else:
        return "255"
    alpha = f"255*clip({inside}/{edge}+0.5,0,1)"
    return f"255-{alpha}" if m.invert else alpha


def make_mask(m: Mask, aspect: float, folder: Path) -> str:
    """Write the mask image into `folder` and return its file name."""
    width = 640
    height = max(2, round(width / aspect / 2) * 2)
    key = hashlib.sha1(f"{m.model_dump_json()}|{width}x{height}".encode()).hexdigest()[:12]
    name = f"mask_{key}.png"
    if not (folder / name).is_file():
        result = subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=black:s={width}x{height}",
             "-vf", f"format=gray,geq=lum='{mask_expression(m)}'", "-frames:v", "1",
             str(folder / name)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
        )  # fmt: skip
        if result.returncode != 0:
            raise MediaError(f"Couldn't make the mask: {result.stderr.strip()[-300:]}")
    return name


def apply_mask(content: str, mask_input: str, size: tuple[int, int], out: str) -> str:
    """Filters: [content] (RGBA) with its transparency multiplied by the mask → [out]."""
    w, h = size
    return (
        f"[{mask_input}]format=gray,scale={w}:{h}[{out}m];"
        f"[{content}]split[{out}c][{out}d];[{out}d]alphaextract[{out}a];"
        f"[{out}a][{out}m]blend=all_mode=multiply[{out}am];"
        f"[{out}c][{out}am]alphamerge[{out}]"
    )
