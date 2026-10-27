import json
import subprocess

import httpx
import pytest
from fastapi.testclient import TestClient

from studio import captions
from studio.api.main import app
from studio.api.projects import get_store
from studio.captions import (
    CAPTION_STYLES,
    STYLES_BY_NAME,
    CaptionError,
    Line,
    build_ass,
    build_srt,
    generate_words,
    group_words,
    lines_to_words,
    load_words,
    save_words,
    words_from_groq,
    words_from_script,
)
from studio.models import CaptionSettings, Project, Scene
from studio.projects import ProjectStore
from studio.render import render_project
from studio.voice import Word
from studio.voiceover import import_voiceover


def w(text, start, end):
    return Word(text=text, start=start, end=end)


SENTENCE = [
    w("Ancient", 0.0, 0.4), w("surgeons", 0.4, 0.9), w("used", 0.9, 1.1), w("ants.", 1.1, 1.5),
    w("Really", 2.5, 2.9), w("big", 2.9, 3.1), w("ants", 3.1, 3.5),
]  # fmt: skip


def test_group_words_breaks_on_size_sentence_and_pause():
    groups = group_words(SENTENCE, max_words=3)
    assert [[x.text for x in g] for g in groups] == [
        ["Ancient", "surgeons", "used"],
        ["ants."],  # sentence ends
        ["Really", "big", "ants"],  # after a pause
    ]


def test_words_from_script_stay_inside_each_scene():
    project = Project(
        slug="p", title="p", audio="a.mp3", audio_duration=10,
        scenes=[Scene(start=0, text="Hello there, friend."), Scene(start=4, text="Bye now.")],
    )  # fmt: skip
    words = words_from_script(project)
    assert [x.text for x in words] == ["Hello", "there,", "friend.", "Bye", "now."]
    assert all(a.end <= b.start + 1e-6 for a, b in zip(words, words[1:], strict=False))
    assert words[2].end <= 4 and words[3].start == 4 and words[-1].end <= 10
    with pytest.raises(CaptionError, match="no narration"):
        words_from_script(project.model_copy(update={"scenes": [Scene(start=0)]}))


def test_ass_karaoke_and_colours():
    style = STYLES_BY_NAME["karaoke-yellow"]
    text = build_ass(SENTENCE, style, 1920, 1080, "16:9")
    assert "PlayResX: 1920" in text and "PlayResY: 1080" in text
    # yellow #FFD400 is written backwards in ASS: &H00 00 D4 FF
    assert "&H0000D4FF" in text
    assert "\\kf40}Ancient" in text  # 0.4 s = 40 hundredths
    assert text.count("Dialogue:") == 2  # two lines of up to 6 words


def test_ass_highlight_makes_one_event_per_word():
    style = STYLES_BY_NAME["highlight-yellow"]
    text = build_ass(SENTENCE, style, 1080, 1920, "9:16")
    assert text.count("Dialogue:") == len(SENTENCE)
    # Shorts: 3 words per caption, kept above the app's buttons (22% from the bottom)
    assert ",2,65,65,422," in text.replace(" ", "")


def test_ass_settings_override_the_style():
    style = STYLES_BY_NAME["classic"]
    settings = CaptionSettings(position="top", uppercase=True, max_words=2)
    text = build_ass(SENTENCE, style, 1920, 1080, "16:9", settings)
    assert "ANCIENT SURGEONS" in text
    assert ",8," in text  # alignment 8 = top centre


def test_srt():
    srt = build_srt(SENTENCE)
    assert srt.startswith("1\n00:00:00,000 --> 00:00:01,500\nAncient surgeons used ants.\n")


def test_edited_lines_keep_or_spread_timing():
    lines = [
        Line(start=0.0, end=1.5, text="Ancient surgeons used ants."),  # unchanged
        Line(start=2.5, end=3.5, text="Really huge ants indeed"),  # edited
    ]
    words = lines_to_words(lines, SENTENCE)
    assert words[:4] == SENTENCE[:4]
    assert [x.text for x in words[4:]] == ["Really", "huge", "ants", "indeed"]
    assert words[4].start == 2.5 and words[-1].end == pytest.approx(3.5, abs=0.01)


class FakeResponse:
    def __init__(self, status, payload):
        self.status_code, self._payload, self.text = status, payload, json.dumps(payload)

    def json(self):
        return self._payload


def test_groq_transcription(tmp_path, silence, monkeypatch):
    audio = tmp_path / "vo.mp3"
    silence(audio, 2)
    sent = {}

    def fake_post(url, headers, data, files, timeout):
        sent.update(url=url, auth=headers["Authorization"], data=data)
        return FakeResponse(200, {"words": [
            {"word": " Hello", "start": 0.1, "end": 0.5},
            {"word": "world", "start": 0.6, "end": 1.0},
        ]})  # fmt: skip

    monkeypatch.setattr(httpx, "post", fake_post)
    words = words_from_groq(audio, "key-123", language="ur")
    assert [x.text for x in words] == ["Hello", "world"]
    assert sent["auth"] == "Bearer key-123"
    assert sent["data"]["language"] == "ur"
    assert sent["data"]["timestamp_granularities[]"] == "word"

    monkeypatch.setattr(httpx, "post", lambda *a, **k: FakeResponse(401, {"error": "bad key"}))
    with pytest.raises(CaptionError, match="401"):
        words_from_groq(audio, "wrong")
    with pytest.raises(CaptionError, match="GROQ_API_KEY"):
        words_from_groq(audio, "")


@pytest.fixture
def project_store(tmp_path, silence):
    store = ProjectStore(tmp_path / "projects")
    store.create("Caps")
    project = store.load("caps")
    images = store.folder("caps") / "images"
    for name, color in [("a.png", "navy"), ("b.png", "darkgreen")]:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={color}:s=320x180",
             "-frames:v", "1", str(images / name)],
            check=True,
        )  # fmt: skip
    project.scenes = [
        Scene(start=0, media="images/a.png", text="Ancient surgeons used ants."),
        Scene(start=1.5, media="images/b.png", text="Really big ants."),
    ]
    store.save(project)
    silence(tmp_path / "vo.mp3", 3)
    import_voiceover(store, "caps", tmp_path / "vo.mp3")
    return store


def test_generate_auto_uses_script_without_groq(project_store):
    words, source = generate_words(project_store, "caps")
    assert source == "script"
    assert len(words) == 7
    assert load_words(project_store, "caps") == words
    assert (project_store.folder("caps") / "captions" / "captions.srt").is_file()


def test_new_voiceover_clears_old_captions(project_store, tmp_path, silence):
    generate_words(project_store, "caps")
    silence(tmp_path / "vo2.mp3", 4)
    project = import_voiceover(project_store, "caps", tmp_path / "vo2.mp3")
    assert load_words(project_store, "caps") == []
    assert project.captions.enabled is False


@pytest.mark.parametrize("style", CAPTION_STYLES, ids=lambda s: s.name)
def test_every_caption_style_draws(tmp_path, style):
    ass = tmp_path / "c.ass"
    ass.write_text(build_ass(SENTENCE, style, 320, 180, "16:9"), encoding="utf-8")
    result = subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=320x180:d=1.2:r=10",
         "-vf", "ass=c.ass", "-f", "null", "-"],
        cwd=tmp_path, capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert result.returncode == 0, result.stderr[-400:]


def _frame_brightness(video, frame):
    """Average brightness of the bottom third of one frame (0-255)."""
    out = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(video), "-vf",
         f"select=eq(n\\,{frame}),crop=iw:ih/3:0:ih*2/3,scale=1:1,format=gray",
         "-frames:v", "1", "-f", "rawvideo", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip
    return out[0]


def test_render_draws_captions(project_store):
    store = project_store
    generate_words(store, "caps")
    project = store.load("caps")
    folder = store.folder("caps")
    kwargs = {"size": (320, 180), "fps": 10, "encoder": "x264"}

    plain = render_project(project, folder, "16:9", "preview", **kwargs)
    plain_brightness = _frame_brightness(plain, 5)

    project.captions = CaptionSettings(enabled=True, style="boxed-white")
    store.save(project)
    captioned = render_project(project, folder, "16:9", "preview", **kwargs)

    # a white caption box makes the bottom of the frame much brighter
    assert _frame_brightness(captioned, 5) > plain_brightness + 15
    assert (folder / "captions" / "captions_16x9.ass").is_file()


def test_captions_api(project_store):
    app.dependency_overrides[get_store] = lambda: project_store
    client = TestClient(app)
    try:
        styles = client.get("/api/caption-styles").json()
        assert len(styles) >= 30

        # rendering with captions switched on but not made yet is refused
        client.patch("/api/projects/caps/captions/settings", json={"enabled": True})
        refused = client.post("/api/projects/caps/render", json={})
        assert refused.status_code == 400 and "Make captions" in refused.json()["detail"]

        made = client.post("/api/projects/caps/captions/generate", json={"source": "script"})
        assert made.status_code == 200
        info = made.json()
        assert info["words"] == 7 and info["settings"]["enabled"] is True
        assert info["lines"][0]["text"] == "Ancient surgeons used ants."

        lines = info["lines"]
        lines[0]["text"] = "Old surgeons used ants."
        edited = client.put("/api/projects/caps/captions/lines", json={"lines": lines}).json()
        assert edited["lines"][0]["text"] == "Old surgeons used ants."

        picked = client.patch(
            "/api/projects/caps/captions/settings",
            json={"enabled": True, "style": "viral-bold", "position": "middle"},
        )
        assert picked.json()["settings"]["style"] == "viral-bold"
        bad = client.patch("/api/projects/caps/captions/settings", json={"style": "sparkly"})
        assert bad.status_code == 400

        voice = client.post("/api/projects/caps/captions/generate", json={"source": "voice"})
        assert voice.status_code == 400  # voiceover was imported, not generated here

        cleared = client.delete("/api/projects/caps/captions").json()
        assert cleared["words"] == 0 and cleared["settings"]["enabled"] is False
    finally:
        app.dependency_overrides.clear()


def test_save_words_writes_srt(tmp_path):
    store = ProjectStore(tmp_path / "projects")
    store.create("S")
    save_words(store, "s", SENTENCE)
    srt = (store.folder("s") / "captions" / "captions.srt").read_text(encoding="utf-8")
    assert "Really big ants" in srt
    assert captions.words_path(store, "s").is_file()
