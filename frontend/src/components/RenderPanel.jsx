import { Upload } from "lucide-react";
import { FolderOpen, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { usePreferredAspect } from "../aspect.js";
import { api } from "../api.js";
import CoverEditor from "./CoverEditor.jsx";
import ExportDialog from "./ExportDialog.jsx";

// "slide-left" → "Slide left"
const nice = (name) => name[0].toUpperCase() + name.slice(1).replaceAll("-", " ");

export default function RenderPanel({ project, onChange }) {
  const [options, setOptions] = useState({ transitions: [], motions: [], fx: [], templates: [] });
  const [aspect] = usePreferredAspect(project);
  const [renders, setRenders] = useState([]);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [editingCover, setEditingCover] = useState(false);
  const [coverVersion, setCoverVersion] = useState(() => Date.now());

  const base = `/projects/${project.slug}`;
  // Every scene shares one transition/motion for now; show what scene 2 uses
  const transition = project.scenes[1]?.transition ?? project.scenes[0]?.transition ?? "fade";
  const motion = project.scenes[0]?.motion ?? "auto";

  const loadRenders = useCallback(() => {
    api(`${base}/renders`).then(setRenders).catch(() => {});
  }, [base]);

  useEffect(() => {
    api("/render-options").then(setOptions).catch((err) => setError(err.message));
    loadRenders();
  }, [loadRenders]);

  async function setStyle(change) {
    setError("");
    try {
      onChange(await api(`${base}/style`, { method: "PATCH", body: change }));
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

  const input = "rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-sky-500";
  const latest = renders[0];

  return (
    <section className="mt-8 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      {project.hidden_tracks?.length > 0 && (
        <p className="mb-4 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-sm text-amber-200">
          ⚠ Hidden or muted on the timeline, so left out of this video: <b>{project.hidden_tracks.join(", ")}</b>. Turn them back on in the Timeline step (the eye and speaker buttons).
        </p>
      )}
      <h2 className="font-semibold">Style & render</h2>
      <p className="mt-1 text-sm text-slate-400">
        Pick a template or mix your own look, make a quick preview, then the final video. Each scene can also have its
        own transition and motion in the scenes table above.
      </p>

      <h3 className="mt-5 text-sm font-semibold text-slate-300">Themes (colours, transitions, motion and captions in one click)</h3>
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
            <div className="mb-2 h-6 rounded-md" style={{ background: `linear-gradient(135deg, ${t.colors?.[0] ?? "#334155"}, ${t.colors?.[1] ?? "#0f172a"})` }} />
            <div className="text-sm font-medium">{nice(t.name)}</div>
            <div className="text-xs text-slate-500">{t.description}</div>
            {t.caption_style && <div className="mt-1 text-[10px] text-slate-600">Captions: {nice(t.caption_style)}</div>}
          </button>
        ))}
      </div>

      <h3 className="mt-5 text-sm font-semibold text-slate-300">Or choose each part yourself</h3>
      <div className="mt-2 grid gap-3 sm:grid-cols-2">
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

      <div className="mt-6 flex flex-wrap items-center gap-4 rounded-xl border border-slate-800 bg-slate-950/50 p-4">
        <button type="button" onClick={() => setEditingCover(true)} title="Edit cover" className="group relative w-28 shrink-0 overflow-hidden rounded-lg ring-1 ring-slate-700 hover:ring-cyan-400">
          <img src={`/api${base}/cover.png?aspect=${encodeURIComponent(aspect)}&v=${coverVersion}`} alt="Cover" className="block w-full" />
          <span className="absolute inset-x-0 bottom-0 bg-black/70 py-0.5 text-center text-[10px] font-semibold text-white">Cover</span>
        </button>
        <div className="min-w-0 flex-1">
          <h3 className="text-sm font-semibold">Export</h3>
          <p className="mt-0.5 text-xs text-slate-400">Choose the folder, resolution (up to 4K), bit rate, codec, format and frame rate; also the soundtrack, a GIF and the caption file.</p>
        </div>
        <button type="button" onClick={() => setExporting(true)} disabled={!project.audio} className="rounded-lg bg-gradient-to-r from-cyan-500 to-sky-500 px-6 py-2.5 font-semibold text-slate-950 hover:brightness-110 disabled:opacity-40">
          <Upload className="h-4 w-4" /> Export…
        </button>
      </div>
      {!project.audio && <p className="mt-2 text-xs text-amber-300">Add a voiceover first.</p>}
      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
      {exporting && <ExportDialog project={project} coverVersion={coverVersion} onEditCover={() => setEditingCover(true)} onClose={() => setExporting(false)} onDone={loadRenders} />}
      {editingCover && (
        <CoverEditor
          project={project}
          aspect={aspect}
          duration={project.video_duration ?? (project.voice_start ?? 0) + (project.audio_duration ?? 0)}
          onClose={() => setEditingCover(false)}
          onSaved={(saved) => {
            onChange(saved);
            setCoverVersion(Date.now());
            setEditingCover(false);
          }}
        />
      )}

      {latest && (
        <div className="mt-6">
          <video
            key={`${latest.path}${latest.modified}`}
            poster={`/api${base}/cover.png?aspect=${encodeURIComponent(aspect)}&v=${coverVersion}`}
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
                  <FolderOpen className="h-4 w-4" />
                </button>
                <button type="button" onClick={() => deleteRender(r)} title="Delete this video (frees space)" className="shrink-0 rounded px-1.5 hover:bg-red-500/20">
                  <Trash2 className="h-4 w-4" />
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
