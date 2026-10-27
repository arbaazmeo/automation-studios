"""The caption style catalogue.

Fonts come from assets/fonts (free fonts under the SIL Open Font License or the
Apache License, bundled with the app so every computer draws them the same way).

How the eye-catching tricks work (all standard ASS subtitle tags):
- word box:   the spoken word gets a very thick outline in a bright colour, which
              merges into a rounded "pill" behind the word
- glow:       a blurred, coloured outline
- pop:        the word starts small, grows a bit too big, then settles (overshoot)
- emphasis:   important words (numbers, long words) get an accent colour automatically
"""

from typing import Literal

from pydantic import BaseModel

from studio.models import Position

Animation = Literal[
    "karaoke",  # words fill with colour as they are spoken
    "highlight",  # the spoken word changes colour (or gets a box)
    "pop",  # one word at a time, popping in
    "word",  # one word at a time, no animation
    "typewriter",  # words appear one after another
    "fade",  # whole line fades in
    "slide",  # whole line slides up while fading in
    "bounce",  # the spoken word jumps
    "wobble",  # the spoken word tilts in
    "static",  # plain subtitles
]
Category = Literal["Trending", "Word by word", "Karaoke", "Bold & fun", "Clean", "Cinematic"]

# Fonts bundled in assets/fonts (family names as the subtitle engine sees them)
BUNDLED_FONTS = {
    "Poppins Black": "Poppins-Black.ttf",
    "Poppins ExtraBold": "Poppins-ExtraBold.ttf",
    "Poppins": "Poppins-Bold.ttf",
    "Anton": "Anton-Regular.ttf",
    "Bebas Neue": "BebasNeue-Regular.ttf",
    "Bangers": "Bangers-Regular.ttf",
    "Archivo Black": "ArchivoBlack-Regular.ttf",
    "Luckiest Guy": "LuckiestGuy-Regular.ttf",
    "Permanent Marker": "PermanentMarker-Regular.ttf",
    "Titan One": "TitanOne-Regular.ttf",
    "Righteous": "Righteous-Regular.ttf",
    "Kanit Black": "Kanit-Black.ttf",
    "Playfair Display": "PlayfairDisplay.ttf",
    "Noto Nastaliq Urdu": "NotoNastaliqUrdu.ttf",
    "Noto Sans Arabic": "NotoSansArabic.ttf",
    "Noto Sans Devanagari": "NotoSansDevanagari.ttf",
}
URDU_FONT = "Noto Nastaliq Urdu"
HINDI_FONT = "Noto Sans Devanagari"


class CaptionStyle(BaseModel):
    name: str
    description: str
    category: Category = "Trending"
    animation: Animation
    font: str = "Poppins Black"
    size: int = 70  # at 1080 pixels; scaled for other sizes
    bold: bool = False  # the bundled fonts are already heavy
    italic: bool = False
    spacing: float = 0  # extra space between letters
    color: str = "#FFFFFF"  # text
    highlight: str = "#FFD400"  # the word being spoken
    accent: str | None = None  # colour for important words (None = no emphasis)
    outline_color: str = "#000000"
    outline: float = 5
    shadow: float = 2
    glow: bool = False  # soft glowing outline
    box: bool = False  # solid box behind the whole line
    box_color: str = "#00000060"  # last two digits = transparency (00 solid … FF invisible)
    word_box: bool = False  # coloured pill behind the spoken word
    word_box_color: str = "#FFD400"
    word_box_text: str = "#000000"  # text colour on the pill
    position: Position = "bottom"
    uppercase: bool = False
    max_words: int | None = None  # words on screen at once (None = depends on video shape)
    max_chars: int | None = None  # letters per line before breaking


def _s(name, description, category, animation, **kw) -> CaptionStyle:
    return CaptionStyle(
        name=name, description=description, category=category, animation=animation, **kw
    )


CAPTION_STYLES = [
    # ------------------------------------------------------------ Trending
    _s("spotlight", "Spoken word on a yellow pill", "Trending", "highlight",
       word_box=True, max_words=3, position="middle", size=76),
    _s("spotlight-green", "Spoken word on a green pill", "Trending", "highlight",
       word_box=True, word_box_color="#2BE36B", max_words=3, position="middle", size=76),
    _s("spotlight-purple", "Spoken word on a purple pill, white text", "Trending", "highlight",
       word_box=True, word_box_color="#7C3AED", word_box_text="#FFFFFF", max_words=3,
       position="middle", size=76),
    _s("punchy", "Huge uppercase, one word at a time", "Trending", "pop",
       font="Anton", size=130, uppercase=True, outline=7, shadow=4, max_words=1,
       position="middle", accent="#FFD400"),
    _s("punchy-duo", "Uppercase, two words, spoken one in yellow", "Trending", "highlight",
       font="Anton", size=112, uppercase=True, outline=7, shadow=4, max_words=2,
       position="middle"),
    _s("viral-bold", "Big bold uppercase, Shorts style", "Trending", "pop",
       font="Archivo Black", size=118, uppercase=True, outline=8, shadow=3, max_words=1,
       position="middle", accent="#39FF6A"),
    _s("viral-two-words", "Bold uppercase, two words at a time", "Trending", "highlight",
       font="Archivo Black", size=104, uppercase=True, outline=8, shadow=3, max_words=2,
       position="middle"),
    _s("glow-green", "Neon green glow on the spoken word", "Trending", "highlight",
       font="Poppins ExtraBold", highlight="#39FF6A", glow=True, outline=3,
       outline_color="#0B3D1A", max_words=3, position="middle"),
    _s("smart-emphasis", "Key words in colour, the rest white", "Trending", "pop",
       font="Poppins Black", size=84, accent="#FF9F1C", highlight="#FFFFFF", max_words=3,
       position="middle"),
    # ------------------------------------------------------------ Word by word
    _s("pop-white", "One word at a time, pops in", "Word by word", "pop",
       size=104, max_words=1, position="middle"),
    _s("pop-yellow", "Yellow words popping in", "Word by word", "pop",
       size=104, color="#FFD400", max_words=1, position="middle"),
    _s("word-by-word", "Single words, no animation", "Word by word", "word",
       size=96, max_words=1, position="middle"),
    _s("wobble", "Spoken word tilts in", "Word by word", "wobble",
       font="Poppins Black", max_words=3, position="middle"),
    _s("bounce-yellow", "Spoken word bounces, yellow", "Word by word", "bounce"),
    _s("bounce-white", "Spoken word bounces, white", "Word by word", "bounce",
       highlight="#FFFFFF"),
    _s("typewriter", "Words appear one after another", "Word by word", "typewriter",
       font="Poppins"),
    # ------------------------------------------------------------ Karaoke
    _s("karaoke-yellow", "Words fill yellow as they're spoken", "Karaoke", "karaoke"),
    _s("karaoke-green", "Green karaoke fill", "Karaoke", "karaoke", highlight="#39FF6A"),
    _s("karaoke-cyan", "Cyan karaoke fill", "Karaoke", "karaoke", highlight="#2BE4FF"),
    _s("karaoke-pink", "Pink karaoke fill", "Karaoke", "karaoke", highlight="#FF4FB8"),
    _s("karaoke-box", "Karaoke on a dark box", "Karaoke", "karaoke",
       box=True, outline=14, shadow=0),
    # ------------------------------------------------------------ Bold & fun
    _s("comic", "Comic-book letters", "Bold & fun", "wobble",
       font="Bangers", size=92, color="#FFE14D", highlight="#FF5A1F", outline=6, spacing=2,
       max_words=3, position="middle"),
    _s("bubble", "Round letters with a pink outline", "Bold & fun", "bounce",
       font="Luckiest Guy", size=86, highlight="#FFE14D", outline_color="#FF3FA4", outline=7,
       max_words=3, position="middle"),
    _s("marker", "Hand-written marker", "Bold & fun", "pop",
       font="Permanent Marker", size=86, highlight="#FF3B3B", max_words=3, position="middle"),
    _s("kids-bounce", "Big, bouncy and colourful", "Bold & fun", "bounce",
       font="Titan One", size=86, highlight="#00D1FF", max_words=3, position="middle"),
    _s("retro", "Retro rounded letters", "Bold & fun", "highlight",
       font="Righteous", size=80, color="#FFF4E0", highlight="#FF7A00",
       outline_color="#0F766E", outline=5, max_words=3),
    _s("gaming", "Gaming style with cyan glow", "Bold & fun", "pop",
       font="Kanit Black", size=92, uppercase=True, highlight="#2BE4FF", glow=True,
       outline_color="#0E4D64", outline=3, max_words=2, position="middle"),
    _s("neon-pink", "Glowing pink neon", "Bold & fun", "highlight",
       color="#FFE6F4", highlight="#FF3FB0", outline_color="#FF3FB0", glow=True, outline=3,
       shadow=0),
    _s("neon-blue", "Glowing blue neon", "Bold & fun", "highlight",
       color="#E6F6FF", highlight="#2BC8FF", outline_color="#1E7BFF", glow=True, outline=3,
       shadow=0),
    _s("gold-glow", "Golden glowing words", "Bold & fun", "highlight",
       color="#FFF3C4", highlight="#FFB800", outline_color="#5A3B00", glow=True, outline=4),
    # ------------------------------------------------------------ Clean
    _s("highlight-yellow", "Spoken word turns yellow", "Clean", "highlight", font="Poppins"),
    _s("highlight-green", "Spoken word turns green", "Clean", "highlight", font="Poppins",
       highlight="#39FF6A"),
    _s("highlight-red", "Spoken word turns red", "Clean", "highlight", font="Poppins",
       highlight="#FF3B3B"),
    _s("highlight-purple", "Spoken word turns purple", "Clean", "highlight", font="Poppins",
       highlight="#B26BFF"),
    _s("highlight-box", "Highlight on a dark box", "Clean", "highlight", font="Poppins",
       box=True, outline=14, shadow=0),
    _s("highlight-white-box", "Black text on a white box", "Clean", "highlight",
       font="Poppins", color="#111111", highlight="#E0201B", box=True, box_color="#FFFFFF00",
       outline=14, shadow=0),
    _s("classic", "Plain white subtitles", "Clean", "static", font="Poppins", size=60,
       outline=3),
    _s("classic-fade", "White subtitles that fade in", "Clean", "fade", font="Poppins",
       size=60, outline=3),
    _s("slide-up", "Lines slide up softly", "Clean", "slide", font="Poppins", size=64),
    _s("netflix", "Clean, soft shadow", "Clean", "static", font="Poppins", size=56,
       outline=1.5, shadow=2),
    _s("boxed-black", "White text on a black box", "Clean", "static", font="Poppins",
       box=True, outline=14, shadow=0),
    _s("boxed-white", "Black text on a white box", "Clean", "static", font="Poppins",
       color="#111111", box=True, box_color="#FFFFFF00", outline=14, shadow=0),
    _s("two-line", "Up to two lines, bottom", "Clean", "static", font="Poppins", size=56,
       max_words=12),
    _s("top-minimal", "Small captions at the top", "Clean", "fade", font="Poppins",
       position="top", size=52, outline=2),
    _s("middle-bold", "Bold in the middle of the screen", "Clean", "highlight",
       position="middle", size=78),
    _s("typewriter-mono", "Typewriter in a typewriter font", "Clean", "typewriter",
       font="Courier New", bold=True),
    # ------------------------------------------------------------ Cinematic
    _s("cinema-bebas", "Tall cinematic letters, wide spacing", "Cinematic", "fade",
       font="Bebas Neue", size=92, uppercase=True, spacing=6, outline=2, shadow=3),
    _s("documentary-serif", "Elegant serif font", "Cinematic", "fade",
       font="Playfair Display", size=64, outline=2, shadow=2),
    _s("elegant-italic", "Soft italic serif, slides up", "Cinematic", "slide",
       font="Playfair Display", italic=True, size=66, outline=1.5, shadow=3),
    _s("horror-red", "Blood red with a dark outline", "Cinematic", "fade",
       font="Playfair Display", color="#D90000", highlight="#FF2A2A", outline=5),
    _s("trailer", "Movie-trailer uppercase", "Cinematic", "slide",
       font="Anton", size=96, uppercase=True, spacing=4, outline=3, shadow=4,
       position="middle"),
]  # fmt: skip

STYLES_BY_NAME = {style.name: style for style in CAPTION_STYLES}
