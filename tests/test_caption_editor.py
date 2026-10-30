"""Phase 8: restyling all captions, one caption or one word; animations; free position."""

import re
import subprocess

import pytest

from studio.caption_styles import STYLES_BY_NAME
from studio.captions import Line, build_ass, lines_to_words, load_words
from studio.fonts import ass_size
from studio.models import CaptionLook, CaptionSettings, WordLook
from studio.timeline import TimelineEdit, apply_edit
from studio.voice import Word
from tests.test_captions import project_store  # noqa: F401  (fixture)

W, H = 1920, 1080


def words(*looks):
    """Two captions of two words: 'One two.' and 'Three four.'"""
    texts = ["One", "two.", "Three", "four."]
    out = [Word(text=t, start=i * 0.5, end=i * 0.5 + 0.45) for i, t in enumerate(texts)]
    for i, look in enumerate(looks):
        if look:
            out[i] = out[i].model_copy(update=look)
    return out


def events(ass):
    return [line for line in ass.splitlines() if line.startswith("Dialogue:")]


def style_line(ass):
    return next(line for line in ass.splitlines() if line.startswith("Style: Cap"))


def build(ws, style="highlight-yellow", **custom):
    settings = CaptionSettings(enabled=True, style=style, custom=CaptionLook(**custom))
    return build_ass(ws, STYLES_BY_NAME[style], W, H, "16:9", settings)


def test_changes_for_all_captions_go_into_the_style():
    ass = build(words(), font="Anton", size=100, color="#FF0000", outline=8)
    fields = style_line(ass).split(",")
    assert fields[1] == "Anton"
    # 16:9 draws 1.2× bigger, and × Anton's line height so libass draws the letters as
    # big as the browser preview (see studio/fonts.py)
    assert fields[2] == str(ass_size(100 * 1.2, "Anton")) == "208"
    assert fields[3] == "&H000000FF"  # red, written backwards (BGR)
    assert fields[16] == "9.6"


def test_one_caption_restyled_leaves_the_others_alone():
    red = {"look": CaptionLook(color="#FF0000", font="Bangers", size=90)}
    ass = build(words(None, None, red, red))
    first, second = events(ass)[:2], events(ass)[2:]
    assert all("\\fnBangers" not in e and "&H000000FF" not in e for e in first)
    size = f"\\fs{ass_size(108, 'Bangers')}"  # 90 × 1.2, corrected for libass (fonts.py)
    assert all("\\fnBangers" in e and "\\1c&H000000FF" in e and size in e for e in second)


def test_word_emphasis():
    big = {"word_look": WordLook(emphasis=True)}
    ass = build(words(None, big), style="classic")
    second_word = events(ass)[0].split(" ")[-1]
    assert "\\b1" in second_word and re.search(r"\\fs\d+", second_word)
    colored = {"word_look": WordLook(color="#00FF00")}
    assert "\\1c&H0000FF00" in events(build(words(colored), style="classic"))[0]


def test_free_position_and_presets_per_caption():
    ass = build(words(), pos_x=0.25, pos_y=0.3)
    assert all("\\an5\\pos(480,324)" in e for e in events(ass))
    top = {"look": CaptionLook(position="top")}
    ass = build(words(None, None, top, top), style="classic")
    assert "\\pos(" not in events(ass)[0] and "\\an5\\pos(960," in events(ass)[1]


def test_in_out_and_loop_animations():
    ass = build(
        words(), style="highlight-yellow", anim_in="fade", anim_out="pop", anim_loop="pulse"
    )
    first_caption = events(ass)[:2]  # highlight: one event per word
    assert "\\fad(220,0)" in first_caption[0] and "\\fad" not in first_caption[1]
    assert "\\fscx0\\fscy0" in first_caption[1] and "\\fscx0\\fscy0" not in first_caption[0]
    slide = build(words(), style="classic", anim_in="slide-up", anim_out="slide-down")
    assert "\\move(" in events(slide)[0]


@pytest.mark.parametrize("anim_in", ["none", "fade", "pop", "slide-up", "zoom"])
@pytest.mark.parametrize("style", ["karaoke-yellow", "spotlight", "pop-white", "slide-up"])
def test_every_combination_draws(tmp_path, style, anim_in):
    look = {
        "look": CaptionLook(
            color="#22CCFF", anim_out="zoom", anim_loop="wobble", pos_x=0.5, pos_y=0.4
        )
    }
    emphasis = {"word_look": WordLook(emphasis=True, size=1.4)}
    ass = build(words(None, emphasis, look, look), style=style, anim_in=anim_in, glow=True)
    (tmp_path / "c.ass").write_text(ass, encoding="utf-8")
    result = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x180:d=2:r=10",
         "-vf", "ass=c.ass", "-f", "null", "-"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-400:]


def test_edited_text_keeps_the_caption_look():
    look = CaptionLook(color="#FF0000")
    old = [
        Word(text="Hello", start=0, end=0.5, look=look),
        Word(text="there", start=0.5, end=1, look=look),
    ]
    new = lines_to_words([Line(start=0, end=1, text="Hi there friend")], old)
    assert [w.text for w in new] == ["Hi", "there", "friend"] and all(w.look == look for w in new)


def test_timeline_saves_looks_and_caption_settings(project_store):  # noqa: F811
    project = project_store.load("caps")
    styled = [
        Word(
            text="Big",
            start=0.1,
            end=0.5,
            look=CaptionLook(size=120),
            word_look=WordLook(bold=True),
        ),
        Word(text="news", start=0.5, end=0.9),
    ]
    settings = CaptionSettings(enabled=True, style="spotlight", custom=CaptionLook(anim_in="pop"))
    edit = TimelineEdit(scenes=project.scenes, audio_clips=[], words=styled, captions=settings)
    saved = apply_edit(project_store, "caps", edit)
    assert saved.captions.custom.anim_in == "pop"
    again = load_words(project_store, "caps")
    assert again[0].look.size == 120 and again[0].word_look.bold and again[1].look is None
    raw = (project_store.folder("caps") / "captions" / "words.json").read_text("utf-8")
    assert '"word_look": null' not in raw  # empty looks aren't written
    bad = edit.model_copy(update={"captions": settings.model_copy(update={"style": "nope"})})
    with pytest.raises(ValueError, match="Unknown caption style"):
        apply_edit(project_store, "caps", bad)


def test_colours_are_checked():
    with pytest.raises(ValueError):
        CaptionLook(color="red")
    assert CaptionLook(color="#ff00ff80").color == "#ff00ff80"


def test_export_text_is_as_big_as_the_preview():
    """libass fits a font's whole line height into its size, the browser only the
    letters: sizes are corrected per font so the export matches the editor."""
    from studio.fonts import font_ratio
    from studio.render import FONTS_DIR

    names, ratio = font_ratio(FONTS_DIR / "Poppins-Bold.ttf")
    assert "poppins" in names and round(ratio, 3) == 1.762
    assert ass_size(60, "Poppins") == 106 and ass_size(60, "poppins black") == 106
    assert ass_size(60, "Some Unknown Font") == 60  # unknown fonts: unchanged
    urdu = build([Word(text="سلام", start=0, end=1)], style="classic")
    assert "\\fnNoto Nastaliq Urdu\\fs" in events(urdu)[0]


def test_glow_never_blurs_the_letters():
    """Glow is a blurred copy on the layer below; the real letters carry no blur."""
    ass = build(words(), style="glow-green", outline=0)
    glow = [e for e in events(ass) if e.startswith("Dialogue: 0,")]
    sharp = [e for e in events(ass) if e.startswith("Dialogue: 1,")]
    assert glow and len(glow) == len(sharp)
    assert all("\\blur" in e and "\\1a&HFF&" in e for e in glow)  # invisible letters, halo
    assert not any("\\blur" in e for e in sharp)
