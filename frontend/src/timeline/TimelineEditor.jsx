// The timeline editor: player + inspector on top, tracks below.
// Edits happen instantly in the browser, can be undone, and save by themselves.
import { useCallback, useEffect, useRef, useState } from "react";

import { api, formatTime, upload } from "../api.js";
import { Button, Notice } from "../components/ui.jsx";
import Inspector from "./Inspector.jsx";
import {
  clipLength, deleteClip, deleteLine, deleteScene, fromProject, setLineText, splitClip, splitLine,
  splitScene, toPayload, updateClip, updateScene,
} from "./model.js";
import PreviewPlayer from "./PreviewPlayer.jsx";
import Timeline, { HEAD } from "./Timeline.jsx";

const HISTORY = 100;
const FPS = 30;

function IconButton({ label, shortcut, ...props }) {
  return (
    <button
      type="button"
      title={shortcut ? `${label} (${shortcut})` : label}
      {...props}
      className="flex h-9 min-w-9 items-center justify-center gap-1.5 rounded-lg px-2.5 text-sm text-slate-300 transition hover:bg-slate-800 hover:text-white disabled:opacity-30 disabled:hover:bg-transparent"
    />
  );
}

export default function TimelineEditor({ project: initial, onProjectChange }) {
  const slug = initial.slug;
  const [project, setProject] = useState(initial);
  const [history, setHistory] = useState(null); // { past: [], present: doc, future: [] }
  const [draft, setDraft] = useState(null); // shown while dragging, not in history yet
  const [durations, setDurations] = useState({});
  const [waves, setWaves] = useState({});
  const [options, setOptions] = useState({ transitions: [], motions: [] });
  const [styles, setStyles] = useState([]);
  const [selection, setSelection] = useState(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [zoom, setZoom] = useState(null);
  const [snapping, setSnapping] = useState(true);
  const [aspect, setAspect] = useState(initial.formats[0]);
  const [save, setSave] = useState({ state: "saved", error: "" });
  const [error, setError] = useState("");
  const hadWords = useRef(false);
  const voice = useRef(null);
  const box = useRef(null);
  const version = useRef(0);

  const total = project.audio_duration ?? 0;
  const doc = draft ?? history?.present;

  // ---------------------------------------------------------------- loading

  useEffect(() => {
    api(`/projects/${slug}/timeline`)
      .then((data) => {
        hadWords.current = data.words.length > 0;
        setProject(data.project);
        setDurations(data.durations);
        setHistory({ past: [], present: fromProject(data.project, data.words), future: [] });
      })
      .catch((err) => setError(err.message));
    api("/render-options").then(setOptions).catch(() => {});
    api("/caption-styles").then(setStyles).catch(() => {});
  }, [slug]);

  // waveforms: the voice and every music / sound file
  const paths = [project.audio, ...(doc?.clips ?? []).map((c) => c.path)].filter(Boolean).join("|");
  useEffect(() => {
    for (const path of paths.split("|").filter(Boolean)) {
      const key = path === project.audio ? "voice" : path;
      if (waves[key]) continue;
      api(`/projects/${slug}/waveform?path=${encodeURIComponent(path)}`)
        .then((w) => setWaves((all) => ({ ...all, [key]: w })))
        .catch(() => {});
    }
  }, [paths]);

  // fit the whole video in the timeline at first
  useEffect(() => {
    if (zoom === null && total && box.current) setZoom(Math.max(4, Math.min(200, (box.current.clientWidth - HEAD - 60) / total)));
  }, [total, zoom, history]);

  // ---------------------------------------------------------------- editing + saving

  const commit = useCallback((next) => {
    if (!next) return;
    setDraft(null);
    setHistory((h) => (next === h.present ? h : { past: [...h.past, h.present].slice(-HISTORY), present: next, future: [] }));
    version.current += 1;
  }, []);

  const undo = () => setHistory((h) => (h.past.length ? (version.current++, { past: h.past.slice(0, -1), present: h.past[h.past.length - 1], future: [h.present, ...h.future] }) : h));
  const redo = () => setHistory((h) => (h.future.length ? (version.current++, { past: [...h.past, h.present], present: h.future[0], future: h.future.slice(1) }) : h));

  // Save a moment after the last change (and again for every later change)
  const present = history?.present;
  useEffect(() => {
    if (!present || version.current === 0) return undefined;
    const mine = version.current;
    setSave({ state: "unsaved", error: "" });
    const timer = setTimeout(async () => {
      setSave({ state: "saving", error: "" });
      try {
        const includeWords = hadWords.current || present.lines.length > 0;
        const data = await api(`/projects/${slug}/timeline`, { method: "PUT", body: toPayload(present, includeWords) });
        if (includeWords) hadWords.current = true;
        setDurations(data.durations);
        setProject(data.project);
        onProjectChange?.(data.project);
        if (version.current === mine) setSave({ state: "saved", error: "" });
      } catch (err) {
        setSave({ state: "error", error: err.message });
      }
    }, 700);
    return () => clearTimeout(timer);
  }, [present]);

  // warn before closing the page with unsaved changes
  useEffect(() => {
    const onLeave = (e) => {
      if (save.state === "unsaved" || save.state === "saving") e.preventDefault();
    };
    window.addEventListener("beforeunload", onLeave);
    return () => window.removeEventListener("beforeunload", onLeave);
  }, [save.state]);

  // ---------------------------------------------------------------- playing

  const seek = useCallback(
    (t) => {
      const clamped = Math.max(0, Math.min(total, t));
      setTime(clamped);
      if (voice.current) voice.current.currentTime = clamped;
    },
    [total],
  );

  useEffect(() => {
    const el = voice.current;
    if (!el) return undefined;
    if (!playing) {
      el.pause();
      return undefined;
    }
    if (time >= total - 0.05) seek(0);
    el.play().catch(() => setPlaying(false));
    let frame;
    const tick = () => {
      setTime(el.currentTime);
      if (el.ended) setPlaying(false);
      else frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  useEffect(() => {
    if (voice.current) voice.current.volume = Math.min(1, doc?.voiceVolume ?? 1);
  }, [doc?.voiceVolume]);

  // ---------------------------------------------------------------- actions

  const lengthOf = (clip) => clipLength(clip, durations[clip.path], total);

  const split = () => {
    if (!doc) return;
    if (selection?.type === "clip") {
      const clip = doc.clips.find((c) => c.id === selection.id);
      const result = clip && splitClip(doc, clip.id, time, durations[clip.path], total);
      if (result) commit(result.doc);
    } else if (selection?.type === "line") {
      const result = splitLine(doc, selection.id, time);
      if (result) commit(result.doc);
    } else {
      const result = splitScene(doc, time, total);
      if (result) {
        commit(result.doc);
        setSelection({ type: "scene", index: result.index });
      }
    }
  };

  const remove = () => {
    if (!doc || !selection) return;
    let next = null;
    if (selection.type === "scene") next = deleteScene(doc, selection.index);
    if (selection.type === "clip") next = deleteClip(doc, selection.id);
    if (selection.type === "line") next = deleteLine(doc, selection.id);
    if (next) {
      commit(next);
      setSelection(null);
    }
  };

  const actions = {
    split,
    remove,
    updateScene: (index, changes) => commit(updateScene(doc, index, changes)),
    updateClip: (id, changes) => commit(updateClip(doc, id, changes)),
    setLineText: (id, text) => commit(setLineText(doc, id, text)),
    setVoiceVolume: (v) => commit({ ...doc, voiceVolume: v }),
    replacePicture: async (index, file) => {
      try {
        const { path } = await upload(`/projects/${slug}/media-file`, [file], { fieldName: "file" });
        setHistory((h) => {
          version.current += 1;
          return { past: [...h.past, h.present].slice(-HISTORY), present: updateScene(h.present, index, { media: path }), future: [] };
        });
      } catch (err) {
        setSave({ state: "error", error: err.message });
      }
    },
  };

  // keyboard shortcuts (not while typing in a box)
  useEffect(() => {
    const onKey = (e) => {
      if (e.target.closest("input, textarea, select, [contenteditable]")) return;
      const mod = e.ctrlKey || e.metaKey;
      if (e.code === "Space") {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (mod && e.key.toLowerCase() === "z") {
        e.preventDefault();
        e.shiftKey ? redo() : undo();
      } else if (mod && e.key.toLowerCase() === "y") {
        e.preventDefault();
        redo();
      } else if (!mod && e.key.toLowerCase() === "s") {
        e.preventDefault();
        split();
      } else if (e.key === "Delete" || e.key === "Backspace") {
        e.preventDefault();
        remove();
      } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        const stepBy = e.shiftKey ? 1 : 1 / FPS;
        seek(time + (e.key === "ArrowLeft" ? -stepBy : stepBy));
      } else if (e.key === "Escape") {
        setSelection(null);
      } else if (e.key === "+" || e.key === "=") {
        setZoom((z) => Math.min(400, z * 1.25));
      } else if (e.key === "-") {
        setZoom((z) => Math.max(4, z / 1.25));
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // ---------------------------------------------------------------- page

  if (error) return <Notice tone="error">{error}</Notice>;
  if (!project.audio) return <Notice tone="warn">Add a voiceover first (step 1): the timeline is built around it.</Notice>;
  if (!doc) return <p className="text-slate-500">Loading the timeline…</p>;

  const saveLabel = { saved: "✓ Saved", unsaved: "Unsaved…", saving: "Saving…", error: "⚠ Not saved" }[save.state];

  return (
    <div ref={box} className="mt-6 space-y-3">
      {/* toolbar */}
      <div className="flex flex-wrap items-center gap-1 rounded-xl border border-slate-800 bg-slate-900/80 px-2 py-1">
        <IconButton label="Undo" shortcut="Ctrl+Z" onClick={undo} disabled={!history.past.length}>
          ↶
        </IconButton>
        <IconButton label="Redo" shortcut="Ctrl+Y" onClick={redo} disabled={!history.future.length}>
          ↷
        </IconButton>
        <span className="mx-1 h-5 w-px bg-slate-700" />
        <IconButton label="Split at the playhead" shortcut="S" onClick={split}>
          ✂ <span className="hidden sm:inline">Split</span>
        </IconButton>
        <IconButton label="Delete selected" shortcut="Delete" onClick={remove} disabled={!selection || selection.type === "voice"}>
          🗑 <span className="hidden sm:inline">Delete</span>
        </IconButton>
        <span className="mx-1 h-5 w-px bg-slate-700" />
        <IconButton label="Snap to edges and the playhead" onClick={() => setSnapping((s) => !s)}>
          <span className={snapping ? "text-sky-400" : ""}>🧲</span> <span className="hidden sm:inline">{snapping ? "Snap on" : "Snap off"}</span>
        </IconButton>
        <div className="ml-auto flex items-center gap-2">
          <IconButton label="Zoom out" shortcut="-" onClick={() => setZoom((z) => Math.max(4, z / 1.25))}>
            −
          </IconButton>
          <input type="range" min={Math.log(4)} max={Math.log(400)} step={0.01} value={Math.log(zoom ?? 40)} onChange={(e) => setZoom(Math.exp(Number(e.target.value)))} className="w-28 accent-sky-500" title="Zoom" />
          <IconButton label="Zoom in" shortcut="+" onClick={() => setZoom((z) => Math.min(400, z * 1.25))}>
            +
          </IconButton>
          <IconButton label="Fit the whole video" onClick={() => setZoom(Math.max(4, (box.current.clientWidth - HEAD - 60) / total))}>
            ⤢
          </IconButton>
          <span
            title={save.error}
            className={`ml-2 rounded-md px-2 py-1 text-xs ${save.state === "error" ? "bg-red-500/15 text-red-300" : save.state === "saved" ? "text-emerald-400" : "text-slate-400"}`}
          >
            {saveLabel}
          </span>
        </div>
      </div>
      {save.state === "error" && (
        <Notice tone="error">
          {save.error} <button onClick={undo} className="ml-2 underline">Undo the last change</button>
        </Notice>
      )}

      {/* player + inspector */}
      <div className="grid gap-3 lg:grid-cols-[1fr_300px]">
        <div className="flex flex-col justify-center rounded-xl border border-slate-800 bg-[radial-gradient(ellipse_at_center,_#1e293b_0%,_#020617_70%)] p-4">
          <PreviewPlayer project={project} doc={doc} time={time} playing={playing} aspect={aspect} styles={styles} durations={durations} maxHeight={aspect === "9:16" ? 420 : 340} />
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <button onClick={() => seek(0)} title="To the start" className="text-slate-400 hover:text-white">
              ⏮
            </button>
            <button
              onClick={() => setPlaying((p) => !p)}
              title="Play / pause (Space)"
              className="flex h-10 w-10 items-center justify-center rounded-full bg-white text-slate-900 shadow-lg transition hover:scale-105"
            >
              {playing ? "❚❚" : "▶"}
            </button>
            <span className="font-mono text-sm tabular-nums text-slate-300">
              {formatTime(time)} <span className="text-slate-600">/ {formatTime(total)}</span>
            </span>
            {project.formats.length > 1 && (
              <div className="ml-auto flex gap-1">
                {project.formats.map((f) => (
                  <button key={f} onClick={() => setAspect(f)} className={`rounded-md px-2 py-1 text-xs ${aspect === f ? "bg-slate-700 text-white" : "text-slate-400 hover:text-white"}`}>
                    {f}
                  </button>
                ))}
              </div>
            )}
            <span className="w-full text-[11px] text-slate-600 sm:ml-auto sm:w-auto">Quick preview · render for the exact look</span>
          </div>
          <audio ref={voice} src={`/api/projects/${slug}/files/${project.audio}`} preload="auto" onLoadedMetadata={(e) => (e.currentTarget.currentTime = time)} />
        </div>
        <aside className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <Inspector selection={selection} doc={doc} total={total} options={options} slug={slug} durations={durations} time={time} actions={actions} />
        </aside>
      </div>

      {zoom !== null && (
        <Timeline
          doc={doc}
          total={total}
          time={time}
          zoom={zoom}
          setZoom={setZoom}
          durations={durations}
          waves={waves}
          selection={selection}
          onSelect={setSelection}
          onSeek={seek}
          onDraft={setDraft}
          onCommit={commit}
          snapping={snapping}
          slug={slug}
          captionsOn={project.captions.enabled}
          voiceVolume={doc.voiceVolume}
        />
      )}
      <p className="text-xs text-slate-600">
        {doc.scenes.length} scenes · {doc.lines.length} captions · {doc.clips.length} sounds · total {formatTime(total)} ·{" "}
        {doc.clips.length ? `music ends at ${formatTime(Math.max(...doc.clips.map((c) => c.start + lengthOf(c))))}` : "no music yet"}
      </p>
    </div>
  );
}
