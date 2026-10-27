import { useEffect, useState } from "react";

import ProjectDetail from "./components/ProjectDetail.jsx";
import ProjectsPanel from "./components/ProjectsPanel.jsx";

// Phases finished so far (see ROADMAP.md)
const READY_PHASE = 5;

// The tools from ROADMAP.md. Each one gets its own page as we build it.
const TOOLS = [
  { name: "Sync Images to Voiceover", desc: "Voiceover + timestamped images → finished video with transitions and camera motion.", phase: 3, color: "from-pink-500 to-fuchsia-600" },
  { name: "AI Script Writer", desc: "Topic or competitor video → original script split into timed scenes.", phase: 6, color: "from-violet-500 to-indigo-600" },
  { name: "Visual Prompt Generator", desc: "Reference images → reusable art style. Script → timestamped image prompts.", phase: 7, color: "from-amber-400 to-orange-600" },
  { name: "Bulk Image Generator", desc: "Generate every scene image in one consistent style and character.", phase: 7, color: "from-sky-400 to-blue-600" },
  { name: "Auto Captions", desc: "Word-by-word animated captions, karaoke styles, Urdu support.", phase: 5, color: "from-cyan-400 to-teal-600" },
  { name: "Voice Studio", desc: "Natural AI voiceovers with word timings, English and Urdu.", phase: 2, color: "from-emerald-400 to-green-600" },
  { name: "Batch & Autopilot", desc: "Queue many topics or scripts and render them overnight.", phase: 8, color: "from-rose-400 to-red-600" },
  { name: "Competitor Intelligence", desc: "Track channels, find outlier videos, turn them into topic ideas.", phase: 10, color: "from-lime-400 to-green-700" },
];

function StatusPill({ health, error }) {
  if (error) {
    return <span className="rounded-full bg-red-500/15 px-3 py-1 text-sm text-red-300">Backend offline ❌</span>;
  }
  if (!health) {
    return <span className="rounded-full bg-slate-500/15 px-3 py-1 text-sm text-slate-300">Connecting…</span>;
  }
  return <span className="rounded-full bg-emerald-500/15 px-3 py-1 text-sm text-emerald-300">Backend connected ✅</span>;
}

function KeyBadge({ label, ok }) {
  return (
    <span className={`rounded-md px-2 py-0.5 text-xs ${ok ? "bg-emerald-500/15 text-emerald-300" : "bg-slate-700/50 text-slate-400"}`}>
      {ok ? "✓" : "○"} {label}
    </span>
  );
}

export default function App() {
  const [health, setHealth] = useState(null);
  const [error, setError] = useState(false);
  const [openSlug, setOpenSlug] = useState(null); // which project is open, if any

  // Ask the Python server how it's doing, once when the page opens
  useEffect(() => {
    fetch("/api/health")
      .then((res) => res.json())
      .then(setHealth)
      .catch(() => setError(true));
  }, []);

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 px-6 py-4">
        <div className="text-lg font-bold">
          Automation <span className="text-sky-400">Studios</span>
          {health && <span className="ml-2 text-xs font-normal text-slate-500">v{health.version}</span>}
        </div>
        <StatusPill health={health} error={error} />
      </header>

      <main className="mx-auto max-w-6xl px-6 py-10">
        {openSlug ? (
          <ProjectDetail slug={openSlug} onBack={() => setOpenSlug(null)} />
        ) : (
          <>
            <h1 className="text-3xl font-bold sm:text-4xl">
              AI Video <span className="bg-gradient-to-r from-sky-400 to-fuchsia-400 bg-clip-text text-transparent">Automation</span>
            </h1>
            <p className="mt-2 text-slate-400">From idea to finished video: script, voice, images, edit, captions.</p>

            {health?.warnings?.map((warning) => (
              <p
                key={warning}
                className="mt-4 rounded-lg border border-amber-500/40 bg-amber-500/10 px-4 py-2 text-sm text-amber-200"
              >
                ⚠ {warning}
              </p>
            ))}

            {health && (
              <div className="mt-6 flex flex-wrap gap-2">
                <KeyBadge label="FFmpeg" ok={health.ffmpeg} />
                {health.encoder && (
                  <KeyBadge label={health.encoder === "qsv" ? "Intel QSV encoding" : "CPU encoding"} ok />
                )}
                <KeyBadge label="Claude" ok={health.keys.anthropic} />
                <KeyBadge label="Gemini" ok={health.keys.gemini} />
                <KeyBadge label="Groq" ok={health.keys.groq} />
                <KeyBadge label="YouTube" ok={health.keys.youtube} />
              </div>
            )}

            <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {TOOLS.map((tool) => (
                <div key={tool.name} className="flex flex-col rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                  <div className={`h-1.5 w-12 rounded-full bg-gradient-to-r ${tool.color}`} />
                  <h2 className="mt-4 font-semibold">{tool.name}</h2>
                  <p className="mt-1 flex-1 text-sm text-slate-400">{tool.desc}</p>
                  {tool.phase <= READY_PHASE ? (
                <span className="mt-4 text-xs text-emerald-400">✓ Ready: open a project below</span>
              ) : (
                <span className="mt-4 text-xs text-slate-500">Coming in Phase {tool.phase}</span>
              )}
                </div>
              ))}
            </div>

            <ProjectsPanel onOpen={setOpenSlug} />
          </>
        )}
      </main>
    </div>
  );
}
