"""The caption look upgrade: bundled fonts, emphasis, scaling and hover previews."""

import re

from fastapi.testclient import TestClient

from studio import caption_preview
from studio.api.main import app
from studio.api.projects import get_store
from studio.caption_preview import make_preview
from studio.caption_styles import BUNDLED_FONTS, STYLES_BY_NAME
from studio.captions import build_ass, key_word_of
from studio.models import CaptionSettings
from studio.render import FONTS_DIR
from studio.voice import Word
from tests.test_captions import SENTENCE, project_store  # noqa: F401  (fixture)


def test_every_bundled_font_is_in_the_folder():
    for file in BUNDLED_FONTS.values():
        assert (FONTS_DIR / file).is_file(), file
    assert any((FONTS_DIR / "licenses").iterdir())


def test_every_style_uses_a_known_font():
    for style in STYLES_BY_NAME.values():
        assert style.font in BUNDLED_FONTS or style.font == "Courier New", style.name


def test_key_word_prefers_numbers_then_long_words():
    words = [Word(text=t, start=0, end=1) for t in ["The", "incredible", "story", "of", "1066"]]
    assert key_word_of(words).text == "1066"
    assert key_word_of(words[:4]).text == "incredible"
    assert key_word_of([Word(text="and", start=0, end=1)]) is None


def _font_size(ass: str) -> int:
    return int(re.search(r"^Style: [^,]+,[^,]+,(\d+)", ass, re.M).group(1))


def test_vertical_captions_are_drawn_bigger():
    style = STYLES_BY_NAME["spotlight"]
    wide = build_ass(SENTENCE, style, 1920, 1080, "16:9")
    tall = build_ass(SENTENCE, style, 1080, 1920, "9:16")
    assert _font_size(tall) > _font_size(wide)


def test_urdu_words_get_an_urdu_font():
    words = [Word(text="سلام", start=0, end=0.5), Word(text="دنیا", start=0.5, end=1)]
    ass = build_ass(words, STYLES_BY_NAME["highlight-yellow"], 1920, 1080, "16:9")
    assert "\\fnNoto Nastaliq Urdu" in ass


def test_preview_is_made_once_and_reused(project_store, monkeypatch):  # noqa: F811
    calls = []
    real = caption_preview.render_project
    monkeypatch.setattr(
        caption_preview, "render_project", lambda *a, **k: calls.append(1) or real(*a, **k)
    )
    settings = CaptionSettings(style="spotlight")
    first = make_preview(project_store, "caps", settings)
    assert first.is_file() and first.parent.name == ".previews"
    assert make_preview(project_store, "caps", settings) == first
    assert len(calls) == 1
    other = make_preview(project_store, "caps", CaptionSettings(style="punchy"))
    assert other != first and len(calls) == 2


def test_preview_api_and_fonts(project_store):  # noqa: F811
    app.dependency_overrides[get_store] = lambda: project_store
    client = TestClient(app)
    try:
        made = client.post("/api/projects/caps/captions/preview", json={"style": "comic"})
        assert made.status_code == 200, made.text
        video = client.get(made.json()["url"])
        assert video.status_code == 200 and len(video.content) > 1000

        bad = client.post("/api/projects/caps/captions/preview", json={"style": "nope"})
        assert bad.status_code == 400

        font = client.get("/api/fonts/Anton-Regular.ttf")
        assert font.status_code == 200 and len(font.content) > 10_000
    finally:
        app.dependency_overrides.clear()
