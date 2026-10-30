import { useCallback, useEffect, useState } from "react";

import { usePreferredAspect } from "../aspect.js";
import { api, niceSize, reportDiskFull } from "../api.js";
import FolderPicker from "./FolderPicker.jsx";

// The folder you last saved a video in is remembered (for every project)
const FOLDER_KEY = "studio.exportFolder";
const savedFolder = () => {
  try {
    return localStorage.getItem(FOLDER_KEY) || "";
  } catch {
    return "";
  }
};
const rememberFolder = (folder) => {
  try {
    if (folder) localStorage.setItem(FOLDER_KEY, folder);
    else localStorage.removeItem(FOLDER_KEY);
  } catch {
    // private window: just not remembered
  }
};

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
  const [folder, setFolder] = useState(savedFolder); // "" = the project's renders folder
  const [fileName, setFileName] = useState(""); // "" = automatic (video_16x9…)
  const [info, setInfo] = useState(null);
  const [picking, setPicking] = useState(false);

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

  // Where the video will go, the free space there and roughly what it needs
  useEffect(() => {
    const params = new URLSearchParams({ aspect, quality });
    if (folder) params.set("folder", folder);
    if (fileName) params.set("file_name", fileName);
    const timer = setTimeout(() => api(`${base}/export-info?${params}`).then(setInfo).catch(() => setInfo(null)), 250);
    return () => clearTimeout(timer);
  }, [base, aspect, quality, folder, fileName, status?.state]);

  function chooseFolder(next) {
    setFolder(next);
    rememberFolder(next);
  }

  // While rendering, ask the server for progress once a second
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(async () => {
      const next = await api(`${base}/render`).catch(() => null);
      if (!next) return;
      setStatus(next);
      if (next.state === "done") loadRenders();
      if (next.state === "error" && next.error_kind === "disk_full") reportDiskFull(next.error);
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
      setStatus(await api(`${base}/render`, { method: "POST", body: { aspect, quality, folder: folder || null, file_name: fileName || null } }));
    } catch (err) {
      setError(err.message);
    }
  }

  async function deleteRender(r) {
    if (!window.confirm(`Delete ${r.full_path || r.path} (${r.size_mb} MB)? This can't be undone.`)) return;
    try {
      setRenders(await api(`${base}/renders?path=${encodeURIComponent(r.path)}`, { method: "DELETE" }));
    } catch (err) {
      setError(err.message);
    }
  }

  const showInFolder = (path) => api(`${base}/reveal`, { method: "POST", body: { path } }).catch((err) => setError(err.message));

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

      <div className="mt-6 rounded-xl border border-slate-800 bg-slate-950/50 p-4">
        <h3 className="text-sm font-semibold text-slate-300">Export</h3>
        <label className="mt-3 block text-xs text-slate-400" htmlFor="export-folder">
          Save to
        </label>
        <div className="mt-1 flex flex-wrap gap-2">
          <input
            id="export-folder"
            value={folder || info?.default_folder || ""}
            onChange={(e) => setFolder(e.target.value)}
            onBlur={(e) => chooseFolder(e.target.value === info?.default_folder ? "" : e.target.value.trim())}
            spellCheck={false}
            className={`${input} min-w-0 flex-1 font-mono text-xs`}
            placeholder="C:\Users\you\Videos"
          />
          <button type="button" onClick={() => setPicking(true)} className="rounded-lg border border-slate-700 px-3 py-2 text-sm hover:border-slate-500">
            📁 Browse…
          </button>
          {folder && (
            <button type="button" onClick={() => chooseFolder("")} title="Back to the project's own renders folder" className="rounded-lg border border-slate-700 px-3 py-2 text-sm text-slate-400 hover:border-slate-500">
              ↺ Default
            </button>
          )}
        </div>
        <label className="mt-3 block text-xs text-slate-400" htmlFor="export-name">
          File name
        </label>
        <div className="mt-1 flex items-center gap-2">
          <input id="export-name" value={fileName} onChange={(e) => setFileName(e.target.value)} placeholder={info?.file_name?.replace(/\.mp4$/, "") ?? ""} className={`${input} min-w-0 flex-1 text-sm`} />
          <span className="text-sm text-slate-500">.mp4</span>
        </div>
        {info && (
          <p className={`mt-2 text-xs ${info.needed_bytes > info.free_bytes ? "text-red-400" : "text-slate-500"}`}>
            Free on this drive: <b>{niceSize(info.free_bytes)}</b>
            {info.needed_bytes > 0 && <> · this video needs about <b>{niceSize(info.needed_bytes)}</b></>}
            {info.needed_bytes > info.free_bytes && " — not enough: choose a folder on another drive or free up space."}
            {info.exists && info.needed_bytes <= info.free_bytes && <span className="text-amber-300"> · a video with this name is already there and will be replaced</span>}
          </p>
        )}
      </div>
      {picking && (
        <FolderPicker
          start={folder || info?.default_folder}
          onClose={() => setPicking(false)}
          onPick={(path) => {
            chooseFolder(path);
            setPicking(false);
          }}
        />
      )}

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
        <p className="mt-3 flex flex-wrap items-center gap-3 text-sm text-emerald-300">
          <span>
            ✓ Saved <span className="font-mono text-xs">{status.output_full ?? status.output}</span> in {status.seconds}s
          </span>
          {status.output_full && (
            <button type="button" onClick={() => showInFolder(status.output_full)} className="rounded-lg border border-emerald-500/40 px-2.5 py-1 text-xs hover:bg-emerald-500/10">
              📂 Show in folder
            </button>
          )}
        </p>
      )}
      {status?.state === "error" &&
        (status.error_kind === "disk_full" ? (
          <p className="mt-3 rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">
            💾 {status.error} Choose another folder above (📁 Browse…) or delete old videos below, then render again.
          </p>
        ) : (
          <p className="mt-3 whitespace-pre-wrap text-sm text-red-400">{status.error}</p>
        ))}

      {latest && (
        <div className="mt-6">
          <video
            key={`${latest.path}${latest.modified}`}
            controls
            src={latest.url || `/api${base}/files/${latest.path}?v=${latest.modified}`}
            className="max-h-[480px] w-full rounded-xl bg-black"
          />
          <ul className="mt-3 space-y-1 text-sm">
            {renders.map((r) => (
              <li key={r.path} className="flex items-center gap-3 text-slate-400">
                <a href={r.url || `/api${base}/files/${r.path}`} download className="min-w-0 flex-1 truncate text-sky-400 hover:underline" title={r.full_path}>
                  ⬇ {r.full_path || r.path}
                </a>
                <span className="shrink-0">{r.size_mb} MB</span>
                <button type="button" onClick={() => showInFolder(r.path)} title="Show in folder" className="shrink-0 rounded px-1.5 hover:bg-slate-800">
                  📂
                </button>
                <button type="button" onClick={() => deleteRender(r)} title="Delete this video (frees space)" className="shrink-0 rounded px-1.5 hover:bg-red-500/20">
                  🗑
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
