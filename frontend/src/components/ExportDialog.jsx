import { FolderOpen } from "lucide-react";
// The export window, like CapCut's: cover on the left; name, folder, video settings,
// audio, GIF and caption files on the right; duration and size at the bottom.
// Opens from the editor's ⇪ Export button and from the Style & export step.
import { useEffect, useMemo, useState } from "react";

import { usePreferredAspect } from "../aspect.js";
import { api, formatTime, niceSize, reportDiskFull } from "../api.js";
import FolderPicker from "./FolderPicker.jsx";
import PopSelect from "./PopSelect.jsx";

const SAVED = "studio.exportSettings";
const DEFAULTS = {
  folder: "",
  video: { enabled: true, resolution: "1080p", bitrate: "recommended", custom_kbps: 10000, codec: "h264", format: "mp4", fps: "30" },
  audio: { enabled: false, format: "mp3" },
  gif: { enabled: false, resolution: "240p" },
  captions: { enabled: false, format: "srt" },
  cover_at_start: true,
  check_copyright: false,
};

function loadSaved() {
  try {
    const saved = JSON.parse(localStorage.getItem(SAVED) || "{}");
    return Object.fromEntries(Object.entries(DEFAULTS).map(([k, v]) => [k, typeof v === "object" ? { ...v, ...saved[k] } : saved[k] ?? v]));
  } catch {
    return DEFAULTS;
  }
}

const opt = (value, label = value, description) => ({ value, label, description });
const RESOLUTIONS = [opt("480p"), opt("720p"), opt("1080p"), opt("2K"), opt("4K")];
const BITRATES = [opt("lower", "Lower", "Smaller file, a little less sharp"), opt("recommended", "Recommended"), opt("higher", "Higher", "Sharper, bigger file"), opt("custom", "Custom", "Type your own bit rate")];
const CODECS = [
  opt("h264", "H.264", "The most common compression method"),
  opt("hevc", "HEVC", "Efficient compression, saving space"),
  opt("av1", "AV1", "Efficient compression and compatibility, saving space"),
  opt("rle", "RLE", "Supports alpha channel. Large export file."),
];
const FORMATS = [opt("mov"), opt("mp4")];
const RATES = ["24", "25", "29.97", "30", "50", "59.94", "60"].map((r) => opt(r, `${r}fps`));
const AUDIO = [opt("mp3", "MP3"), opt("wav", "WAV", "Uncompressed, best for editing"), opt("aac", "AAC (.m4a)"), opt("flac", "FLAC", "Lossless, smaller than WAV")];
const GIFS = [opt("240p", "240P"), opt("320p", "320P"), opt("480p", "480P")];
const CAPTIONS = [opt("srt", "SRT", "For YouTube, Facebook and most players"), opt("vtt", "VTT", "For websites"), opt("txt", "TXT", "Just the words")];

function Row({ label, children, muted }) {
  return (
    <div className="grid grid-cols-[130px_1fr] items-center gap-3 py-1.5">
      <span className={`text-sm ${muted ? "text-slate-600" : "text-slate-300"}`}>{label}</span>
      <div className={muted ? "pointer-events-none opacity-40" : ""}>{children}</div>
    </div>
  );
}

function Part({ title, on, onToggle, children, extra }) {
  const [open, setOpen] = useState(true);
  return (
    <section className="border-t border-slate-800 py-3">
      <div className="flex items-center gap-2">
        <input type="checkbox" checked={on} onChange={(e) => onToggle(e.target.checked)} aria-label={title} className="h-4 w-4 accent-cyan-500" />
        <button type="button" onClick={() => setOpen((o) => !o)} className="flex items-center gap-1.5 text-sm font-semibold text-slate-100">
          {title} <span className={`text-[9px] text-slate-400 transition ${open ? "" : "rotate-180"}`}>▲</span>
        </button>
        {extra}
      </div>
      {open && <div className="mt-1">{children(!on)}</div>}
    </section>
  );
}

export default function ExportDialog({ project, onClose, onEditCover, coverVersion = 0, busy = false, onDone }) {
  const [aspect, setAspect] = usePreferredAspect(project);
  const [s, setS] = useState(loadSaved);
  const [name, setName] = useState(project.title);
  const [codecs, setCodecs] = useState({ h264: true, hevc: true, av1: true, rle: true });
  const [estimate, setEstimate] = useState(null);
  const [picking, setPicking] = useState(false);
  const [rights, setRights] = useState(null);
  const [status, setStatus] = useState(null);
  const [error, setError] = useState("");
  const slug = project.slug;

  const settings = useMemo(() => ({ ...s, name, aspect, folder: s.folder || null }), [s, name, aspect]);
  const set = (part, changes) => setS((old) => ({ ...old, [part]: typeof old[part] === "object" ? { ...old[part], ...changes } : changes }));

  useEffect(() => {
    try {
      const { check_copyright: _, ...keep } = s;
      localStorage.setItem(SAVED, JSON.stringify(keep));
    } catch {
      // private window: settings just aren't remembered
    }
  }, [s]);
  useEffect(() => {
    api("/export-options").then((o) => setCodecs(o.codecs)).catch(() => {});
    // an export still running (the window was closed): show its progress again
    api(`/projects/${slug}/render`).then((now) => ["queued", "running"].includes(now.state) && setStatus(now)).catch(() => {});
  }, [slug]);
  useEffect(() => {
    const timer = setTimeout(() => api(`/projects/${slug}/export/estimate`, { method: "POST", body: settings }).then(setEstimate).catch(() => {}), 200);
    return () => clearTimeout(timer);
  }, [slug, settings, status?.state]);
  useEffect(() => {
    if (s.check_copyright) api(`/projects/${slug}/copyright`).then(setRights).catch(() => setRights([]));
  }, [s.check_copyright, slug]);

  const running = status && ["queued", "running"].includes(status.state);
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(async () => {
      const next = await api(`/projects/${slug}/render`).catch(() => null);
      if (!next) return;
      setStatus(next);
      if (next.state === "done") onDone?.(next);
      if (next.state === "error" && next.error_kind === "disk_full") reportDiskFull(next.error);
    }, 800);
    return () => clearInterval(timer);
  }, [running, slug, onDone]);

  async function stop() {
    try {
      setStatus(await api(`/projects/${slug}/render/cancel`, { method: "POST" }));
    } catch (err) {
      setError(err.message);
    }
  }

  async function start() {
    setError("");
    try {
      setStatus(await api(`/projects/${slug}/export`, { method: "POST", body: settings }));
    } catch (err) {
      setError(err.message);
    }
  }

  const v = s.video;
  const rle = v.codec === "rle";
  const percent = status?.total ? Math.round((100 * status.done) / status.total) : 0;
  const tooBig = estimate && estimate.bytes * 1.2 > estimate.free_bytes;
  const nothing = !v.enabled && !s.audio.enabled && !s.gif.enabled && !s.captions.enabled;
  const coverUrl = `/api/projects/${slug}/cover.png?aspect=${encodeURIComponent(aspect)}&v=${coverVersion}`;
  const tall = aspect === "9:16";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div role="dialog" aria-modal="true" aria-label="Export" className="flex max-h-[94vh] w-full max-w-4xl flex-col overflow-hidden rounded-xl border border-slate-700 bg-[#1f1f22] text-slate-100 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-4 py-2.5">
          <h2 className="text-sm font-semibold">Export – {name || "video"}</h2>
          <button type="button" onClick={onClose} title={running ? "Close: the export keeps going in the background" : "Close"} className="rounded px-2 text-lg text-slate-400 hover:bg-slate-800 hover:text-white" aria-label="Close">
            ✕
          </button>
        </div>

        <div className="grid min-h-0 flex-1 overflow-hidden md:grid-cols-[minmax(0,1fr)_minmax(0,1.25fr)]">
          {/* cover */}
          <div className="flex flex-col items-center gap-3 overflow-y-auto p-5">
            <div className={`relative overflow-hidden rounded-xl bg-black ring-1 ring-white/10 ${tall ? "w-56" : "w-full max-w-sm"}`}>
              <img src={coverUrl} alt="Cover" className="block w-full" />
              <button type="button" onClick={onEditCover} className="absolute left-2 top-2 rounded-md bg-black/55 px-2 py-1 text-xs font-medium text-white backdrop-blur hover:bg-black/75">
                Edit cover
              </button>
            </div>
            <label className="flex items-center gap-2 self-start text-sm text-slate-300">
              <input type="checkbox" checked={s.cover_at_start} onChange={(e) => set("cover_at_start", e.target.checked)} className="h-4 w-4 accent-cyan-500" />
              Add video cover at the beginning
            </label>
            <p className="self-start text-xs text-slate-500">The cover is also saved inside the video file, so Explorer and players show it as the thumbnail.</p>
          </div>

          {/* settings */}
          <div className="overflow-y-auto border-l border-slate-800 px-5 py-3">
            <Row label="Export timeline">
              <span className="text-sm text-slate-500">Timeline 01</span>
            </Row>
            <Row label="Name">
              <input value={name} onChange={(e) => setName(e.target.value)} aria-label="Name" className="w-full rounded-md bg-slate-800 px-3 py-1.5 text-sm outline-none focus:ring-1 focus:ring-cyan-500" />
            </Row>
            <Row label="Export to">
              <div className="flex gap-1.5">
                <input
                  value={s.folder || estimate?.default_folder || ""}
                  onChange={(e) => set("folder", e.target.value)}
                  spellCheck={false}
                  aria-label="Export to"
                  className="min-w-0 flex-1 rounded-md bg-slate-800 px-3 py-1.5 font-mono text-xs outline-none focus:ring-1 focus:ring-cyan-500"
                />
                <button type="button" onClick={() => setPicking(true)} title="Choose a folder" className="rounded-md bg-slate-700 px-2.5 hover:bg-slate-600">
                  <FolderOpen className="h-4 w-4" />
                </button>
              </div>
            </Row>
            {project.formats.length > 1 && (
              <Row label="Canvas">
                <PopSelect label="Canvas" value={aspect} onChange={setAspect} options={project.formats.map((f) => opt(f, f, { "16:9": "YouTube, wide", "9:16": "Shorts, Reels, TikTok", "1:1": "Square posts" }[f]))} />
              </Row>
            )}

            <Part title="Video" on={v.enabled} onToggle={(on) => set("video", { enabled: on })}>
              {(off) => (
                <>
                  <Row label="Resolution" muted={off}>
                    <PopSelect label="Resolution" value={v.resolution} options={RESOLUTIONS} onChange={(r) => set("video", { resolution: r })} />
                  </Row>
                  <Row label="Bit rate" muted={off || rle}>
                    <PopSelect label="Bit rate" value={v.bitrate} options={BITRATES} onChange={(b) => set("video", { bitrate: b })} />
                    {v.bitrate === "custom" && (
                      <label className="mt-1.5 flex items-center gap-2 text-xs text-slate-400">
                        <input type="number" min={300} max={200000} step={500} value={v.custom_kbps} onChange={(e) => set("video", { custom_kbps: Math.max(300, Number(e.target.value) || 300) })} aria-label="Custom bit rate" className="w-28 rounded-md bg-slate-800 px-2 py-1 text-sm text-slate-100" />
                        kbps ({(v.custom_kbps / 1000).toFixed(1)} Mbps)
                      </label>
                    )}
                  </Row>
                  <Row label="Codec" muted={off}>
                    <PopSelect
                      label="Codec"
                      value={v.codec}
                      options={CODECS.map((c) => ({ ...c, disabled: !codecs[c.value], why: "This computer's FFmpeg can't make it" }))}
                      onChange={(c) => set("video", { codec: c, ...(c === "rle" ? { format: "mov" } : {}) })}
                    />
                  </Row>
                  <Row label="Format" muted={off}>
                    <PopSelect label="Format" value={rle ? "mov" : v.format} options={rle ? [opt("mov", "mov", "RLE only fits in .mov")] : FORMATS} onChange={(f) => set("video", { format: f })} />
                  </Row>
                  <Row label="Frame rate" muted={off}>
                    <PopSelect label="Frame rate" value={v.fps} options={RATES} onChange={(f) => set("video", { fps: f })} />
                  </Row>
                  <Row label="Color space" muted>
                    <span className="text-sm">Rec. 709 SDR</span>
                  </Row>
                </>
              )}
            </Part>

            <Part title="Audio" on={s.audio.enabled} onToggle={(on) => set("audio", { enabled: on })}>
              {(off) => (
                <Row label="Format" muted={off}>
                  <PopSelect label="Audio format" value={s.audio.format} options={AUDIO} onChange={(f) => set("audio", { format: f })} />
                </Row>
              )}
            </Part>

            <Part title="Export GIF" on={s.gif.enabled} onToggle={(on) => set("gif", { enabled: on })}>
              {(off) => (
                <Row label="Resolution" muted={off}>
                  <PopSelect label="GIF resolution" value={s.gif.resolution} options={GIFS} onChange={(r) => set("gif", { resolution: r })} />
                </Row>
              )}
            </Part>

            <Part title="Captions" on={s.captions.enabled} onToggle={(on) => set("captions", { enabled: on })}>
              {(off) => (
                <>
                  <Row label="Format" muted={off}>
                    <PopSelect label="Captions format" value={s.captions.format} options={CAPTIONS} onChange={(f) => set("captions", { format: f })} />
                  </Row>
                  <Row label="Character encoding" muted>
                    <span className="text-sm">Unicode / UTF-8</span>
                  </Row>
                </>
              )}
            </Part>

            <section className="border-t border-slate-800 py-3">
              <label className="flex items-center justify-between text-sm text-slate-300">
                <span title="Lists the music, sounds and stickers in the video and what each may be used for">Check copyright? ⓘ</span>
                <input type="checkbox" role="switch" checked={s.check_copyright} onChange={(e) => set("check_copyright", e.target.checked)} aria-label="Check copyright" className="h-4 w-8 accent-cyan-500" />
              </label>
              {s.check_copyright && rights && (
                <ul className="mt-2 space-y-1 text-xs">
                  {rights.length === 0 && <li className="text-emerald-300">✓ No music, sounds or stickers to check.</li>}
                  {rights.map((r, i) => (
                    <li key={i} className={r.status === "check" ? "text-amber-300" : r.status === "credit" ? "text-sky-300" : "text-emerald-300"}>
                      {r.status === "check" ? "⚠" : "✓"} <b>{r.name}</b> ({r.kind}): {r.note}
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>

        {/* progress / results */}
        {status && status.state !== "idle" && (
          <div className="border-t border-slate-800 px-5 py-3 text-sm">
            {running && (
              <>
                <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                  <div className="h-full bg-cyan-500 transition-all" style={{ width: `${percent}%` }} />
                </div>
                <p className="mt-1 text-xs text-slate-400">
                  {status.state === "queued" ? "Waiting for another export to finish…" : `Exporting… ${percent}% · ${status.seconds}s`}
                  <span className="text-slate-500"> · you can close this window: it keeps exporting</span>
                </p>
              </>
            )}
            {status.state === "done" && (
              <div className="flex flex-wrap items-center gap-3 text-emerald-300">
                <span>✓ Exported in {status.seconds}s:</span>
                {Object.values(status.outputs ?? {}).map((f) => (
                  <span key={f} className="font-mono text-xs text-slate-300" title={f}>
                    {f.split(/[\\/]/).pop()}
                  </span>
                ))}
                {status.outputs?.video && (
                  <button type="button" onClick={() => api(`/projects/${slug}/reveal`, { method: "POST", body: { path: status.outputs.video } }).catch((err) => setError(err.message))} className="rounded-md border border-emerald-500/40 px-2 py-0.5 text-xs hover:bg-emerald-500/10">
                    Show in folder
                  </button>
                )}
              </div>
            )}
            {status.state === "error" && <p className="whitespace-pre-wrap text-red-400">{status.error}</p>}
            {status.state === "cancelled" && <p className="text-amber-300">⏹ {status.error}</p>}
          </div>
        )}

        <div className="flex items-center gap-3 border-t border-slate-800 px-4 py-3">
          <span className="text-sm text-slate-400">
            Duration: {formatTime(estimate?.seconds ?? 0)} | Size: about {niceSize(estimate?.bytes ?? 0)}
          </span>
          {estimate && (
            <span className={`text-xs ${tooBig ? "text-red-400" : "text-slate-500"}`} title={estimate.folder}>
              {tooBig ? `⚠ Only ${niceSize(estimate.free_bytes)} free on that drive` : `${niceSize(estimate.free_bytes)} free`}
              {estimate.existing.length > 0 && !tooBig && <span className="text-amber-300"> · replaces {estimate.existing.join(", ")}</span>}
            </span>
          )}
          <div className="ml-auto flex items-center gap-2">
            {error && <span className="max-w-xs truncate text-xs text-red-400" title={error}>{error}</span>}
            {busy && <span className="text-xs text-slate-400">Saving your edits…</span>}
            {running ? (
              <button type="button" onClick={stop} className="rounded-md bg-red-600 px-5 py-2 text-sm font-semibold text-white hover:bg-red-500">
                ⏹ Stop export
              </button>
            ) : (
              <button type="button" onClick={start} disabled={busy || nothing || !project.audio} className="rounded-md bg-cyan-500 px-6 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-40">
                {status?.state === "done" ? "Export again" : "Export"}
              </button>
            )}
            <button type="button" onClick={onClose} title={running ? "The export keeps going in the background" : undefined} className="rounded-md bg-slate-700 px-5 py-2 text-sm font-medium hover:bg-slate-600">
              {running ? "Hide" : status?.state === "done" ? "Close" : "Cancel"}
            </button>
          </div>
        </div>
      </div>
      {picking && (
        <FolderPicker
          start={s.folder || estimate?.default_folder}
          onClose={() => setPicking(false)}
          onPick={(path) => {
            set("folder", path);
            setPicking(false);
          }}
        />
      )}
    </div>
  );
}
