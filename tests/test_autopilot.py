"""Phase 13: the Batch & Autopilot queue, with fake AI, voice, picture and music services."""

import subprocess
import time

import pytest
from fastapi.testclient import TestClient

from studio import autopilot, image_studio, script_writer
from studio.api.main import app
from studio.api.projects import get_store
from studio.autopilot import BatchRequest, JobIn, JobOptions
from studio.autopilot import ensure_worker as real_worker
from studio.config import settings
from studio.effects import TEMPLATES
from studio.music_library import LibraryError, Track
from studio.projects import ProjectStore
from studio.script_writer import ScriptDraft, ScriptError
from studio.voiceover import generate_voiceover as real_voiceover
from tests.conftest import fake_synthesize, make_silence


def tiny_png() -> bytes:
    return subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=red:s=32x18", "-frames:v", "1",
         "-f", "image2pipe", "-vcodec", "png", "-"],
        capture_output=True, check=True,
    ).stdout  # fmt: skip


def a_draft(title="The Snack Rome Loved") -> ScriptDraft:
    scenes = [
        {"narration": "Romans ate mice. On purpose.", "image_prompt": "Roman feast", "seconds": 3},
        {"narration": "They fattened them in jars.", "image_prompt": "Clay jar", "seconds": 3},
        {"narration": "Rich hosts showed them off.", "image_prompt": "A party", "seconds": 3},
    ]
    return ScriptDraft.model_validate({
        "title": title, "hook": "Romans ate mice.", "scenes": scenes, "tags": ["rome"],
        "description": "Dormice.", "thumbnail_text": "Mice for dinner?",
        "score": {"verdict": "ok", "breakdown": [], "improvements": []},
    })  # fmt: skip


class Env:
    """Everything the steps call, faked, with counters."""

    def __init__(self):
        self.written = 0
        self.spoken = 0
        self.drawn: list[int] = []
        self.fail_scenes: set[int] = set()
        self.rendered: list = []
        self.music_error: str | None = None


@pytest.fixture
def env(tmp_path, monkeypatch):
    e = Env()
    monkeypatch.setattr(settings, "queue_db", tmp_path / "queue.db")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    monkeypatch.setattr(settings, "library_dir", tmp_path / "library")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(autopilot, "ensure_worker", lambda: None)
    monkeypatch.setattr(autopilot, "sleep", lambda seconds: None)
    monkeypatch.setattr(image_studio, "sleep", lambda seconds: None)

    class Writer:
        name = "Fake"

    monkeypatch.setattr(script_writer, "providers", lambda: [Writer()])

    def write(request):
        e.written += 1
        return a_draft(), "Fake"

    monkeypatch.setattr(script_writer, "write_script", write)

    async def voice(store, slug, voice=None):
        e.spoken += 1
        return await real_voiceover(store, slug, voice=voice, synth=fake_synthesize)

    async def no_voices(folder):
        return []

    monkeypatch.setattr(autopilot, "generate_voiceover", voice)
    monkeypatch.setattr(autopilot, "all_voices", no_voices)

    def draw(parts, aspect, needs_picture_input=False):
        scene = len(e.drawn) + 1
        e.drawn.append(scene)
        text = " ".join(p.get("text", "") for p in parts)
        if any(f"Scene: {name}" in text for name in ("Clay jar",)) and 2 in e.fail_scenes:
            raise image_studio.ImageError("the picture service is busy")
        return tiny_png(), "image/png"

    monkeypatch.setattr(image_studio, "draw", draw)
    monkeypatch.setattr(
        image_studio,
        "match_prompts",
        lambda *a: (_ for _ in ()).throw(image_studio.ImageError("x")),
    )

    def search(words, kind="music", size=20):
        if e.music_error:
            raise LibraryError(e.music_error)
        credit = '"Calm Piano" by Ann, CC BY 4.0'
        return [Track(id="1", title="Calm Piano", creator="Ann", license="by", duration=60,
                      url="https://x/y.mp3", page=None, credit=credit)]  # fmt: skip

    def download(url, folder, name):
        path = folder / "calm-piano.mp3"
        make_silence(path, 5)
        return path

    monkeypatch.setattr(autopilot, "search", search)
    monkeypatch.setattr(autopilot, "download", download)

    def render(project, folder, aspect, quality="final", on_progress=None, output=None, **kw):
        e.rendered.append((project.slug, aspect, output))
        path = output or folder / "renders" / f"video_{aspect.replace(':', 'x')}.mp4"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"video")
        on_progress and on_progress(1, 1)
        return path

    monkeypatch.setattr(autopilot, "render_project", render)
    e.store = ProjectStore(tmp_path / "projects")
    return e


def queue(*items, **options):
    options.setdefault("review", [])  # (the real default pauses for your OK on the pictures)
    request = BatchRequest(items=list(items), options=JobOptions(**options))
    return [j.id for j in autopilot.add_batch(request)]


def test_a_topic_becomes_a_finished_video(env):
    theme = TEMPLATES[0]
    (job_id,) = queue(JobIn(topic="why romans ate mice"), template=theme.name, music="calm piano")
    assert autopilot.run_pending(env.store) == 1
    job = autopilot.get(job_id)
    assert job.state == "done" and job.steps_done == list(autopilot.STEPS) and not job.error
    assert job.title == "The Snack Rome Loved" and job.outputs and job.warnings == []
    project = env.store.load(job.slug)
    assert project.audio and project.audio_duration > 3  # the voiceover
    assert all(s.media for s in project.scenes)  # a picture on every scene
    assert project.captions.enabled and (env.store.folder(job.slug) / "captions").is_dir()
    assert project.style_preset == theme.name and project.scenes[1].transition == theme.transition
    assert [c.name for c in project.audio_clips] == ["Calm Piano"]
    assert "CC BY" in project.audio_clips[0].credit
    assert (env.store.folder(job.slug) / "meta" / "publish.json").is_file()
    assert env.written == 1 and env.spoken == 1 and len(env.drawn) == 3
    assert env.rendered[0][1] == "9:16"


def test_a_ready_script_needs_no_ai_writer(env):
    queue(JobIn(title="My own video", script="First scene.\n\nSecond scene here."))
    autopilot.run_pending(env.store)
    job = autopilot.jobs()[0]
    assert job.state == "done" and job.kind == "script" and env.written == 0
    assert env.store.load(job.slug).title == "My own video"
    assert len(env.store.load(job.slug).scenes) == 2


def test_checkpoints_pause_for_your_ok_and_the_queue_moves_on(env):
    first, second = queue(
        JobIn(topic="first video"), JobIn(topic="second video"), review=["script", "pictures"]
    )
    autopilot.run_pending(env.store)
    one, two = autopilot.get(first), autopilot.get(second)
    # both are waiting after their script; the second wasn't held up by the first
    assert (one.state, one.step, one.steps_done) == ("waiting", "script", ["script"])
    assert two.state == "waiting" and env.spoken == 0
    with pytest.raises(ValueError):
        autopilot.approve(first) and autopilot.approve(first)  # (the second call isn't waiting)
    autopilot.run_pending(env.store)
    assert autopilot.get(first).step == "pictures" and autopilot.get(first).state == "waiting"
    assert env.spoken == 1 and len(env.drawn) == 3
    autopilot.approve(first)
    autopilot.run_pending(env.store)
    assert autopilot.get(first).state == "done" and autopilot.get(second).state == "waiting"


def test_a_failed_step_is_retried_without_redoing_the_earlier_ones(env):
    env.fail_scenes = {2}
    (job_id,) = queue(JobIn(topic="something to fail"))
    autopilot.run_pending(env.store)
    job = autopilot.get(job_id)
    assert job.state == "error" and job.steps_done == ["script", "voice"]
    assert job.step == "pictures" and "scene 2" in job.error and "Retry" in job.error
    assert len(env.store.load(job.slug).scenes) == 3
    assert sum(1 for s in env.store.load(job.slug).scenes if s.media) == 2  # the others worked

    env.fail_scenes = set()
    autopilot.retry(job_id)
    autopilot.run_pending(env.store)
    job = autopilot.get(job_id)
    assert job.state == "done" and env.written == 1 and env.spoken == 1  # not repeated
    assert all(s.media for s in env.store.load(job.slug).scenes)


def test_the_writer_failing_is_shown(env, monkeypatch):
    def broken(request):
        raise ScriptError("Groq: busy")

    monkeypatch.setattr(script_writer, "write_script", broken)
    (job_id,) = queue(JobIn(topic="no luck today"))
    autopilot.run_pending(env.store)
    job = autopilot.get(job_id)
    assert job.state == "error" and "Groq: busy" in job.error and job.slug is None


def test_stopping_and_removing(env, monkeypatch):
    waiting, running, plain = queue(JobIn(topic="one"), JobIn(topic="two"), JobIn(topic="three"))
    assert autopilot.cancel(waiting).state == "cancelled"  # never started

    real_draw = image_studio.draw

    def draw_and_stop(parts, aspect, needs_picture_input=False):
        autopilot.cancel(running)  # the user presses Stop while a picture is being made
        return real_draw(parts, aspect, needs_picture_input)

    monkeypatch.setattr(image_studio, "draw", draw_and_stop)
    autopilot.run_pending(env.store)
    assert autopilot.get(running).state == "cancelled"
    assert autopilot.get(plain).state == "done"  # the next video was still made
    with pytest.raises(ValueError):
        autopilot.retry(plain)
    monkeypatch.setattr(image_studio, "draw", real_draw)
    autopilot.retry(running)
    autopilot.run_pending(env.store)
    assert autopilot.get(running).state == "done"
    (later,) = queue(JobIn(topic="four"))
    assert autopilot.clear_finished() == 3  # done and stopped ones; the waiting one stays
    assert [j.id for j in autopilot.jobs()] == [later]
    autopilot.remove(later)
    assert autopilot.jobs() == []


def test_jobs_survive_a_restart(env):
    (job_id,) = queue(JobIn(topic="long night"))
    autopilot._set(job_id, state="running", step="voice", steps_done=["script"])  # a crash
    autopilot.recover()
    job = autopilot.get(job_id)
    assert job.state == "queued" and job.steps_done == ["script"]


def test_no_music_is_a_warning_not_a_failure(env):
    env.music_error = "the library is offline"
    (job_id,) = queue(JobIn(topic="quiet video"), music="calm piano")
    autopilot.run_pending(env.store)
    job = autopilot.get(job_id)
    assert job.state == "done" and "offline" in job.warnings[0]
    assert env.store.load(job.slug).audio_clips == []


def test_videos_go_to_the_chosen_folder_and_never_overwrite(env, tmp_path):
    out = tmp_path / "Exports"
    queue(JobIn(topic="one video"), JobIn(topic="again"), export_folder=str(out))
    autopilot.run_pending(env.store)
    names = sorted(p.name for p in out.iterdir())
    assert names == ["The Snack Rome Loved (2).mp4", "The Snack Rome Loved.mp4"]
    assert all(
        autopilot.get(j.id).outputs[0].startswith(str(out.resolve())) for j in autopilot.jobs()
    )


def test_two_formats_make_two_videos(env, tmp_path):
    out = tmp_path / "Exports"
    (job_id,) = queue(JobIn(topic="both"), formats=["9:16", "16:9"], export_folder=str(out))
    autopilot.run_pending(env.store)
    assert sorted(p.name for p in out.iterdir()) == [
        "The Snack Rome Loved 16x9.mp4", "The Snack Rome Loved 9x16.mp4",
    ]  # fmt: skip
    assert len(autopilot.get(job_id).outputs) == 2


def test_queue_api(env, tmp_path):
    app.dependency_overrides[get_store] = lambda: env.store
    http = TestClient(app)
    try:
        url = "/api/queue"
        assert http.get(url).json() == {"jobs": [], "writers": ["Fake"]}
        batch = {"items": [{"topic": "why romans ate mice"}, {"script": "Hello.\n\nWorld."}],
                 "options": {"formats": ["9:16"], "review": ["script"]}}  # fmt: skip
        made = http.post(f"{url}/batch", json=batch)
        assert made.status_code == 201
        first, second = made.json()
        assert (first["kind"], second["kind"]) == ("topic", "script")
        assert second["title"] == "Hello." and [s["status"] for s in first["steps"]] == ["todo"] * 6

        autopilot.run_pending(env.store)
        listed = http.get(url).json()["jobs"]
        assert [j["state"] for j in listed] == ["waiting", "waiting"]
        assert listed[0]["steps"][0]["status"] == "done" and 0 < listed[0]["progress"] < 1
        assert "script" not in listed[0]  # (the text isn't sent with every refresh)
        assert http.post(f"{url}/{first['id']}/retry").status_code == 400  # not failed
        assert http.post(f"{url}/{first['id']}/approve").json()["state"] == "queued"
        assert http.post(f"{url}/999/approve").status_code == 404
        autopilot.run_pending(env.store)
        assert http.post(f"{url}/{first['id']}/approve").status_code == 400  # nothing to approve
        assert http.post(f"{url}/{second['id']}/cancel").json()["state"] == "cancelled"
        third = http.post(f"{url}/batch", json={"items": [{"script": "Another one."}]}).json()[0]
        assert [j["id"] for j in http.post(f"{url}/clear-finished").json()["jobs"]] == [third["id"]]
        assert http.delete(f"{url}/{third['id']}").json()["jobs"] == []
        assert http.delete(f"{url}/{third['id']}").status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_the_api_refuses_what_cannot_work(env, monkeypatch, tmp_path):
    http = TestClient(app)
    post = lambda **body: http.post("/api/queue/batch", json=body)  # noqa: E731
    assert post(items=[]).status_code == 422
    assert "topic" in post(items=[{"topic": "ab"}]).json()["detail"]
    bad = post(items=[{"topic": "fine topic"}], options={"template": "nope"})
    assert "Unknown theme" in bad.json()["detail"]
    monkeypatch.setattr(script_writer, "providers", lambda: [])
    assert "Groq" in post(items=[{"topic": "fine topic"}]).json()["detail"]
    ok = post(items=[{"script": "A script I wrote."}])  # no AI needed
    assert ok.status_code == 201
    assert autopilot.jobs()[0].kind == "script"


def test_the_background_worker_makes_the_videos(env, monkeypatch):
    monkeypatch.setattr(autopilot, "ensure_worker", real_worker)
    monkeypatch.setattr(autopilot, "default_store", lambda: env.store)
    try:
        (job_id,) = queue(JobIn(topic="made in the background"))
        for _ in range(200):
            if autopilot.get(job_id).state == "done":
                break
            time.sleep(0.1)
        assert autopilot.get(job_id).state == "done"
    finally:
        autopilot.stop_worker()


def test_safety_and_your_instructions_reach_the_script_and_the_pictures(env, monkeypatch, tmp_path):
    from studio import rules

    rules.save_house_rules(rules.HouseRules(instructions="Old Rome, 60 AD.", blocked=["gladiator"]))
    seen = {}

    def write(request):
        seen["notes"] = request.notes
        return a_draft(), "Fake"

    monkeypatch.setattr(script_writer, "write_script", write)
    prompts = []
    real_draw = image_studio.draw

    def draw(parts, aspect, needs_picture_input=False):
        prompts.append(" ".join(p.get("text", "") for p in parts))
        return real_draw(parts, aspect, needs_picture_input)

    monkeypatch.setattr(image_studio, "draw", draw)
    (first,) = queue(JobIn(topic="a topic"), instructions="Same hero in every picture.")
    (second,) = queue(JobIn(topic="another"))  # no instructions given: the house rules
    autopilot.run_pending(env.store)
    one, two = autopilot.get(first), autopilot.get(second)
    assert env.store.load(one.slug).instructions == "Same hero in every picture."
    assert env.store.load(two.slug).instructions == "Old Rome, 60 AD."
    assert "Old Rome, 60 AD." in seen["notes"]  # the writer was told (the second video)
    assert any("Same hero in every picture." in p and "no nudity" in p for p in prompts)


def test_by_default_a_video_stops_for_your_ok_on_the_pictures(env):
    (job_id,) = [j.id for j in autopilot.add_batch(BatchRequest(items=[JobIn(topic="a topic")]))]
    autopilot.run_pending(env.store)
    job = autopilot.get(job_id)
    assert (job.state, job.step) == ("waiting", "pictures")
