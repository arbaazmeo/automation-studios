import { ArrowUpRight, AudioLines, Clapperboard, Music2, PenLine, Settings as SettingsIcon, Sparkles, Workflow } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useState } from "react";

import { api } from "../api.js";
import NewProjectForm from "../components/NewProjectForm.jsx";
import ProjectCard from "../components/ProjectCard.jsx";
import { Badge, Card, Notice } from "../components/ui.jsx";
import CountUp from "../fx/CountUp.jsx";
import HeroTitle from "../fx/HeroTitle.jsx";
import Marquee from "../fx/Marquee.jsx";
import Reveal from "../fx/Reveal.jsx";
import SpotlightCard from "../fx/SpotlightCard.jsx";
import { href } from "../router.js";

const QUICK = [
  { to: "/script-writer", icon: PenLine, title: "Script Writer", desc: "A topic in, a scored script with picture prompts out", color: "from-teal-300 to-teal-500", glow: "rgba(45,212,191,0.14)" },
  { to: "/image-studio", icon: Sparkles, title: "Image Studio", desc: "One consistent look for every scene, Whisk or free AI", color: "from-sky-300 to-sky-500", glow: "rgba(56,189,248,0.16)" },
  { to: "/autopilot", icon: Workflow, title: "Batch & Autopilot", desc: "Queue topics at night, wake up to finished videos", color: "from-blue-300 to-blue-500", glow: "rgba(96,165,250,0.15)" },
  { to: "/voice-lab", icon: AudioLines, title: "Voice Lab", desc: "400+ voices, auto voice, cloning and voice design", color: "from-emerald-300 to-emerald-500", glow: "rgba(52,211,153,0.14)" },
  { to: "/sounds", icon: Music2, title: "Sound Library", desc: "Free music beds and sound effects, ready to use", color: "from-amber-300 to-amber-500", glow: "rgba(251,191,36,0.13)" },
  { to: "/projects", icon: Clapperboard, title: "All projects", desc: "Open, continue and render your videos", color: "from-slate-200 to-slate-400", glow: "rgba(148,163,184,0.12)" },
  { to: "/settings", icon: SettingsIcon, title: "Settings", desc: "API keys, house rules and Google Whisk", color: "from-slate-200 to-slate-400", glow: "rgba(148,163,184,0.12)" },
];

const FEATURES = ["Script Writer", "Voices in 140+ languages", "Image Studio", "Google Whisk", "Auto captions", "60 video effects", "Real stickers", "Batch & Autopilot", "GPU export", "Free mode", "Cover editor", "Timeline editor"];

function Stat({ label, value, tone }) {
  return (
    <SpotlightCard className="rounded-2xl border border-white/[0.08] bg-slate-900/55 p-5">
      <div className={`bg-gradient-to-br ${tone} bg-clip-text text-3xl font-bold tracking-tight text-transparent`}>
        <CountUp value={value} />
      </div>
      <div className="mt-1 text-xs uppercase tracking-wider text-slate-500">{label}</div>
    </SpotlightCard>
  );
}

export default function Dashboard({ health }) {
  const [projects, setProjects] = useState(null);

  useEffect(() => {
    api("/projects").then(setProjects).catch(() => setProjects([]));
  }, []);

  const recent = [...(projects ?? [])].sort((a, b) => b.updated_at.localeCompare(a.updated_at)).slice(0, 4);
  const keys = health?.keys ?? {};
  const scenes = projects ? projects.reduce((n, p) => n + p.scenes.length, 0) : "–";

  return (
    <div>
      {/* hero */}
      <div className="border-beam relative overflow-hidden rounded-3xl p-6 sm:p-12">
        <motion.div aria-hidden animate={{ y: [0, -18, 0], rotate: [0, 6, 0] }} transition={{ duration: 9, repeat: Infinity, ease: "easeInOut" }} className="pointer-events-none absolute -right-16 -top-16 h-72 w-72 rounded-full bg-gradient-to-br from-fuchsia-500/30 to-indigo-500/10 blur-3xl" />
        <motion.div aria-hidden animate={{ y: [0, 20, 0] }} transition={{ duration: 11, repeat: Infinity, ease: "easeInOut" }} className="pointer-events-none absolute -bottom-24 left-1/3 h-72 w-72 rounded-full bg-sky-500/20 blur-3xl" />
        <div className="relative">
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 }}>
            <Badge tone="sky">AI video studio</Badge>
          </motion.div>
          <h1 className="mt-4 max-w-3xl text-4xl font-bold leading-[1.1] tracking-tight sm:text-6xl">
            <HeroTitle>From idea to finished video,</HeroTitle> <span className="text-shimmer">in one place</span>
          </h1>
          <motion.p initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.5, duration: 0.6 }} className="mt-4 max-w-2xl text-lg text-slate-400">
            Script, voice, images, captions, music and render: start a new video below, or queue a whole batch for tonight.
          </motion.p>
          <motion.div initial={{ opacity: 0, y: 14 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.7, duration: 0.6 }} className="mt-8">
            <NewProjectForm />
          </motion.div>
        </div>
      </div>

      <Reveal className="mt-6">
        <Marquee items={FEATURES} />
      </Reveal>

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
        {[
          ["Projects", projects?.length ?? "–", "from-sky-300 to-sky-500"],
          ["Scenes made", scenes, "from-teal-200 to-teal-400"],
          ["With voiceover", projects ? projects.filter((p) => p.audio).length : "–", "from-emerald-300 to-teal-500"],
          ["Encoding", health?.encoder === "qsv" ? "Intel QSV" : health?.encoder === "nvenc" ? "NVIDIA" : health?.encoder ? "CPU" : "–", "from-amber-300 to-orange-500"],
        ].map(([label, value, tone], i) => (
          <Reveal key={label} delay={i * 0.07}>
            <Stat label={label} value={value} tone={tone} />
          </Reveal>
        ))}
      </div>

      <div className="mt-10 grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Reveal className="mb-3 flex items-center justify-between">
            <h2 className="text-lg font-semibold">Recent projects</h2>
            <a href={href("/projects")} className="text-sm text-sky-400 hover:underline">
              See all →
            </a>
          </Reveal>
          {projects && !projects.length && (
            <p className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-500">No videos yet. Type a title above to make your first one.</p>
          )}
          <div className="grid gap-4 sm:grid-cols-2">
            {recent.map((p, i) => (
              <Reveal key={p.slug} delay={i * 0.08}>
                <ProjectCard project={p} />
              </Reveal>
            ))}
          </div>
        </div>

        <Reveal className="space-y-6" delay={0.1}>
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
        </Reveal>
      </div>

      <Reveal className="mb-4 mt-12">
        <h2 className="text-lg font-semibold">Tools</h2>
      </Reveal>
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {QUICK.map((q, i) => (
          <Reveal key={q.to} delay={(i % 4) * 0.06}>
            <SpotlightCard as="a" href={href(q.to)} color={q.glow} className="group block h-full rounded-2xl border border-white/[0.08] bg-slate-900/60 p-5 transition-[transform,border-color] duration-200 hover:-translate-y-0.5 hover:border-white/20">
              <span className={`flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br ${q.color} text-slate-950 shadow-lg`}>
                <q.icon strokeWidth={1.9} className="h-5 w-5" />
              </span>
              <div className="mt-4 flex items-center justify-between font-semibold tracking-tight">
                {q.title}
                <ArrowUpRight strokeWidth={1.75} className="h-4 w-4 text-slate-600 transition-all duration-200 group-hover:-translate-y-0.5 group-hover:translate-x-0.5 group-hover:text-sky-300" />
              </div>
              <p className="mt-1 text-sm leading-relaxed text-slate-400">{q.desc}</p>
            </SpotlightCard>
          </Reveal>
        ))}
        <Reveal delay={0.2}>
          <a href={href("/autopilot")} className="btn-shine group flex h-full min-h-32 flex-col items-start justify-center gap-1 rounded-2xl bg-gradient-to-br from-sky-400 to-blue-600 p-5 text-slate-950 shadow-[0_20px_50px_-20px_rgba(56,189,248,0.7)] transition-transform duration-200 hover:-translate-y-0.5">
            <span className="text-xs font-semibold uppercase tracking-widest text-slate-950/70">Try it tonight</span>
            <span className="text-lg font-semibold leading-tight tracking-tight">Queue 10 videos and go to sleep</span>
            <span className="inline-flex items-center gap-1 text-sm font-medium">Open Batch &amp; Autopilot <ArrowUpRight strokeWidth={2} className="h-4 w-4" /></span>
          </a>
        </Reveal>
      </div>
    </div>
  );
}
