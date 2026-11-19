"""What a video project looks like as data.

A Project holds the settings for one video and a list of Scenes. A Scene is one
"shot": it starts at a moment in the voiceover and shows one image or clip until
the next scene starts. Everything is saved to projects/<slug>/project.json.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

AspectRatio = Literal["16:9", "9:16", "1:1"]
Position = Literal["bottom", "middle", "top"]


def _now() -> datetime:
    return datetime.now(UTC)


Fit = Literal["auto", "fill", "fit", "blur"]
BlendMode = Literal["normal", "screen", "multiply", "overlay", "lighten", "darken", "addition"]


class ChromaKey(BaseModel):
    """Make one colour (usually a green screen) transparent."""

    enabled: bool = False
    color: str = Field("#00FF00", pattern=r"^#[0-9A-Fa-f]{6}$")
    intensity: float = Field(30, ge=0, le=100, description="How much of nearby colours goes too")
    feather: float = Field(10, ge=0, le=100, description="Soft edges")
    cleanup: float = Field(40, ge=0, le=100, description="Remove the green glow on edges")


class Adjust(BaseModel):
    """Colour and light. 0 means unchanged for every value."""

    brightness: float = Field(0, ge=-100, le=100)
    contrast: float = Field(0, ge=-100, le=100)
    saturation: float = Field(0, ge=-100, le=100)
    exposure: float = Field(0, ge=-100, le=100)
    temperature: float = Field(0, ge=-100, le=100, description="- cooler / + warmer")
    sharpen: float = Field(0, ge=0, le=100)
    vignette: float = Field(0, ge=0, le=100)


class Mask(BaseModel):
    """Show the picture only through a shape (it moves and scales with the picture)."""

    shape: Literal["none", "circle", "rectangle", "heart", "star", "split"] = "none"
    size: float = Field(0.8, ge=0.05, le=1.5, description="1 = as big as the picture")
    feather: float = Field(10, ge=0, le=100, description="Soft edge")
    round: float = Field(0, ge=0, le=100, description="Rounded corners (rectangle)")
    invert: bool = Field(False, description="Show everything except the shape")


class Visual(BaseModel):
    """How a picture or clip is drawn: size, place, colour and clean-up."""

    fit: Fit = Field(
        "auto", description="auto, fill (crop), fit (whole picture), blur (blurred sides)"
    )
    scale_x: float = Field(1.0, ge=0.05, le=5)
    scale_y: float = Field(1.0, ge=0.05, le=5)
    x: float = Field(0, ge=-2, le=2, description="Move right, in video widths (0.5 = half)")
    y: float = Field(0, ge=-2, le=2, description="Move down, in video heights")
    rotate: float = Field(0, ge=-360, le=360, description="Degrees, clockwise")
    opacity: float = Field(1.0, ge=0, le=1)
    blend: BlendMode = "normal"
    chroma: ChromaKey = Field(default_factory=ChromaKey)
    adjust: Adjust = Field(default_factory=Adjust)
    stabilize: float = Field(0, ge=0, le=100, description="Video clips only")
    enhance: bool = Field(False, description="Clearer, sharper picture")
    denoise: float = Field(0, ge=0, le=100)
    deflicker: bool = Field(False, description="Video clips only")
    motion_blur: float = Field(0, ge=0, le=100)
    mask: Mask = Field(default_factory=Mask)

    def is_default(self) -> bool:
        return self == Visual()


class EffectClip(BaseModel):
    """A video effect (static, glitch, flash, light leak…) over part of the video."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    kind: str = Field(description="See studio/video_effects.py")
    start: float = Field(0.0, ge=0)
    duration: float = Field(2.0, gt=0)
    intensity: float = Field(60, ge=0, le=100)
    lane: int = Field(0, ge=0, le=9, description="Row on the Effects track (only for arranging)")


class Scene(BaseModel):
    start: float = Field(ge=0, description="Seconds from the start of the voiceover")
    text: str = Field("", description="Narration spoken during this scene")
    image_prompt: str = Field("", description="Prompt used to generate the image")
    media: str | None = Field(None, description="Image/clip path, relative to the project folder")
    transition: str = Field("cut", description="Transition into this scene (none until picked)")
    motion: str = Field("none", description="Camera motion, e.g. zoom-in (none until picked)")
    visual: Visual = Field(default_factory=Visual)
    speed: float = Field(1.0, ge=0.25, le=4, description="Video clips: 0.5 = slow motion")


OverlayAnimation = Literal[
    "none", "fade", "slide-left", "slide-right", "slide-up", "slide-down", "zoom", "pop"
]


class Overlay(BaseModel):
    """A picture or clip on top of the main pictures (picture-in-picture, green screen…)."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    media: str = Field(description="Image/clip path, relative to the project folder")
    start: float = Field(0.0, ge=0, description="When it appears (seconds)")
    duration: float = Field(3.0, gt=0, description="How long it stays")
    offset: float = Field(0.0, ge=0, description="Video clips: skip this much of the start")
    layer: int = Field(0, ge=0, le=20, description="Higher layers are drawn on top")
    visual: Visual = Field(default_factory=lambda: Visual(fit="fit"))
    anim_in: OverlayAnimation = "none"
    anim_out: OverlayAnimation = "none"
    anim_in_duration: float = Field(0.5, ge=0.1, le=5)
    anim_out_duration: float = Field(0.5, ge=0.1, le=5)
    speed: float = Field(1.0, ge=0.25, le=4, description="Video clips: 0.5 = slow motion")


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
    lane: int = Field(0, ge=0, le=9, description="Row on its timeline track (only for arranging)")
    credit: str | None = Field(None, description="Attribution to put in the video description")


HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9A-Fa-f]{6}([0-9A-Fa-f]{2})?$")]
WordAnimation = Literal[
    "karaoke", "highlight", "pop", "word", "typewriter",
    "fade", "slide", "bounce", "wobble", "static",
]  # fmt: skip


class CaptionLook(BaseModel):
    """Changes to a caption style. Every value left empty (None) keeps the style's choice.

    Used for all captions (CaptionSettings.custom) and for single captions (Word.look).
    """

    font: str | None = Field(None, max_length=60)
    size: int | None = Field(None, ge=16, le=260, description="At 1080 pixels")
    bold: bool | None = None
    italic: bool | None = None
    uppercase: bool | None = None
    spacing: float | None = Field(None, ge=-5, le=30)
    color: HexColor | None = None
    highlight: HexColor | None = None
    accent: HexColor | None = None
    outline_color: HexColor | None = None
    outline: float | None = Field(None, ge=0, le=20)
    shadow: float | None = Field(None, ge=0, le=20)
    glow: bool | None = None
    box: bool | None = None
    box_color: HexColor | None = None
    word_box: bool | None = None
    word_box_color: HexColor | None = None
    word_box_text: HexColor | None = None
    animation: WordAnimation | None = None
    anim_in: Literal["none", "fade", "pop", "slide-up", "zoom"] | None = None
    anim_out: Literal["none", "fade", "pop", "slide-down", "zoom"] | None = None
    anim_loop: Literal["none", "pulse", "wobble"] | None = None
    position: Position | None = None
    pos_x: float | None = Field(None, ge=0, le=1, description="Centre, 0 = left edge, 1 = right")
    pos_y: float | None = Field(None, ge=0, le=1, description="Centre, 0 = top, 1 = bottom")

    def changes(self) -> dict:
        return self.model_dump(exclude_none=True)


class WordLook(BaseModel):
    """One word that looks different from the rest of its caption."""

    color: HexColor | None = None
    size: float | None = Field(None, ge=0.4, le=2.5, description="× the caption's size")
    bold: bool | None = None
    italic: bool | None = None
    font: str | None = Field(None, max_length=60)
    emphasis: bool | None = Field(None, description="Accent colour, a bit bigger and bold")


class CaptionSettings(BaseModel):
    """Whether and how captions are drawn on the video (see studio/captions.py)."""

    enabled: bool = False
    style: str = "highlight-yellow"
    position: Position | None = None  # None = the style's own position
    max_words: int | None = Field(None, ge=1, le=12)  # words on screen at once
    uppercase: bool | None = None  # None = the style decides
    custom: CaptionLook = Field(default_factory=CaptionLook, description="Changes to the style")


TrackName = Literal["captions", "text", "effects", "overlays", "picture", "voice", "music", "sfx"]


class TextClip(BaseModel):
    """A title, lower-third or label on the video (see studio/text_styles.py)."""

    id: str = Field(default_factory=lambda: uuid.uuid4().hex[:10])
    text: str = Field(min_length=1, max_length=500, description="New lines are kept")
    start: float = Field(0.0, ge=0)
    duration: float = Field(3.0, gt=0)
    lane: int = Field(0, ge=0, le=9)
    template: str = "title"
    look: CaptionLook = Field(default_factory=CaptionLook, description="Changes to the template")


class Cover(BaseModel):
    """The video's cover (thumbnail): a moment of the video or a picture, with a title."""

    source: Literal["frame", "image"] = "frame"
    time: float = Field(0.0, ge=0, description="With 'frame': the moment of the video")
    image: str | None = Field(None, description="With 'image': a picture in the project")
    text: str = Field("", max_length=300, description="Title on the cover (new lines kept)")
    template: str = "title"
    look: CaptionLook = Field(default_factory=CaptionLook, description="Changes to the template")


class ImageLook(BaseModel):
    """How the Image Studio draws this project's pictures (references from the library)."""

    subjects: list[str] = Field(default_factory=list, max_length=3, description="Characters")
    scene: str | None = Field(None, description="A place / setting reference")
    style: str | None = Field(None, description="An art style reference")
    style_text: str = Field("", max_length=1000, description="The style in words")
    instructions: str = Field(
        "", max_length=2000, description="Rules for every picture (same hero, same clothes…)"
    )
    follow_voice: bool = Field(
        True, description="Tell the drawer what the narrator says before, during and after"
    )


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
    voice_start: float = Field(0.0, ge=0, le=3600, description="The voiceover starts this late")
    hidden_tracks: list[TrackName] = Field(
        default_factory=list, description="Hidden / muted tracks: left out of the video too"
    )
    audio_clips: list[AudioClip] = Field(default_factory=list, description="Music and sound FX")
    scenes: list[Scene] = Field(default_factory=list)
    overlays: list[Overlay] = Field(default_factory=list, description="Pictures on top")
    effects: list[EffectClip] = Field(default_factory=list, description="Video effects")
    texts: list[TextClip] = Field(default_factory=list, description="Titles and labels")
    cover: Cover = Field(default_factory=Cover)
    image_look: ImageLook = Field(default_factory=ImageLook)
    instructions: str = Field(
        "", max_length=4000, description="Rules for this video (script, prompts and pictures)"
    )

    @field_validator("scenes")
    @classmethod
    def _sorted_and_unique(cls, scenes: list[Scene]) -> list[Scene]:
        scenes = sorted(scenes, key=lambda s: s.start)
        for before, after in zip(scenes, scenes[1:], strict=False):
            if before.start == after.start:
                raise ValueError(f"Two scenes start at the same time ({after.start}s)")
        return scenes

    @property
    def video_duration(self) -> float | None:
        """How long the video is: until the voiceover ends (it may start a bit later)."""
        if not self.audio_duration:
            return None
        return round(self.voice_start + self.audio_duration, 3)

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
