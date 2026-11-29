"""A researched topic, handed from Intelligence to the Script Writer and Autopilot.

Measured evidence and AI interpretation are kept apart on purpose: nothing here may be
filled with a number that wasn't measured, and no identifier is ever made up (ids, urls and
times are only set when the source really gave them)."""

import hashlib
import re
import unicodedata
from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

ID_PATTERN = r"^tb_[0-9a-f]{32}$"
CHANNEL_ID_PATTERN = r"^UC[\w-]{22}$"
VIDEO_ID_PATTERN = r"^[\w-]{11}$"


def _time(value: str | None) -> str | None:
    if value is None:
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError("must be a real date and time, like 2026-06-20T12:00:00Z") from None
    if when.tzinfo is None:
        raise ValueError("must say its time zone (end it with Z)")
    return value


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["measured", "ai_interpretation"]
    text: str = Field(min_length=1, max_length=800)
    source: str = Field("", max_length=200, description="Where it came from, e.g. youtube")
    url: str = Field("", max_length=500, description="A web address (http/https) or empty")
    fetched_at: str | None = Field(None, description="ISO time the data was read")
    channel_id: str | None = Field(None, pattern=CHANNEL_ID_PATTERN)
    video_id: str | None = Field(None, pattern=VIDEO_ID_PATTERN)

    @field_validator("url")
    @classmethod
    def _web_address(cls, value: str) -> str:
        if value and urlparse(value).scheme not in ("http", "https"):
            raise ValueError("must start with http:// or https://")
        return value

    @field_validator("fetched_at")
    @classmethod
    def _real_time(cls, value: str | None) -> str | None:
        return _time(value)


class TopicBrief(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1] = 1
    id: str = Field(pattern=ID_PATTERN, description="Made by the server; never reused")
    created_at: str = Field(description="ISO UTC time the server made it")
    title: str = Field(min_length=3, max_length=500)
    angle: str = Field("", max_length=500, description="What makes this take fresh")
    summary: str = Field("", max_length=2000)
    notes: str = Field("", max_length=4000, description="Research notes for the writer")
    niche: str = Field("", max_length=300)
    language: str = Field("English", max_length=40)
    format: Literal["short", "long"] = "short"
    audience: str = Field("", max_length=200)
    seconds: int | None = Field(None, ge=15, le=900)
    tone: str = Field("", max_length=80)
    evidence: list[Evidence] = Field(default_factory=list, max_length=20)

    @field_validator("created_at")
    @classmethod
    def _created(cls, value: str) -> str:
        return _time(value) or value

    @property
    def fingerprint(self) -> str:
        """Same idea, same fingerprint: ignores the id, the time and the wording of the evidence,
        so asking twice for the same topic (a double click, a retry) is recognised as the same
        request. A different niche, summary, notes or source channel is a different request."""

        def norm(text: str) -> str:
            text = unicodedata.normalize("NFKC", text)
            return re.sub(r"\s+", " ", text).strip().casefold()

        channels = sorted({e.channel_id for e in self.evidence if e.channel_id})
        parts = [
            self.title, self.angle, self.summary, self.notes, self.niche, self.language,
            self.format, self.audience, self.tone, str(self.seconds or ""), ",".join(channels),
        ]  # fmt: skip
        return hashlib.sha256("\x1f".join(norm(p) for p in parts).encode()).hexdigest()
