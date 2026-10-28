import { useEffect, useState } from "react";

import { api } from "../api.js";
import NewProjectForm from "../components/NewProjectForm.jsx";
import ProjectCard from "../components/ProjectCard.jsx";
import { Badge, Card, Notice } from "../components/ui.jsx";
import { href } from "../router.js";

const QUICK = [
  { to: "/voice-lab", icon: "◉", title: "Voice Lab", desc: "400+ voices, auto voice, cloning and voice design", color: "from-emerald-400 to-teal-600" },
  { to: "/sounds", icon: "♫", title: "Sound Library", desc: "Free music beds and sound effects, ready to use", color: "from-amber-400 to-orange-600" },
  { to: "/projects", icon: "▤", title: "All projects", desc: "Open, continue and render your videos", color: "from-sky-400 to-indigo-600" },
  { to: "/settings", icon: "⚙", title: "Settings", desc: "API keys and how the app runs on this computer", color: "from-slate-400 to-slate-600" },
];

function Stat({ label, value }) {
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
      <div className="text-2xl font-bold">{value}</div>
      <div className="text-xs text-slate-500">{label}</div>
    </div>
  );
}

export default function Dashboard({ health }) {
  const [projects, setProjects] = useState(null);

  useEffect(() => {
    api("/projects").then(setProjects).catch(() => setProjects([]));
  }, []);

  const recent = [...(projects ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, 4);
  const keys = health?.keys ?? {};

  return (
    <div>
      <div className="relative overflow-hidden rounded-3xl border border-slate-800 bg-gradient-to-br from-slate-900 via-slate-900 to-indigo-950 p-6 sm:p-10">
        <div className="pointer-events-none absolute -right-20 -top-20 h-72 w-72 rounded-full bg-fuchsia-600/20 blur-3xl" />
        <div className="pointer-events-none absolute -bottom-24 left-1/3 h-72 w-72 rounded-full bg-sky-500/20 blur-3xl" />
        <div className="relative">
          <Badge tone="sky">AI video studio</Badge>
          <h1 className="mt-3 text-3xl font-bold sm:text-4xl">
            From idea to finished video,{" "}
            <span className="bg-gradient-to-r from-sky-400 to-fuchsia-400 bg-clip-text text-transparent">in one place</span>
          </h1>
          <p className="mt-2 max-w-2xl text-slate-400">
            Script, voice, images, captions, music and render: start a new video below.
          </p>
          <div className="mt-6">
            <NewProjectForm />
          </div>
        </div>
      </div>

      {health?.warnings?.length > 0 && (
        <div className="mt-6 space-y-2">
          {health.warnings.map((w) => (
            <Notice key={w} tone="warn">
              ⚠ {w}
            </Notice>
          ))}
        </div>
      )}

      <div className="mt-6 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Projects" value={projects?.length ?? "–"} />
        <Stat label="Scenes made" value={projects ? projects.reduce((n, p) => n + p.scenes.length, 0) : "–"} />
        <Stat label="With voiceover" value={projects ? projects.filter((p) => p.audio).length : "–"} />
        <Stat label="Encoding" value={health?.encoder === "qsv" ? "Intel QSV" : health?.encoder ? "CPU" : "–"} />
      </div>

      <div className="mt-8 grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">Recent projects</h2>
            <a href={href("/projects")} className="text-sm text-sky-400 hover:underline">
              See all →
            </a>
          </div>
          {projects && !projects.length && (
            <p className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-500">
              No videos yet. Type a title above to make your first one.
            </p>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            {recent.map((p) => (
              <ProjectCard key={p.slug} project={p} />
            ))}
          </div>
        </div>

        <div className="space-y-6">
          <Card title="System">
            <div className="flex flex-wrap gap-2">
              <Badge tone={health?.ffmpeg ? "green" : "amber"}>{health?.ffmpeg ? "✓" : "○"} FFmpeg</Badge>
              {[
                ["anthropic", "Claude"],
                ["gemini", "Gemini"],
                ["groq", "Groq"],
                ["elevenlabs", "ElevenLabs"],
                ["youtube", "YouTube"],
              ].map(([k, label]) => (
                <Badge key={k} tone={keys[k] ? "green" : "slate"}>
                  {keys[k] ? "✓" : "○"} {label}
                </Badge>
              ))}
            </div>
            <a href={href("/settings")} className="mt-3 inline-block text-sm text-sky-400 hover:underline">
              Manage API keys →
            </a>
          </Card>
        </div>
      </div>

      <h2 className="mb-3 mt-10 font-semibold">Tools</h2>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {QUICK.map((q) => (
          <a key={q.to} href={href(q.to)} className="group rounded-2xl border border-slate-800 bg-slate-900/60 p-5 transition hover:-translate-y-0.5 hover:border-slate-600">
            <span className={`flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br ${q.color} text-lg text-white`}>{q.icon}</span>
            <div className="mt-3 font-semibold">{q.title}</div>
            <p className="mt-1 text-sm text-slate-400">{q.desc}</p>
          </a>
        ))}
      </div>
    </div>
  );
}
