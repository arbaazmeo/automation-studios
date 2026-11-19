"""A finished AI script becomes a project (used by the Script Writer and the Autopilot)."""

import json

from studio.models import AspectRatio, Project
from studio.projects import ProjectStore
from studio.script_writer import ScriptDraft
from studio.voiceover import set_script


def draft_to_project(
    store: ProjectStore,
    draft: ScriptDraft,
    formats: list[AspectRatio],
    slug: str | None = None,
    instructions: str | None = None,
) -> Project:
    """One scene per script scene, each with its narration and picture prompt; the
    title, description and tags are kept for publishing and the thumbnail text goes on
    the cover. Raises ValueError for a script that can't be split into scenes."""
    project = (
        store.load(slug)
        if slug
        else store.create(draft.title[:200] or "AI script", formats, instructions)
    )
    slug = project.slug
    project = set_script(store, slug, "\n\n".join(s.narration.strip() for s in draft.scenes))
    for scene, written in zip(project.scenes, draft.scenes, strict=False):
        scene.image_prompt = written.image_prompt
    if not project.cover.text and draft.thumbnail_text:
        project.cover.text = draft.thumbnail_text.upper()
    store.save(project)
    meta = store.folder(slug) / "meta"
    meta.mkdir(exist_ok=True)
    publish = {
        "title": draft.title, "description": draft.description, "tags": draft.tags,
        "thumbnail_text": draft.thumbnail_text, "hook": draft.hook,
        "viral_score": draft.score.total,
    }  # fmt: skip
    (meta / "publish.json").write_text(json.dumps(publish, indent=1, ensure_ascii=False), "utf-8")
    return project
