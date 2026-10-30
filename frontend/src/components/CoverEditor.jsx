// "Edit cover", like CapCut: pick a moment of the video or a picture, add a title in
// one of the text templates, and see the cover exactly as it will be saved.
import { useEffect, useState } from "react";

import { api, timecode, upload } from "../api.js";
import { TextSample } from "../timeline/TextStickers.jsx";
import { Modal } from "./ui.jsx";

const BLANK = { source: "frame", time: 0, image: null, text: "", template: "title", look: {} };

export default function CoverEditor({ project, aspect, duration, playhead = 0, onClose, onSaved }) {
  const slug = project.slug;
  const [cover, setCover] = useState({ ...BLANK, ...project.cover });
  const [preview, setPreview] = useState(null);
  const [pictures, setPictures] = useState([]);
  const [styles, setStyles] = useState([]);
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const change = (changes) => setCover((c) => ({ ...c, ...changes }));

  useEffect(() => {
    api(`/projects/${slug}/media`).then((m) => setPictures(m.filter((f) => f.kind === "image"))).catch(() => {});
    api("/text-styles").then(setStyles).catch(() => {});
  }, [slug]);
  // the real cover, made by the same code as the export (a moment after you stop changing)
  useEffect(() => {
    const timer = setTimeout(async () => {
      if (cover.source === "image" && !cover.image) return setPreview(null);
      try {
        const res = await api(`/projects/${slug}/cover/preview`, { method: "POST", body: { cover, aspect } });
        setPreview(res.url);
        setError("");
      } catch (err) {
        setError(err.message);
      }
    }, 300);
    return () => clearTimeout(timer);
  }, [cover, aspect, slug]);

  async function addPicture(file) {
    try {
      const { path } = await upload(`/projects/${slug}/media-file`, [file], { fieldName: "file" });
      setPictures((p) => [...p, { path, kind: "image" }]);
      change({ source: "image", image: path });
    } catch (err) {
      setError(err.message);
    }
  }

  async function save() {
    setSaving(true);
    try {
      const saved = await api(`/projects/${slug}/cover`, { method: "PUT", body: cover });
      onSaved(saved);
    } catch (err) {
      setError(err.message);
      setSaving(false);
    }
  }

  const tab = (id, label) => (
    <button type="button" onClick={() => change({ source: id })} className={`flex-1 rounded-md py-1.5 text-sm font-medium ${cover.source === id ? "bg-slate-700 text-white" : "text-slate-400 hover:text-slate-200"}`}>
      {label}
    </button>
  );
  const tall = aspect === "9:16";

  return (
    <Modal title="Edit cover" subtitle="The picture people see before they press play" onClose={onClose} wide>
      <div className="grid gap-6 md:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
        <div className="flex items-start justify-center">
          <div className={`overflow-hidden rounded-xl bg-black ring-1 ring-white/10 ${tall ? "w-64" : "w-full"}`} style={{ aspectRatio: aspect.replace(":", "/") }}>
            {preview ? <img src={preview} alt="Cover preview" className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center p-6 text-center text-sm text-slate-500">Choose a picture for the cover</div>}
          </div>
        </div>

        <div className="space-y-5">
          <div className="flex gap-1 rounded-lg bg-slate-800/60 p-1">
            {tab("frame", "🎞 From the video")}
            {tab("image", "🖼 Picture")}
          </div>

          {cover.source === "frame" ? (
            <div>
              <div className="flex items-center justify-between text-xs text-slate-400">
                <span>Moment</span>
                <span className="font-mono">{timecode(cover.time)}</span>
              </div>
              <input type="range" min={0} max={Math.max(0.1, duration - 0.05)} step={0.05} value={cover.time} onChange={(e) => change({ time: Number(e.target.value) })} aria-label="Cover moment" className="mt-1 w-full accent-cyan-500" />
              <button type="button" onClick={() => change({ time: playhead })} className="mt-1 text-xs text-sky-400 hover:underline">
                Use the playhead ({timecode(playhead)})
              </button>
            </div>
          ) : (
            <div>
              <div className="grid max-h-44 grid-cols-4 gap-2 overflow-y-auto">
                <label className="flex aspect-square cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-slate-600 text-center text-[11px] text-slate-400 hover:border-sky-500">
                  <span className="text-xl">＋</span>Upload
                  <input type="file" accept="image/*" className="hidden" onChange={(e) => e.target.files[0] && addPicture(e.target.files[0])} />
                </label>
                {pictures.map((p) => (
                  <button key={p.path} type="button" onClick={() => change({ image: p.path })} className={`overflow-hidden rounded-lg ring-2 ${cover.image === p.path ? "ring-cyan-400" : "ring-transparent hover:ring-slate-500"}`}>
                    <img src={`/api/projects/${slug}/files/${p.path}`} alt="" loading="lazy" className="aspect-square w-full object-cover" />
                  </button>
                ))}
              </div>
            </div>
          )}

          <div>
            <label className="text-xs text-slate-400" htmlFor="cover-title">
              Title on the cover (optional)
            </label>
            <textarea id="cover-title" rows={2} value={cover.text} onChange={(e) => change({ text: e.target.value })} placeholder="ANT STITCHES" className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-sky-500" />
            {cover.text.trim() && (
              <>
                <div className="mt-2 grid max-h-40 grid-cols-3 gap-1.5 overflow-y-auto">
                  {styles.map((s) => (
                    <button key={s.name} type="button" onClick={() => change({ template: s.name, look: {} })} title={s.description} className={`flex h-11 items-center justify-center overflow-hidden rounded-md bg-gradient-to-br from-slate-600 to-slate-800 ring-2 ${cover.template === s.name ? "ring-cyan-400" : "ring-transparent hover:ring-slate-500"}`}>
                      <span className="scale-75">
                        <TextSample style={s} text="Aa" />
                      </span>
                    </button>
                  ))}
                </div>
                <div className="mt-3 grid grid-cols-2 gap-3 text-xs text-slate-400">
                  <label>
                    Size
                    <input type="range" min={40} max={260} value={cover.look.size ?? styles.find((s) => s.name === cover.template)?.size ?? 110} onChange={(e) => change({ look: { ...cover.look, size: Number(e.target.value) } })} className="mt-1 w-full accent-cyan-500" />
                  </label>
                  <label>
                    Colour
                    <input type="color" value={(cover.look.color ?? styles.find((s) => s.name === cover.template)?.color ?? "#FFFFFF").slice(0, 7)} onChange={(e) => change({ look: { ...cover.look, color: e.target.value.toUpperCase() } })} className="mt-1 block h-7 w-full rounded border border-slate-700 bg-transparent" />
                  </label>
                  <label>
                    Across
                    <input type="range" min={0.05} max={0.95} step={0.01} value={cover.look.pos_x ?? 0.5} onChange={(e) => change({ look: { ...cover.look, pos_x: Number(e.target.value), pos_y: cover.look.pos_y ?? 0.5 } })} className="mt-1 w-full accent-cyan-500" />
                  </label>
                  <label>
                    Up / down
                    <input type="range" min={0.05} max={0.95} step={0.01} value={cover.look.pos_y ?? 0.5} onChange={(e) => change({ look: { ...cover.look, pos_y: Number(e.target.value), pos_x: cover.look.pos_x ?? 0.5 } })} className="mt-1 w-full accent-cyan-500" />
                  </label>
                </div>
              </>
            )}
          </div>

          {error && <p className="text-sm text-red-400">{error}</p>}
          <div className="flex justify-end gap-2">
            <button type="button" onClick={() => setCover(BLANK)} className="mr-auto rounded-lg px-3 py-2 text-sm text-slate-400 hover:text-white">
              ↺ Reset
            </button>
            <button type="button" onClick={onClose} className="rounded-lg border border-slate-700 px-4 py-2 text-sm hover:border-slate-500">
              Cancel
            </button>
            <button type="button" onClick={save} disabled={saving || (cover.source === "image" && !cover.image)} className="rounded-lg bg-cyan-500 px-5 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-40">
              {saving ? "Saving…" : "Save cover"}
            </button>
          </div>
        </div>
      </div>
    </Modal>
  );
}
