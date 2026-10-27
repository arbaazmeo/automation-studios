"""Convert between timecodes like "1-13" and seconds like 73.0.

Images are named by the moment they appear in the video: "0-06.png" appears at
0:06 and "1-13.png" at 1:13. Long videos can use hours: "1-02-03" = 1:02:03.
Both "-" and ":" work as separators, and seconds may have decimals ("0-06.5").
"""

import re
from pathlib import Path

_SEPARATOR = re.compile(r"[-:_]")
_WHOLE = re.compile(r"^\d+$")
_SECONDS = re.compile(r"^\d+(?:\.\d+)?$")


def parse_timecode(text: str) -> float:
    """Turn "1-13" into 73.0. Raises ValueError if the text isn't a timecode."""
    parts = _SEPARATOR.split(text.strip())
    *bigger, seconds = parts
    valid = (
        1 <= len(parts) <= 3 and _SECONDS.match(seconds) and all(_WHOLE.match(p) for p in bigger)
    )
    if not valid:
        raise ValueError(f"Not a timecode: {text!r}")
    if bigger and float(seconds) >= 60:
        raise ValueError(f"Seconds must be below 60 in {text!r}")
    if len(bigger) == 2 and int(bigger[1]) >= 60:
        raise ValueError(f"Minutes must be below 60 in {text!r}")

    total = float(seconds)
    for unit, value in zip((60, 3600), reversed(bigger), strict=False):
        total += unit * int(value)
    return total


def format_timecode(seconds: float) -> str:
    """Turn 73.0 into "1-13" (safe to use in a file name)."""
    if seconds < 0:
        raise ValueError("Timecode can't be negative")
    millis = round(seconds * 1000)
    whole, fraction_ms = divmod(millis, 1000)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)

    sec_text = f"{secs:02d}"
    if fraction_ms:
        sec_text += f".{fraction_ms:03d}".rstrip("0")
    if hours:
        return f"{hours}-{minutes:02d}-{sec_text}"
    return f"{minutes}-{sec_text}"


def timecode_from_filename(path: str | Path) -> float | None:
    """Read the timecode from a file name like "1-13.png". Returns None if there isn't one.

    A plain number ("7.png") is NOT a timecode here: numbered images (1.png, 2.png,
    10.png) are just an order, so a name needs a separator like "0-07" to count.
    """
    stem = Path(path).stem
    if not _SEPARATOR.search(stem):
        return None
    try:
        return parse_timecode(stem)
    except ValueError:
        return None
