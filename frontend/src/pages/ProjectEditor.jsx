// One video, worked on in five steps. Each step is its own address
// (#/projects/<name>/voice, …/media, …), so Back and bookmarks work.
import { useEffect, useState } from "react";

import { api, formatTime } from "../api.js";
import AudioPanel from "../components/AudioPanel.jsx";
import CaptionsPanel from "../components/CaptionsPanel.jsx";
import MediaPanel from "../components/MediaPanel.jsx";
import RenderPanel from "../components/RenderPanel.jsx";
import ScenesTable from "../components/ScenesTable.jsx";
import VoicePanel from "../components/VoicePanel.jsx";
import InstructionsBox from "../components/InstructionsBox.jsx";
import { VersionsButton } from "../components/MaintenanceCards.jsx";
import { Button } from "../components/ui.jsx";
import TimelineEditor from "../timeline/TimelineEditor.jsx";
import { go, href } from "../router.js";

const STEPS = [
  { id: "voice", label: "Script & voice", done: (p) => !!p.audio },
  { id: "media", label: "Images & timing", done: (p) => p.scenes.some((s) => s.media) },
  { id: "captions", label: "Captions", done: (p) => p.captions.enabled },
  { id: "music", label: "Music & sounds", done: (p) => p.audio_clips.length > 0 },
  { id: "timeline", label: "Timeline", done: () => false },
  { id: "export", label: "Style & export", done: () => false },
];

export default function ProjectEditor({ slug, step = "voice" }) {
  const [project, setProject] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api(`/projects/${slug}`).then(setProject).catch((err) => setError(err.message));
  }, [slug]);

  const index = Math.max(0, STEPS.findIndex((s) => s.id === step));
  const current = STEPS[index];
  const goStep = (i) => go(`/projects/${slug}/${STEPS[i].id}`);

  if (error) {
    return (
      <div>
        <a href={href("/projects")} className="text-sm text-slate-400 hover:text-white">
          ← Projects
        </a>
        <p className="mt-4 text-red-400">{error}</p>
      </div>
    );
  }
  if (!project) return <p className="text-slate-500">Loading…</p>;

  return (
    <div>
      <a href={href("/projects")} className="text-sm text-slate-400 hover:text-white">
        ← Projects
      </a>
      <div className="mt-3 flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold sm:text-3xl">{project.title}</h1>
          <p className="mt-1 text-sm text-slate-500">
            {project.formats.join(" · ")} · {project.scenes.length} scenes
            {project.audio_duration ? ` · ${formatTime(project.audio_duration)}` : ""}
          </p>
        </div>
        <div className="flex gap-2">
          <VersionsButton slug={slug} onRestored={setProject} />
          <a href={href(`/publishing/${slug}`)} className="inline-flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs font-medium text-slate-200 hover:bg-white/[0.07]">Publish</a>
        </div>
      </div>

      {/* step bar */}
      <ol className="mt-6 grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
        {STEPS.map((s, i) => {
          const active = i === index;
          const done = s.done(project);
          return (
            <li key={s.id}>
              <a
                href={href(`/projects/${slug}/${s.id}`)}
                className={`flex items-center gap-2 rounded-xl border px-3 py-2.5 text-sm transition ${
                  active
                    ? "border-sky-500 bg-sky-500/10 text-white"
                    : "border-slate-800 bg-slate-900/60 text-slate-400 hover:border-slate-600 hover:text-slate-200"
                }`}
              >
                <span
                  className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                    done ? "bg-emerald-500 text-white" : active ? "bg-sky-500 text-white" : "bg-slate-800 text-slate-400"
                  }`}
                >
                  {done ? "✓" : i + 1}
                </span>
                <span className="truncate">{s.label}</span>
              </a>
            </li>
          );
        })}
      </ol>

      <div className="[&>section:first-child]:mt-6">
        {current.id === "voice" && (
          <>
            <InstructionsBox slug={project.slug} project={project} onChange={setProject} />
            <div className="mt-6" />
            <VoicePanel key={project.slug} project={project} onChange={setProject} />
          </>
        )}
        {current.id === "media" && (
          <>
            <MediaPanel project={project} onChange={setProject} />
            <ScenesTable project={project} onChange={setProject} />
          </>
        )}
        {current.id === "captions" && <CaptionsPanel project={project} onChange={setProject} />}
        {current.id === "music" && <AudioPanel key={`audio-${project.slug}`} project={project} onChange={setProject} />}
        {current.id === "timeline" && (
          <TimelineEditor
            key={project.slug}
            project={project}
            onProjectChange={setProject}
            nav={
              <nav className="flex gap-1">
                {STEPS.map((s, i) => (
                  <a
                    key={s.id}
                    href={href(`/projects/${slug}/${s.id}`)}
                    className={`whitespace-nowrap rounded-md px-2.5 py-1 text-xs transition ${s.id === current.id ? "bg-sky-500/20 text-sky-200" : "text-slate-400 hover:bg-slate-800 hover:text-white"}`}
                  >
                    {s.done(project) ? "✓ " : `${i + 1}. `}
                    {s.label}
                  </a>
                ))}
              </nav>
            }
          />
        )}
        {current.id === "export" && <RenderPanel key={`render-${project.slug}`} project={project} onChange={setProject} />}
      </div>

      <div className="mt-8 flex justify-between border-t border-slate-800 pt-6">
        <Button disabled={index === 0} onClick={() => goStep(index - 1)}>
          ← {index > 0 ? STEPS[index - 1].label : "Back"}
        </Button>
        {index < STEPS.length - 1 && (
          <Button variant="primary" onClick={() => goStep(index + 1)}>
            Next: {STEPS[index + 1].label} →
          </Button>
        )}
      </div>
    </div>
  );
}
