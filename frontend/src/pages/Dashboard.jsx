import { motion } from "motion/react";
import { useEffect, useState } from "react";

import { api } from "../api.js";
import NewProjectForm from "../components/NewProjectForm.jsx";
import ProjectCard from "../components/ProjectCard.jsx";
import { Badge, Card, Notice } from "../components/ui.jsx";
import CountUp from "../fx/CountUp.jsx";
import HeroTitle from "../fx/HeroTitle.jsx";
import Magnetic from "../fx/Magnetic.jsx";
import Marquee from "../fx/Marquee.jsx";
import Reveal from "../fx/Reveal.jsx";
import SpotlightCard from "../fx/SpotlightCard.jsx";
import Tilt from "../fx/Tilt.jsx";
import { href } from "../router.js";

const QUICK = [
  { to: "/script-writer", icon: "✎", title: "Script Writer", desc: "A topic in, a scored script with picture prompts out", color: "from-fuchsia-400 to-pink-600", glow: "rgba(217,70,239,0.18)" },
  { to: "/image-studio", icon: "▣", title: "Image Studio", desc: "One consistent look for every scene, Whisk or free AI", color: "from-violet-400 to-indigo-600", glow: "rgba(139,92,246,0.18)" },
  { to: "/autopilot", icon: "⟳", title: "Batch & Autopilot", desc: "Queue topics at night, wake up to finished videos", color: "from-sky-400 to-cyan-600", glow: "rgba(56,189,248,0.18)" },
  { to: "/voice-lab", icon: "◉", title: "Voice Lab", desc: "400+ voices, auto voice, cloning and voice design", color: "from-emerald-400 to-teal-600", glow: "rgba(52,211,153,0.16)" },
  { to: "/sounds", icon: "♫", title: "Sound Library", desc: "Free music beds and sound effects, ready to use", color: "from-amber-400 to-orange-600", glow: "rgba(251,191,36,0.16)" },
  { to: "/projects", icon: "▤", title: "All projects", desc: "Open, continue and render your videos", color: "from-blue-400 to-indigo-600", glow: "rgba(96,165,250,0.16)" },
  { to: "/settings", icon: "⚙", title: "Settings", desc: "API keys, house rules and Google Whisk", color: "from-slate-300 to-slate-500", glow: "rgba(148,163,184,0.14)" },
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
            <Badge tone="sky">✦ AI video studio</Badge>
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
          ["Scenes made", scenes, "from-fuchsia-300 to-pink-500"],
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
          <Reveal key={q.to} delay={(i % 4) * 0.07}>
            <Tilt>
              <SpotlightCard as="a" href={href(q.to)} color={q.glow} className="group block h-full rounded-2xl border border-white/[0.08] bg-slate-900/55 p-5 transition-colors hover:border-white/20">
                <span className={`flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br ${q.color} text-lg text-white shadow-lg transition-transform duration-300 group-hover:scale-110 group-hover:rotate-6`}>{q.icon}</span>
                <div className="mt-4 flex items-center justify-between font-semibold">
                  {q.title}
                  <span className="translate-x-0 text-slate-600 transition-all duration-300 group-hover:translate-x-1 group-hover:text-sky-300">→</span>
                </div>
                <p className="mt-1 text-sm text-slate-400">{q.desc}</p>
              </SpotlightCard>
            </Tilt>
          </Reveal>
        ))}
        <Reveal delay={0.2}>
          <Magnetic className="h-full">
            <a href={href("/autopilot")} className="btn-shine flex h-full min-h-32 flex-col items-start justify-center gap-1 rounded-2xl bg-gradient-to-br from-sky-500 via-indigo-500 to-fuchsia-500 p-5 text-white shadow-xl shadow-indigo-900/40">
              <span className="text-xs font-semibold uppercase tracking-widest text-white/70">Try it tonight</span>
              <span className="text-lg font-bold leading-tight">Queue 10 videos and go to sleep</span>
              <span className="text-sm text-white/80">Open Batch & Autopilot →</span>
            </a>
          </Magnetic>
        </Reveal>
      </div>
    </div>
  );
}
