"""Make text in the exported video the same size as in the editor's preview.

The browser draws a 60 px font with letters 60 px tall (the font's "em"). libass,
which draws captions and titles in the export, instead fits the font's whole line
height (its Windows ascent + descent, from the OS/2 table) into the size, so letters
come out smaller, by a different amount per font (Poppins: 1.76x smaller). Sizes in
the .ass files are multiplied by each font's ratio so both agree.
"""

import struct
from functools import cache
from pathlib import Path

FONTS_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def _tables(data: bytes) -> dict[str, tuple[int, int]]:
    count = struct.unpack(">H", data[4:6])[0]
    found = {}
    for i in range(count):
        tag, _, offset, length = struct.unpack(">4sIII", data[12 + 16 * i : 28 + 16 * i])
        found[tag.decode("latin-1")] = (offset, length)
    return found


def _names(data: bytes, table: tuple[int, int]) -> set[str]:
    """The font's family and full names (name IDs 1, 4 and 16), lower case."""
    start = table[0]
    _, count, strings = struct.unpack(">HHH", data[start : start + 6])
    names = set()
    for i in range(count):
        platform, encoding, _, name_id, length, offset = struct.unpack(
            ">HHHHHH", data[start + 6 + 12 * i : start + 18 + 12 * i]
        )
        if name_id not in (1, 4, 16):
            continue
        raw = data[start + strings + offset : start + strings + offset + length]
        try:
            text = raw.decode("utf-16-be") if platform in (0, 3) else raw.decode("latin-1")
        except UnicodeDecodeError:
            continue
        names.add(text.strip().lower())
    return names


def font_ratio(path: Path) -> tuple[set[str], float]:
    """(names, line height / em) of a .ttf / .otf file, as libass measures it."""
    data = path.read_bytes()
    tables = _tables(data)
    head = tables["head"][0]
    units = struct.unpack(">H", data[head + 18 : head + 20])[0]
    os2 = tables["OS/2"][0]
    ascent, descent = struct.unpack(">HH", data[os2 + 74 : os2 + 78])  # usWin…
    names = _names(data, tables["name"]) | {path.stem.lower()}
    return names, (ascent + descent) / units


# Common Windows fonts (not bundled), measured the same way
SYSTEM_FONTS = {
    "arial": 1.149, "courier new": 1.133, "times new roman": 1.107, "georgia": 1.136,
    "verdana": 1.215, "impact": 1.219, "segoe ui": 1.330, "comic sans ms": 1.394,
}  # fmt: skip


@cache
def _ratios() -> dict[str, float]:
    ratios: dict[str, float] = dict(SYSTEM_FONTS)
    for path in sorted(FONTS_DIR.glob("*.[ot]tf")):
        try:
            names, ratio = font_ratio(path)
        except (KeyError, struct.error, OSError):
            continue
        for name in names:
            ratios.setdefault(name, ratio)
    return ratios


def ass_size(css_px: float, font: str | None) -> int:
    """The .ass font size that draws `font` as big as a `css_px` font in the browser.
    Fonts it doesn't know are left as they are."""
    ratio = _ratios().get((font or "").strip().lower(), 1.0)
    return max(1, round(css_px * ratio))
