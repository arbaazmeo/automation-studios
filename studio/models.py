"""What a video project looks like as data.

A Project holds the settings for one video and a list of Scenes. A Scene is one
"shot": it starts at a moment in the voiceover and shows one image or clip until
the next scene starts. Everything is saved to projects/<slug>/project.json.
"""

import uuid
from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

AspectRatio = Literal["16:9", "9:16", "1:1"]
Position = Literal["bottom", "middle", "top"]


def _now() -> datetime:
    return datetime.now(UTC)


class Scene(BaseModel):
    start: float = Field(ge=0, description="Seconds from the start of the voiceover")
    text: str = Field("", description="Narration spoken during this scene")
    image_prompt: str = Field("", description="Prompt used to generate the image")
    media: str | None = Field(None, description="Image/clip path, relative to the project folder")
    transition: str = Field("fade", description="Transition into this scene")
    motion: str = Field("auto", description="Camera motion, e.g. zoom-in, pan-left")


class AudioClip(BaseModel):
    """A piece of music or a sound effect placed on the timeline."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    kind: Literal["music", "sfx"] = "music"
    name: str = ""
    path: str = Field(description="Audio file, relative to the project folder")
    start: float = Field(0.0, ge=0, description="When it starts in the video (seconds)")
    offset: float = Field(0.0, ge=0, description="Skip this much of the file's beginning")
    duration: float | None = Field(None, gt=0, description="How long it plays; None = to the end")
    volume: float = Field(0.25, ge=0, le=2, description="1 = original loudness")
    fade_in: float = Field(1.0, ge=0, le=30)
    fade_out: float = Field(2.0, ge=0, le=30)
    loop: bool = Field(True, description="Repeat the file until the clip ends")
    duck: bool = Field(True, description="Get quieter while the voice is speaking")
    credit: str | None = Field(None, description="Attribution to put in the video description")


class CaptionSettings(BaseModel):
    """Whether and how captions are drawn on the video (see studio/captions.py)."""

    enabled: bool = False
    style: str = "highlight-yellow"
    position: Position | None = None  # None = the style's own position
    max_words: int | None = Field(None, ge=1, le=12)  # words on screen at once
    uppercase: bool | None = None  # None = the style decides


class Project(BaseModel):
    slug: str = Field(description="Folder name, e.g. why-ancient-humans-saw-colors")
    title: str
    created_at: datetime = Field(default_factory=_now)
    updated_at: datetime = Field(default_factory=_now)
    formats: list[AspectRatio] = Field(default_factory=lambda: ["16:9"], min_length=1)
    voice: str = "en-US-GuyNeural"
    voice_rate: str = Field("+0%", pattern=r"^[+-]\d{1,3}%$", description="Speech speed")
    voice_pitch: str = Field("+0Hz", pattern=r"^[+-]\d{1,3}Hz$", description="Higher / deeper")
    style_preset: str | None = None
    fx: list[str] = Field(default_factory=list, description="Atmosphere FX, e.g. grain, warm")
    captions: CaptionSettings = Field(default_factory=CaptionSettings)
    audio: str | None = Field(None, description="Voiceover path, relative to the project folder")
    audio_duration: float | None = Field(None, ge=0, description="Voiceover length in seconds")
    voice_volume: float = Field(1.0, ge=0, le=2)
    audio_clips: list[AudioClip] = Field(default_factory=list, description="Music and sound FX")
    scenes: list[Scene] = Field(default_factory=list)

    @field_validator("scenes")
    @classmethod
    def _sorted_and_unique(cls, scenes: list[Scene]) -> list[Scene]:
        scenes = sorted(scenes, key=lambda s: s.start)
        for before, after in zip(scenes, scenes[1:], strict=False):
            if before.start == after.start:
                raise ValueError(f"Two scenes start at the same time ({after.start}s)")
        return scenes

    def scene_durations(self, total_duration: float) -> list[float]:
        """How long each scene stays on screen, given the voiceover's total length.

        Each scene lasts until the next one starts; the last one lasts until the end.
        """
        if not self.scenes:
            return []
        if total_duration <= self.scenes[-1].start:
            raise ValueError("Voiceover ends before the last scene starts")
        starts = [s.start for s in self.scenes] + [total_duration]
        return [round(end - start, 3) for start, end in zip(starts, starts[1:], strict=False)]
