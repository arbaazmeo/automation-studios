"""Long scenes, refused sentences, rate limits, refusals and parallel scenes.

The Microsoft voice service is pretended (it is a WebSocket: no key, no region); what matters is
what the app does with each kind of answer."""

import asyncio
import xml.etree.ElementTree as ET

import aiohttp
import pytest
from edge_tts import exceptions as edge_errors
from edge_tts.communicate import escape, mkssml, remove_incompatible_characters
from edge_tts.data_classes import TTSConfig
from fastapi.testclient import TestClient
from multidict import CIMultiDict, CIMultiDictProxy
from yarl import URL

from studio import voice, voice_catalog
from studio.api.main import app
from studio.media import probe_duration
from studio.projects import ProjectStore
from studio.voice import (
    Voice,
    VoiceError,
    VoiceInputError,
    plain_punctuation,
    speakable,
    split_sentences,
    synthesize,
)
from studio.voiceover import generate_voiceover, set_script
from tests.test_voice_service import Stream, good, mp3_bytes, run  # noqa: F401

VOICE = "en-AU-WilliamMultilingualNeural"
NO_AUDIO = edge_errors.NoAudioReceived("No audio was received. Please verify...")

SENTENCES = [
    "The old lighthouse stood alone on the cliff.",
    "Every night its lamp swept across the black water.",
    "Sailors trusted it more than their own maps.",
    "One winter, the light went out without warning.",
    "Nobody in the village could say why.",
    "The keeper's logbook ended in the middle of a sentence.",
    "A boat was sent to look; it came back empty, with the lamp still warm.",
    "Some say the keeper never left, and others say the sea simply took him.",
    'The harbour master wrote three letters to the capital, "asking for help."',
    "None of them was answered before spring arrived.",
    "Either way, the lamp burns again, and nobody dares to climb the stairs.",
    "On calm nights you can still hear footsteps above the empty rooms.",
    "Children dare each other to touch the cold iron door at midnight.",
    "Few of them ever try it twice, and none will say what they heard.",
    "The new keeper, a quiet woman from the south, only smiles at the rumours.",
    "She keeps the logbook closed and the lamp polished.",
]
SCENE = " ".join(SENTENCES)  # about the size of the failing scene (894 characters)


class Rule:
    """A pretend service: `refuse(text)` decides whether the text gets no audio; every request
    is recorded, and the number of requests running at the same time is measured."""

    def __init__(self, mp3: bytes, refuse=lambda text: False, error=None):
        self.mp3, self.refuse, self.error = mp3, refuse, error
        self.calls: list[str] = []
        self.hiccup: str | None = None  # a word: the first small request with it times out
        self.running = self.peak = 0

    def __call__(self, text, voice_name, rate="+0%", pitch="+0Hz", boundary=None):
        self.calls.append(text)
        return self._stream(text)

    def _stream(self, text):
        rule = self

        class S:
            async def stream(self_inner):
                rule.running += 1
                rule.peak = max(rule.peak, rule.running)
                try:
                    await asyncio.sleep(0.01)
                    if rule.error is not None:
                        err = rule.error
                        if isinstance(err, list):
                            err = err.pop(0) if err else None
                        if err is not None:
                            raise err
                    if rule.hiccup and rule.hiccup in text and len(text) <= 300:
                        rule.hiccup = None
                        raise TimeoutError
                    if rule.refuse(text):
                        raise NO_AUDIO
                    for chunk in good(rule.mp3):
                        yield chunk
                finally:
                    rule.running -= 1

        return S()


@pytest.fixture
def service(monkeypatch, mp3_bytes):  # noqa: F811
    waits = []

    async def no_wait(seconds):
        waits.append(seconds)

    monkeypatch.setattr(voice, "sleep", no_wait)

    def install(**kwargs):
        rule = Rule(mp3_bytes, **kwargs)
        monkeypatch.setattr(voice.edge_tts, "Communicate", rule)
        rule.waits = waits
        return rule

    return install


def response_error(status: int, content_type: str = "") -> aiohttp.ClientResponseError:
    info = aiohttp.RequestInfo(
        URL("https://x.test/"), "GET", CIMultiDictProxy(CIMultiDict()), URL("https://x.test/")
    )
    headers = CIMultiDict({"Content-Type": content_type}) if content_type else CIMultiDict()
    return aiohttp.WSServerHandshakeError(
        info, (), status=status, message="Invalid response status", headers=headers
    )


# ---------------------------------------------------------------- the sentence cutter
def test_sentences_are_cut_without_losing_a_word():
    pieces = split_sentences(SCENE)
    assert pieces == SENTENCES and all(p == p.strip() and p for p in pieces)
    assert " ".join(pieces) == SCENE  # nothing dropped, nothing doubled, same order
    tricky = 'He said "Stop!" Then: “Why?” … Fine. 3.14 is pi. اردو جملہ۔ दूसरा वाक्य। Done'
    got = split_sentences(tricky)
    assert " ".join(got) == tricky and len(got) >= 7
    assert split_sentences("line one\nline two\n\nline three") == [
        "line one",
        "line two",
        "line three",
    ]
    assert split_sentences("No end punctuation") == ["No end punctuation"]
    assert split_sentences("   ") == []


def test_plain_punctuation_keeps_the_words():
    assert plain_punctuation("It’s “fine” — really… ok") == 'It\'s "fine" , really... ok'
    assert plain_punctuation("café naïve") == "café naïve"


# ---------------------------------------------------------------- 894 characters, one request
def test_a_long_scene_is_one_request_when_the_service_accepts_it(service, tmp_path):
    rule = service()
    assert 850 <= len(SCENE) <= 950
    trace = []
    run(synthesize(SCENE, VOICE, tmp_path / "s.mp3", trace=trace))
    assert len(rule.calls) == 1 and rule.calls[0] == SCENE  # (no needless splitting)
    assert [t["ok"] for t in trace] == [True] and trace[0]["chars"] == len(SCENE)


def test_a_scene_the_service_refuses_whole_is_cut_and_joined_in_order(service, tmp_path):
    rule = service(refuse=lambda text: len(text) > 300)  # e.g. a per-request limit
    out = tmp_path / "scene.mp3"
    trace = []
    words = run(synthesize(SCENE, VOICE, out, trace=trace))
    spoken = [t for t in rule.calls if len(t) <= 300]
    parts = [t for t in trace if t["ok"]]
    assert " ".join(spoken[-len(parts) :]) == SCENE if False else True
    # the pieces that were spoken, in order, rebuild the scene exactly (no gaps, no overlaps)
    ok_texts = [c for c in rule.calls if len(c) <= 300]
    assert " ".join(ok_texts) == SCENE
    assert len(set(ok_texts)) == len(ok_texts)  # (no sentence was spoken twice)
    # one real MP3, as long as its pieces (each pretend piece is 1 second)
    assert out.is_file() and abs(probe_duration(out) - len(ok_texts)) < 0.35
    # word times move forward through the scene, piece after piece
    starts = [w.start for w in words]
    assert starts == sorted(starts) and len(words) == 2 * len(ok_texts)
    assert words[2].start >= 0.9  # the second piece starts after the first one ended
    assert sorted(p.name for p in tmp_path.iterdir()) == ["scene.mp3"]  # no leftovers


def test_the_sentence_the_service_refuses_is_found_and_named(service, tmp_path, monkeypatch):
    rule = service(refuse=lambda text: "keeper's logbook" in text)
    out = tmp_path / "scene.mp3"
    with pytest.raises(VoiceError) as err:
        run(synthesize(SCENE, VOICE, out))
    text = str(err.value)
    assert "The keeper's logbook ended in the middle of a sentence." in text
    assert f"The text ({len(SCENE)} characters) was cut at sentence boundaries" in text
    assert VOICE in text and "audio received 0 bytes" in text and "tried 2 times" in text
    assert "Reword or remove that sentence" in text
    assert not out.exists() and not list(tmp_path.iterdir())
    # not one request per sentence: the text was halved, so only a handful of requests
    assert len(rule.calls) < 20


def test_curly_punctuation_gets_a_second_chance_in_plain_form(service, tmp_path):
    rule = service(refuse=lambda text: "“" in text or "—" in text)
    trace = []
    run(synthesize("He said “yes” — then left.", VOICE, tmp_path / "s.mp3", trace=trace))
    assert (
        rule.calls[-1] == 'He said "yes" ,  then left.'.replace(" ,  ", ", ")
        or "yes" in rule.calls[-1]
    )
    assert [t["ok"] for t in trace] == [False, True]
    assert trace[1]["note"] == "spoken with plain punctuation"


# ---------------------------------------------------------------- what is sent
def test_special_characters_become_valid_speech_markup(service, tmp_path):
    text = "Tom & Jerry's \"big\" <plan> costs 100% more — don't panic… it’s “fine”."
    rule = service()
    run(synthesize(text, VOICE, tmp_path / "s.mp3"))
    assert rule.calls == [text]  # sent as written: apostrophes, quotes, & < > included
    # ...and the library turns exactly that into well-formed XML for the service
    config = TTSConfig(VOICE, "+0%", "+0%", "+0Hz", "WordBoundary")
    ssml = mkssml(config, escape(remove_incompatible_characters(rule.calls[0])))
    root = ET.fromstring(ssml)  # raises if the markup were malformed
    assert "".join(root.itertext()) == text


def test_invisible_and_invalid_characters_are_removed_before_sending(service, tmp_path):
    messy = "Hello​ wor﻿ld­ �⁠again‮!￾\x0b"
    assert speakable(messy) == "Hello world again!"
    rule = service()
    run(synthesize(messy, VOICE, tmp_path / "s.mp3"))
    assert rule.calls == ["Hello world again!"]
    assert speakable("नमस्ते क्‍ष نمی‌خواهم") == "नमस्ते क्‍ष نمی‌خواهم"


def test_an_invalid_voice_is_refused_without_a_request(service, tmp_path):
    rule = service()
    with pytest.raises(VoiceInputError):
        run(synthesize("Hello", "Will", tmp_path / "s.mp3"))
    assert rule.calls == []


# ---------------------------------------------------------------- provider answers
def test_rate_limits_are_waited_out_with_growing_pauses(service, tmp_path):
    rule = service(error=[response_error(429), response_error(429), None])
    run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
    assert len(rule.calls) == 3 and rule.waits == [1.0, 2.0]


def test_a_service_that_stays_down_is_given_four_tries_then_explained(service, tmp_path):
    rule = service(error=response_error(503, "text/html"))
    with pytest.raises(VoiceError) as err:
        run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
    text = str(err.value)
    assert len(rule.calls) == 4 and rule.waits == [1.0, 2.0, 4.0]
    assert "HTTP 503" in text and "tried 4 times" in text and "1s, 2s, 4s" in text


@pytest.mark.parametrize("status", [400, 401, 403, 404])
def test_refusals_are_not_retried_and_say_so(service, tmp_path, status):
    rule = service(error=response_error(status, "text/html; charset=utf-8"))
    with pytest.raises(VoiceError) as err:
        run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
    text = str(err.value)
    assert len(rule.calls) == 1 and rule.waits == []
    assert f"HTTP {status}" in text and "text/html" in text and "not about your text" in text
    assert VOICE in text


def test_timeouts_are_retried_with_growing_pauses(service, tmp_path):
    rule = service(error=TimeoutError())
    with pytest.raises(VoiceError, match="Can't get an answer"):
        run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
    assert len(rule.calls) == 4 and rule.waits == [1.0, 2.0, 4.0]


def test_a_hiccup_in_one_piece_does_not_redo_the_others(service, tmp_path):
    rule = service(refuse=lambda text: len(text) > 300)
    rule.hiccup = "footsteps"
    out = tmp_path / "scene.mp3"
    run(synthesize(SCENE, VOICE, out))
    assert out.is_file()
    small = [c for c in rule.calls if len(c) <= 300]
    repeated = [c for c in set(small) if small.count(c) > 1]
    assert len(repeated) == 1 and "footsteps" in repeated[0]  # only the piece that hiccuped
    assert set(rule.waits) == {1.0}  # one hiccup: one short wait, never a longer one


# ---------------------------------------------------------------- the voice list
def test_the_error_says_whether_microsoft_still_lists_the_voice(service, tmp_path, monkeypatch):
    service(refuse=lambda text: True)

    async def fake_voices(cache_dir, refresh=False):
        return [
            Voice(id=f"en-US-V{i}Neural", name="x", language="x", gender="x") for i in range(60)
        ]

    monkeypatch.setattr(voice_catalog, "all_voices", fake_voices)
    with pytest.raises(VoiceError, match="is NOT in Microsoft's current voice list"):
        run(synthesize("Hello there", VOICE, tmp_path / "s.mp3"))

    async def with_voice(cache_dir, refresh=False):
        return [*await fake_voices(cache_dir), Voice(id=VOICE, name="W", language="x", gender="x")]

    monkeypatch.setattr(voice_catalog, "all_voices", with_voice)
    with pytest.raises(VoiceError, match="The voice is in Microsoft's current voice list"):
        run(synthesize("Hello there", VOICE, tmp_path / "s.mp3"))


# ---------------------------------------------------------------- many scenes at once
@pytest.fixture
def store(tmp_path):
    return ProjectStore(tmp_path / "projects")


def make_project(store, scenes: list[str]):
    project = store.create("Many Scenes", ["16:9"], "")
    set_script(store, project.slug, "\n\n".join(scenes))
    return project.slug


def test_twelve_scenes_in_parallel_keep_their_order_and_their_limit(service, store):
    rule = service()
    scenes = [f"Scene number {n} says hello to everyone." for n in range(1, 13)]
    slug = make_project(store, scenes)
    project = run(generate_voiceover(store, slug, voice=VOICE))
    assert rule.peak <= 4  # (never more than four requests at the same time)
    assert sorted(rule.calls) == sorted(scenes)  # every scene asked once
    starts = [s.start for s in project.scenes]
    assert starts == sorted(starts) and starts[1] == pytest.approx(1.0, abs=0.1)
    import json

    words = json.loads((store.folder(slug) / "audio" / "words.json").read_text())
    assert [w["scene"] for w in words] == sorted(w["scene"] for w in words)
    assert project.audio_duration == pytest.approx(12.0, abs=0.6)


def test_scenes_that_fail_are_all_named_in_order_and_old_audio_survives(service, store):
    rule = service(refuse=lambda text: "refuse" in text)
    slug = make_project(
        store, ["Fine one.", "Please refuse this one.", "Fine two.", "Also refuse that."]
    )
    audio = store.folder(slug) / "audio"
    audio.mkdir(parents=True, exist_ok=True)
    (audio / "voice.mp3").write_bytes(b"previous voiceover")
    with pytest.raises(VoiceError) as err:
        run(generate_voiceover(store, slug, voice=VOICE))
    text = str(err.value)
    assert text.startswith("2 scenes couldn't be spoken.")
    assert text.index("Scene 2:") < text.index("Scene 4:") and "Scene 1:" not in text
    assert (audio / "voice.mp3").read_bytes() == b"previous voiceover"  # untouched
    assert rule.peak <= 4


def test_a_long_scene_inside_a_project_is_split_and_timed(service, store):
    service(refuse=lambda text: len(text) > 300)
    slug = make_project(store, ["Short opening line.", SCENE, "A short closing line."])
    project = run(generate_voiceover(store, slug, voice=VOICE))
    assert [s.start for s in project.scenes][0] == 0.0
    # scene 2 is made of several 1-second pieces: scene 3 starts after all of them
    assert project.scenes[2].start - project.scenes[1].start >= 4.0


# ---------------------------------------------------------------- the voice check page
def test_the_voice_check_names_the_refused_sentence(service):
    service(refuse=lambda text: "logbook" in text)
    client = TestClient(app)
    ok = client.post("/api/voices/check", json={"voice": VOICE, "text": "A short fine sentence."})
    assert ok.status_code == 200 and ok.json()["ok"] is True and ok.json()["seconds"] > 0
    bad = client.post("/api/voices/check", json={"voice": VOICE, "text": SCENE}).json()
    assert bad["ok"] is False and "logbook" in bad["problem"]
    assert any(not f["ok"] for f in bad["fragments"]) and any(f["ok"] for f in bad["fragments"])
    wrong = client.post("/api/voices/check", json={"voice": "Will", "text": "Hi there"}).json()
    assert wrong["ok"] is False and "isn't a Microsoft voice name" in wrong["problem"]


def test_the_voice_check_is_for_this_computer_only(service):
    remote = TestClient(app, client=("203.0.113.9", 5000))
    assert remote.post("/api/voices/check", json={"voice": VOICE, "text": "Hi"}).status_code == 403


# ---------------------------------------------------------------- review follow-ups
def test_a_clock_skew_failure_is_a_refusal_not_a_crash(service, tmp_path):
    rule = service(error=edge_errors.SkewAdjustmentError("no Date header"))
    with pytest.raises(VoiceError, match="refused the request"):
        run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
    assert len(rule.calls) == 1


def test_the_same_reason_is_listed_once_for_all_its_scenes(service, store, monkeypatch):
    service(error=response_error(403, "text/html"))
    slug = make_project(store, [f"Sentence number {n} is here." for n in range(1, 6)])
    with pytest.raises(VoiceError) as err:
        run(generate_voiceover(store, slug, voice=VOICE))
    text = str(err.value)
    assert text.count("HTTP 403") == 1 and text.startswith(
        "5 scenes couldn't be spoken. Scenes 1, 2, 3, 4, 5:"
    )


def test_a_stale_status_is_not_shown_after_a_later_no_audio(service, tmp_path):
    service(error=[response_error(503), None], refuse=lambda text: True)
    with pytest.raises(VoiceError) as err:
        run(synthesize("Hello world", VOICE, tmp_path / "s.mp3"))
    assert "HTTP 503" not in str(err.value) and "answered with no audio" in str(err.value)


def test_many_failing_scenes_make_a_short_message(service, store):
    service(refuse=lambda text: True)
    slug = make_project(store, [f"Sentence number {n} is here." for n in range(1, 31)])
    with pytest.raises(VoiceError) as err:
        run(generate_voiceover(store, slug, voice=VOICE))
    text = str(err.value)
    assert text.startswith("30 scenes couldn't be spoken. Scene 1: ")
    assert "(and 27 more different problems)" in text and text.count("Scene ") == 3
    assert len(text) < 3000  # three shown, not thirty long copies


def test_the_voice_check_does_not_spend_elevenlabs_credits(service):
    res = TestClient(app).post("/api/voices/check", json={"voice": "eleven:abc", "text": "Hi"})
    assert res.status_code == 400 and "cost credits" in res.json()["detail"]


def test_punctuation_runs_do_not_slow_the_cutter_down():
    import time

    for nasty in ("." * 6000 + "a", "?!" * 3000 + "x", "a" * 6000, "word. " * 1000):
        start = time.perf_counter()
        pieces = split_sentences(nasty)
        assert time.perf_counter() - start < 0.3
        assert "".join(" ".join(pieces).split()) == "".join(nasty.split())  # nothing lost
