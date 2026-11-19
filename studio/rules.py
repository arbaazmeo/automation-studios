"""Rules that keep every video on track: safe content and your own instructions.

Three layers, all added to the AI's work (script, picture prompts and the pictures):

1. SAFE_RULES: built in, always on (no nudity, gore, vulgar content...).
2. Project instructions: your rules for one video (the same character and clothes in
   every picture, the era, what to avoid...). A new project starts with a copy of
   your "house rules".
3. The block list: words and themes that must never reach a picture prompt.

House rules and the block list are kept in the library folder (house_rules.json).
"""

import re
from pathlib import Path

from pydantic import BaseModel, Field

from studio.config import settings

SAFE_RULES = (
    "Safe for all audiences: no nudity or partial nudity, nothing sexual or suggestive, "
    "no gore, blood or graphic injuries, no vulgar or obscene gestures, symbols or "
    "words, no drugs, no hateful imagery. Everyone is fully and modestly dressed. "
    "No real people's faces; no text, captions, logos or watermarks in the picture."
)
SAFE_SHORT = "Safe for all audiences: fully clothed, nothing sexual, no gore, no text."


class HouseRules(BaseModel):
    instructions: str = Field(
        "", max_length=4000, description="Copied into every new project's instructions"
    )
    blocked: list[str] = Field(
        default_factory=list, max_length=200, description="Words / themes never put in a picture"
    )


def _file() -> Path:
    return Path(settings.library_dir) / "house_rules.json"


def house_rules() -> HouseRules:
    try:
        return HouseRules.model_validate_json(_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return HouseRules()


def save_house_rules(rules: HouseRules) -> HouseRules:
    rules = HouseRules(
        instructions=rules.instructions.strip(),
        blocked=sorted(
            {w.strip().lower(): w.strip() for w in reversed(rules.blocked) if w.strip()}.values(),
            key=str.lower,
        ),
    )
    _file().parent.mkdir(parents=True, exist_ok=True)
    _file().write_text(rules.model_dump_json(indent=1), encoding="utf-8")
    return rules


def clean_prompt(text: str, blocked: list[str] | None = None) -> str:
    """The text without any blocked word or phrase (whole words, any capitals)."""
    words = house_rules().blocked if blocked is None else blocked
    for word in words:
        if word.strip():
            text = re.sub(rf"(?<!\w){re.escape(word.strip())}(?!\w)", "", text, flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def found_blocked(text: str, blocked: list[str] | None = None) -> list[str]:
    """Which blocked words / phrases the text contains."""
    words = house_rules().blocked if blocked is None else blocked
    return [
        w for w in words
        if w.strip() and re.search(rf"(?<!\w){re.escape(w.strip())}(?!\w)", text, flags=re.I)
    ]  # fmt: skip
