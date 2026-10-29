import { useCallback, useEffect, useState } from "react";

import { usePreferredAspect } from "../aspect.js";
import { api } from "../api.js";

const QUALITIES = {
  preview: "Preview (480p, fast check)",
  final: "Final (1080p)",
};

// "slide-left" → "Slide left"
const nice = (name) => name[0].toUpperCase() + name.slice(1).replaceAll("-", " ");

export default function RenderPanel({ project, onChange }) {
  const [options, setOptions] = useState({ transitions: [], motions: [], fx: [], templates: [] });
  const [aspect, setAspect] = usePreferredAspect(project);
  const [quality, setQuality] = useState("preview");
  const [status, setStatus] = useState(null);
  const [renders, setRenders] = useState([]);
  const [error, setError] = useState("");

  const base = `/projects/${project.slug}`;
  const running = status && ["queued", "running"].includes(status.state);
  // Every scene shares one transition/motion for now; show what scene 2 uses
  const transition = project.scenes[1]?.transition ?? project.scenes[0]?.transition ?? "fade";
  const motion = project.scenes[0]?.motion ?? "auto";

  const loadRenders = useCallback(() => {
    api(`${base}/renders`).then(setRenders).catch(() => {});
  }, [base]);

  useEffect(() => {
    api("/render-options").then(setOptions).catch((err) => setError(err.message));
    api(`${base}/render`).then(setStatus).catch(() => {});
    loadRenders();
  }, [base, loadRenders]);

  // While rendering, ask the server for progress once a second
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(async () => {
      const next = await api(`${base}/render`).catch(() => null);
      if (!next) return;
      setStatus(next);
      if (next.state === "done") loadRenders();
    }, 1000);
    return () => clearInterval(timer);
  }, [running, base, loadRenders]);

  async function setStyle(change) {
    setError("");
    try {
      onChange(await api(`${base}/style`, { method: "PATCH", body: change }));
    } catch (err) {
      setError(err.message);
    }
  }

  async function startRender() {
    setError("");
    try {
      setStatus(await api(`${base}/render`, { method: "POST", body: { aspect, quality } }));
    } catch (err) {
      setError(err.message);
    }
  }

  function toggleFx(name) {
    const fx = project.fx.includes(name) ? project.fx.filter((f) => f !== name) : [...project.fx, name];
    setStyle({ fx });
  }

  const percent = status?.total ? Math.round((100 * status.done) / status.total) : 0;
  const input = "rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-sky-500";
  const latest = renders[0];

  return (
    <section className="mt-8 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      {project.hidden_tracks?.length > 0 && (
        <p className="mb-4 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
          ⚠ Hidden or muted on the timeline, so left out of this video: <b>{project.hidden_tracks.join(", ")}</b>. Turn them back on in the Timeline step (👁 / 🔊).
        </p>
      )}
      <h2 className="font-semibold">Style & render</h2>
      <p className="mt-1 text-sm text-slate-400">
        Pick a template or mix your own look, make a quick preview, then the final video. Each scene can also have its
        own transition and motion in the scenes table above.
      </p>

      <h3 className="mt-5 text-sm font-semibold text-slate-300">Style templates</h3>
      <div className="mt-2 grid gap-2 sm:grid-cols-3 lg:grid-cols-4">
        {options.templates.map((t) => (
          <button
            key={t.name}
            onClick={() => setStyle({ template: t.name })}
            className={`rounded-xl border p-3 text-left ${
              project.style_preset === t.name
                ? "border-fuchsia-500 bg-fuchsia-500/10"
                : "border-slate-800 hover:border-slate-600"
            }`}
          >
            <div className="text-sm font-medium">{nice(t.name)}</div>
            <div className="text-xs text-slate-500">{t.description}</div>
          </button>
        ))}
      </div>

      <h3 className="mt-5 text-sm font-semibold text-slate-300">Or choose each part yourself</h3>
      <div className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="text-sm text-slate-400">
          Transition (all scenes)
          <select value={transition} onChange={(e) => setStyle({ transition: e.target.value })} className={`${input} mt-1 w-full`}>
            {options.transitions.map((t) => (
              <option key={t} value={t}>
                {nice(t)}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-400">
          Camera motion (all scenes)
          <select value={motion} onChange={(e) => setStyle({ motion: e.target.value })} className={`${input} mt-1 w-full`}>
            {options.motions.map((m) => (
              <option key={m} value={m}>
                {m === "auto" ? "Auto mix" : nice(m)}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-400">
          Format
          <select value={aspect} onChange={(e) => setAspect(e.target.value)} className={`${input} mt-1 w-full`}>
            {project.formats.map((f) => (
              <option key={f} value={f}>
                {f}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-slate-400">
          Quality
          <select value={quality} onChange={(e) => setQuality(e.target.value)} className={`${input} mt-1 w-full`}>
            {Object.entries(QUALITIES).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>

      <p className="mt-4 text-sm text-slate-400">Atmosphere FX (combine as many as you like)</p>
      <div className="mt-2 flex flex-wrap gap-2">
        {options.fx.map((name) => (
          <button
            key={name}
            onClick={() => toggleFx(name)}
            className={`rounded-full border px-3 py-1 text-xs ${
              project.fx.includes(name)
                ? "border-fuchsia-500 bg-fuchsia-500/15 text-fuchsia-200"
                : "border-slate-700 text-slate-400 hover:border-slate-500"
            }`}
          >
            {nice(name)}
          </button>
        ))}
      </div>

      <button
        onClick={startRender}
        disabled={running || !project.audio}
        className="mt-4 rounded-lg bg-fuchsia-600 px-5 py-2 font-medium hover:bg-fuchsia-500 disabled:opacity-40"
      >
        🎬 {running ? "Rendering…" : "Render"}
      </button>
      {!project.audio && <p className="mt-2 text-xs text-amber-300">Add a voiceover first.</p>}
      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}

      {running && (
        <div className="mt-4">
          <div className="h-2 overflow-hidden rounded-full bg-slate-800">
            <div className="h-full bg-fuchsia-500 transition-all" style={{ width: `${percent}%` }} />
          </div>
          <p className="mt-1 text-xs text-slate-400">
            {status.state === "queued" ? "Waiting for another render to finish…" : `${percent}% · ${status.seconds}s`}
          </p>
        </div>
      )}
      {status?.state === "done" && (
        <p className="mt-3 text-sm text-emerald-300">
          ✓ Rendered {status.output} in {status.seconds}s
        </p>
      )}
      {status?.state === "error" && <p className="mt-3 whitespace-pre-wrap text-sm text-red-400">{status.error}</p>}

      {latest && (
        <div className="mt-6">
          <video
            key={`${latest.path}${latest.modified}`}
            controls
            src={`/api${base}/files/${latest.path}?v=${latest.modified}`}
            className="max-h-[480px] w-full rounded-xl bg-black"
          />
          <ul className="mt-3 space-y-1 text-sm">
            {renders.map((r) => (
              <li key={r.path} className="flex justify-between text-slate-400">
                <a href={`/api${base}/files/${r.path}`} download className="text-sky-400 hover:underline">
                  ⬇ {r.path}
                </a>
                <span>{r.size_mb} MB</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-slate-500">
            Files are in projects\{project.slug}\renders on your computer.
          </p>
        </div>
      )}
    </section>
  );
}
