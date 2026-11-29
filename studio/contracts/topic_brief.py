"""A researched topic, handed from Intelligence to the Script Writer (Phase 2 wires it up).

Measured evidence and AI interpretation are kept apart on purpose: nothing here may be
filled with a number that wasn't measured."""

from typing import Literal

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    kind: Literal["measured", "ai_interpretation"]
    text: str = Field(max_length=1000)
    source: str = Field("", max_length=200, description="Where it came from, e.g. youtube")
    url: str = Field("", max_length=500)
    fetched_at: str | None = Field(None, description="ISO time the data was read")


class TopicBrief(BaseModel):
    version: Literal[1] = 1
    title: str = Field(min_length=3, max_length=500)
    angle: str = Field("", max_length=1000, description="What makes this take fresh")
    summary: str = Field("", max_length=2000)
    notes: str = Field("", max_length=4000, description="Research notes for the writer")
    niche: str = Field("", max_length=300)
    language: str = Field("English", max_length=40)
    format: Literal["short", "long"] = "short"
    audience: str = Field("", max_length=200)
    evidence: list[Evidence] = Field(default_factory=list, max_length=30)
