import { Magnet, Maximize, Palette, Pause, Play, Scissors, SkipBack, Trash2, Upload } from "lucide-react";
// The editor workspace. It fills the whole window (only the project's step tabs stay
// on top): media on the left, player in the middle, settings on the right and the
// timeline below. Edits are instant, can be undone, and save by themselves.
import { useCallback, useEffect, useRef, useState } from "react";

import { api, timecode, upload } from "../api.js";
import { remember, store, usePreferredAspect } from "../aspect.js";
import { createMixer, setVolume } from "./audioGraph.js";
import Inspector from "./Inspector.jsx";
import CoverEditor from "../components/CoverEditor.jsx";
import ExportDialog from "../components/ExportDialog.jsx";
import LevelMeter from "./LevelMeter.jsx";
import MediaBin from "./MediaBin.jsx";
import {
  addOverlay, completeOrder, resetCaptionLook, sceneSpans, setCaptionLook, setWordLook,
  addEffect, deleteEffect, sceneAt, setTransition, splitEffect, updateEffect, moveVoice, toggleHidden,
  addText, deleteText, setTextLook, splitText, updateText, deleteClip, deleteLine, deleteOverlay, deleteScene, freeLane, freeLayer, fromProject,
  applyTheme, clearTheme, setStyle, clipLength, moveTrack, setLineText, splitClip, splitLine, splitOverlay, splitScene, toPayload, updateClip, updateOverlay, updateScene,
} from "./model.js";
import { PLATFORMS } from "./PlatformOverlay.jsx";
import PreviewPlayer from "./PreviewPlayer.jsx";
import ThemePanel from "./ThemePanel.jsx";
import Timeline, { HEAD } from "./Timeline.jsx";
import { OVERLAY_VISUAL } from "./visual.js";

const HISTORY = 100;
const FPS = 30;
const RATIO_LABEL = { "16:9": "16:9 · YouTube", "9:16": "9:16 · Shorts / Reels / TikTok", "1:1": "1:1 · Square post" };

function ToolButton({ label, shortcut, children, ...props }) {
  return (
    <button
      type="button"
      title={shortcut ? `${label} (${shortcut})` : label}
      aria-label={label}
      {...props}
      className="flex h-8 min-w-8 items-center justify-center gap-1.5 rounded-md px-2 text-sm text-slate-300 transition hover:bg-slate-800 hover:text-white disabled:opacity-30 disabled:hover:bg-transparent"
    >
      {children}
    </button>
  );
}

// deep-merge visual changes ({ chroma: { intensity: 40 } } only changes the intensity)
function mergeVisual(visual, changes) {
  const next = { ...visual, ...changes };
  if (changes.chroma) next.chroma = { ...visual.chroma, ...changes.chroma };
  if (changes.adjust) next.adjust = { ...visual.adjust, ...changes.adjust };
  if (changes.mask) next.mask = { ...visual.mask, ...changes.mask };
  return next;
}

export default function TimelineEditor({ project: initial, onProjectChange, nav }) {
  const slug = initial.slug;
  const [project, setProject] = useState(initial);
  const [history, setHistory] = useState(null); // { past: [], present: doc, future: [] }
  const [draft, setDraft] = useState(null); // shown while dragging, not in history yet
  const [durations, setDurations] = useState({});
  const [waves, setWaves] = useState({});
  const [options, setOptions] = useState({ transitions: [], motions: [] });
  const [styles, setStyles] = useState([]);
  const [fonts, setFonts] = useState([]);
  const [effectCatalog, setEffectCatalog] = useState([]);
  const [textStyles, setTextStyles] = useState([]);
  const [captionScope, setCaptionScope] = useState("all");
  const [selection, setSelection] = useState(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [zoom, setZoom] = useState(null);
  const [snapping, setSnapping] = useState(true);
  const [aspect, setAspect] = usePreferredAspect(initial);
  const [platform, setPlatform] = useState("none");
  const [order, setOrder] = useState(() => completeOrder(remember(`tracks:${slug}`, null)));
  const [locked, setLocked] = useState(() => remember(`locks:${slug}`, {}));
  const [heights, setHeights] = useState(() => remember("trackHeights", {}));
  const [timelineHeight, setTimelineHeight] = useState(() => remember("timelineHeight", 300));
  const [showMedia, setShowMedia] = useState(() => remember("showMedia", true));
  const [save, setSave] = useState({ state: "saved", error: "" });
  const [exporting, setExporting] = useState(false);
  const [styling, setStyling] = useState(false); // the Style & theme panel (before exporting)
  useEffect(() => {
    if (selection) setStyling(false); // clicked something on the timeline: show its settings
  }, [selection]);
  const [editingCover, setEditingCover] = useState(false);
  const [coverVersion, setCoverVersion] = useState(() => Date.now());
  const [error, setError] = useState("");
  const hadWords = useRef(false);
  const voice = useRef(null);
  const playerBox = useRef(null);
  const timelineBox = useRef(null);
  const version = useRef(0);
  const mixer = useRef(null);
  if (!mixer.current) mixer.current = createMixer();

  const doc = draft ?? history?.present;
  const voiceLength = project.audio_duration ?? 0;
  const voiceStart = doc?.voiceStart ?? 0;
  const total = voiceLength + voiceStart; // the video lasts until the voiceover ends
  const hidden = doc?.hidden ?? [];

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
    api("/caption-fonts").then(setFonts).catch(() => {});
    api("/effects").then(setEffectCatalog).catch(() => {});
    api("/text-styles").then(setTextStyles).catch(() => {});
    return () => mixer.current?.close();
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

  const fit = () => timelineBox.current && total && setZoom(Math.max(4, Math.min(200, (timelineBox.current.clientWidth - HEAD - 80) / total)));
  useEffect(() => {
    if (zoom === null && history) fit();
  }, [total, zoom, history]);

  useEffect(() => store(`tracks:${slug}`, order), [order]);
  useEffect(() => store(`locks:${slug}`, locked), [locked]);
  useEffect(() => store("trackHeights", heights), [heights]);
  useEffect(() => store("showMedia", showMedia), [showMedia]);

  // ---------------------------------------------------------------- editing + saving

  const commit = useCallback((next) => {
    if (!next) return;
    setDraft(null);
    setHistory((h) => (next === h.present ? h : { past: [...h.past, h.present].slice(-HISTORY), present: next, future: [] }));
    version.current += 1;
  }, []);
  const undo = () => setHistory((h) => (h.past.length ? (version.current++, { past: h.past.slice(0, -1), present: h.past[h.past.length - 1], future: [h.present, ...h.future] }) : h));
  const redo = () => setHistory((h) => (h.future.length ? (version.current++, { past: [...h.past, h.present], present: h.future[0], future: h.future.slice(1) }) : h));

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
      setTime(Math.max(0, Math.min(total, t)));
    },
    [total],
  );

  // The editor's own clock: time moves on while playing (the voice may start later)
  const timeRef = useRef(0);
  timeRef.current = time;
  useEffect(() => {
    if (!playing) return undefined;
    mixer.current.resume();
    const from = timeRef.current >= total - 0.05 ? 0 : timeRef.current;
    const began = performance.now();
    let frame;
    const tick = () => {
      const t = from + (performance.now() - began) / 1000;
      if (t >= total) {
        setTime(total);
        setPlaying(false);
        return;
      }
      setTime(t);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing]);

  // The voiceover follows the clock, like the music clips do
  useEffect(() => {
    const el = voice.current;
    if (!el) return;
    const local = time - voiceStart;
    const inside = local >= 0 && local < voiceLength;
    setVolume(playing ? mixer.current : null, el, hidden.includes("voice") ? 0 : doc?.voiceVolume ?? 1);
    if (!playing || !inside) {
      if (!el.paused) el.pause();
      if (!playing && inside && Math.abs(el.currentTime - local) > 0.05) el.currentTime = local;
      return;
    }
    if (el.paused) {
      el.currentTime = local;
      el.play().catch(() => {});
    } else if (Math.abs(el.currentTime - local) > 0.25) el.currentTime = local;
  });

  // ---------------------------------------------------------------- actions

  const split = () => {
    if (!doc) return;
    const type = selection?.type;
    let result = null;
    if (type === "clip") {
      const clip = doc.clips.find((c) => c.id === selection.id);
      result = clip && splitClip(doc, clip.id, time, durations[clip.path], total);
    } else if (type === "line") result = splitLine(doc, selection.id, time);
    else if (type === "overlay") result = splitOverlay(doc, selection.id, time);
    else if (type === "effect") result = splitEffect(doc, selection.id, time);
    else if (type === "text") result = splitText(doc, selection.id, time);
    else {
      result = splitScene(doc, time, total);
      if (result) setSelection({ type: "scene", index: result.index });
    }
    if (result) commit(result.doc);
  };

  const remove = () => {
    if (!doc || !selection) return;
    const next = {
      scene: () => deleteScene(doc, selection.index),
      clip: () => deleteClip(doc, selection.id),
      line: () => deleteLine(doc, selection.id),
      overlay: () => deleteOverlay(doc, selection.id),
      effect: () => deleteEffect(doc, selection.id),
      text: () => deleteText(doc, selection.id),
    }[selection.type]?.();
    if (next) {
      commit(next);
      setSelection(null);
    }
  };

  const changeVisual = (target, changes, live) => {
    let next;
    if (target.type === "scene") next = updateScene(doc, target.index, { visual: mergeVisual(doc.scenes[target.index].visual, changes) });
    else {
      const o = doc.overlays.find((v) => v.id === target.id);
      next = updateOverlay(doc, target.id, { visual: mergeVisual(o.visual, changes) });
    }
    if (live) setDraft(next);
    else commit(next);
  };

  const placeOverlay = (item, at, layer) => {
    const result = addOverlay(doc, item.path, at, total, item.duration, OVERLAY_VISUAL);
    let next = result.doc;
    if (layer !== undefined) {
      const added = next.overlays.find((o) => o.id === result.id);
      const free = freeLayer(next.overlays, added.start, added.start + added.duration, added.id);
      next = updateOverlay(next, result.id, { layer: Math.max(layer, free === layer ? layer : free) });
    }
    if (item.duration) setDurations((d) => ({ ...d, [item.path]: item.duration }));
    commit(next);
    setSelection({ type: "overlay", id: result.id });
  };

  const usePicture = (index, item) => {
    if (item.duration) setDurations((d) => ({ ...d, [item.path]: item.duration }));
    commit(updateScene(doc, index, { media: item.path }));
    setSelection({ type: "scene", index });
  };

  // where a caption is: its line in the editor (lines are found by their first word)
  const lineOf = (word) => doc.lines.find((l) => l.words.some((w) => w.start === word.start && w.text === word.text));

  // The style fields a template brings to one caption (the box can only change for all)
  const TEMPLATE_KEYS = ["font", "size", "bold", "italic", "uppercase", "spacing", "color", "highlight", "accent", "outline_color", "outline", "shadow", "glow", "word_box", "word_box_color", "word_box_text", "animation"];

  const captionActions = {
    captionLook: (changes, live, lineId, mode) => {
      let next;
      if (mode === "reset") next = { ...doc, captions: { ...doc.captions, custom: {} } };
      else next = setCaptionLook(doc, changes, captionScope, lineId);
      if (!next) return;
      if (live) setDraft(next);
      else commit(next);
    },
    captionTemplate: (name, lineId) => {
      const template = styles.find((s) => s.name === name);
      if (!template) return;
      if (captionScope === "all") {
        // a new template replaces the look, but the caption stays where you put it
        const { pos_x, pos_y } = doc.captions.custom ?? {};
        const custom = pos_x != null ? { pos_x, pos_y } : {};
        commit({ ...doc, captions: { ...doc.captions, style: name, custom } });
      } else {
        const look = Object.fromEntries(TEMPLATE_KEYS.map((k) => [k, template[k]]));
        commit(setCaptionLook(doc, look, "this", lineId));
      }
    },
    resetCaption: (lineId) => commit(resetCaptionLook(doc, lineId)),
    wordLook: (lineId, index, changes) => commit(setWordLook(doc, lineId, index, changes)),
  };

  const dragCaption = (pos, live, firstWord) => {
    const line = lineOf(firstWord);
    if (!pos) {
      if (line) setSelection({ type: "line", id: line.id });
      return;
    }
    const thisOne = captionScope === "this" && line && selection?.type === "line" && selection.id === line.id;
    const next = setCaptionLook(doc, pos, thisOne ? "this" : "all", line?.id);
    if (!next) return;
    if (live) setDraft(next);
    else {
      commit(next);
      if (line) setSelection({ type: "line", id: line.id });
    }
  };

  // every place where something starts or ends: the playhead stops there
  const cuts = () => {
    const points = new Set([0, total]);
    for (const s of sceneSpans(doc.scenes, total)) points.add(Math.round(s.start * 1000) / 1000);
    for (const o of doc.overlays) {
      points.add(o.start);
      points.add(Math.min(total, o.start + o.duration));
    }
    return [...points].sort((a, b) => a - b);
  };
  const jumpCut = (direction) => {
    const list = cuts();
    const next = direction > 0 ? list.find((p) => p > time + 0.01) : [...list].reverse().find((p) => p < time - 0.01);
    if (next !== undefined) seek(next);
  };

  const addEffectAt = (kind, at) => {
    const result = addEffect(doc, kind, at, total);
    commit(result.doc);
    setSelection({ type: "effect", id: result.id });
  };
  // the scene whose transition the Transitions tab changes: the selected one, else the one at the playhead
  const transitionTarget = selection?.type === "scene" ? selection.index : doc ? sceneAt(doc.scenes, time) : 0;

  const addTextAt = (template) => {
    const result = addText(doc, template, time, total);
    commit(result.doc);
    setSelection({ type: "text", id: result.id });
  };
  const addStickerAt = async (id) => {
    try {
      const { path } = await api(`/projects/${slug}/stickers/${id}`, { method: "POST" });
      const result = addOverlay(doc, path, time, total, null, { ...OVERLAY_VISUAL, scale_x: 0.35, scale_y: 0.35 });
      commit(updateOverlay(result.doc, result.id, { anim_in: "pop", duration: Math.min(3, total - time) || 3 }));
      setSelection({ type: "overlay", id: result.id });
    } catch (err) {
      setSave({ state: "error", error: err.message });
    }
  };
  // a logo in the top-right corner, for the whole video, a little see-through
  const addLogo = (path) => {
    const result = addOverlay(doc, path, 0, total, null, { ...OVERLAY_VISUAL, scale_x: 0.16, scale_y: 0.16, x: 0.4, y: -0.38, opacity: 0.85 });
    const top = Math.max(0, ...doc.overlays.map((o) => o.layer)) + 1;
    commit(updateOverlay(result.doc, result.id, { duration: total, layer: Math.min(19, top) }));
    setSelection({ type: "overlay", id: result.id });
  };

  const actions = {
    ...captionActions,
    updateText: (id, changes) => commit(updateText(doc, id, changes)),
    textLook: (id, changes, live) => {
      const next = setTextLook(doc, id, changes);
      if (live) setDraft(next);
      else commit(next);
    },
    updateEffect: (id, changes, live) => {
      const next = updateEffect(doc, id, changes);
      if (live) setDraft(next);
      else commit(next);
    },
    split,
    remove,
    visual: changeVisual,
    updateScene: (index, changes) => commit(updateScene(doc, index, changes)),
    updateOverlay: (id, changes) => commit(updateOverlay(doc, id, changes)),
    updateClip: (id, changes) => commit(updateClip(doc, id, changes)),
    setLineText: (id, text) => commit(setLineText(doc, id, text)),
    setVoiceVolume: (v) => commit({ ...doc, voiceVolume: v }),
    setVoiceStart: (v) => commit(moveVoice(doc, v)),
    frameRatio: () => ({ "16:9": 16 / 9, "9:16": 9 / 16, "1:1": 1 })[aspect],
    replacePicture: async (target, file) => {
      try {
        const { path } = await upload(`/projects/${slug}/media-file`, [file], { fieldName: "file" });
        if (target.type === "scene") commit(updateScene(doc, target.index, { media: path }));
        else commit(updateOverlay(doc, target.id, { media: path, offset: 0 }));
      } catch (err) {
        setSave({ state: "error", error: err.message });
      }
    },
  };

  const addSound = async (choice) => {
    const body = choice.source === "builtin" ? { id: choice.sound.id, start: time } : { url: choice.track.url, title: choice.track.title, credit: choice.track.credit, kind: choice.kind ?? "music", start: time };
    try {
      const url = choice.source === "builtin" ? `/projects/${slug}/audio-clips/builtin` : `/projects/${slug}/audio-clips/library`;
      const saved = await api(url, { method: "POST", body });
      const known = new Set(doc.clips.map((c) => c.id));
      const added = saved.audio_clips.filter((c) => !known.has(c.id));
      const data = await api(`/projects/${slug}/timeline`);
      setDurations(data.durations);
      // a second sound at the same moment goes on its own lane, so both stay visible
      const len = (c) => clipLength(c, data.durations[c.path], total);
      const clips = [...doc.clips];
      for (const c of added) clips.push({ ...c, lane: freeLane(clips.filter((o) => o.kind === c.kind), c.start, c.start + len(c), null, "lane", len) });
      commit({ ...doc, clips });
      if (added[0]) setSelection({ type: "clip", id: added[0].id });
    } catch (err) {
      setSave({ state: "error", error: err.message });
    }
  };

  const chooseAspect = async (next) => {
    setAspect(next);
    setPlatform("none");
    if (!project.formats.includes(next)) {
      try {
        const changed = await api(`/projects/${slug}`, { method: "PATCH", body: { formats: [...project.formats, next] } });
        setProject((p) => ({ ...p, formats: changed.formats }));
        onProjectChange?.({ ...project, formats: changed.formats });
      } catch (err) {
        setSave({ state: "error", error: err.message });
      }
    }
  };

  // keyboard shortcuts (not while typing in a box)
  useEffect(() => {
    const onKey = (e) => {
      if (e.target.closest("input, textarea, select, [contenteditable]")) return;
      const mod = e.ctrlKey || e.metaKey;
      const key = e.key.toLowerCase();
      if (e.code === "Space") {
        e.preventDefault();
        setPlaying((p) => !p);
      } else if (mod && key === "z") {
        e.preventDefault();
        e.shiftKey ? redo() : undo();
      } else if (mod && key === "y") {
        e.preventDefault();
        redo();
      } else if (!mod && key === "s") {
        e.preventDefault();
        split();
      } else if (e.key === "Delete" || e.key === "Backspace") {
        e.preventDefault();
        remove();
      } else if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
        e.preventDefault();
        const by = e.shiftKey ? 1 : 1 / FPS;
        seek(time + (e.key === "ArrowLeft" ? -by : by));
      } else if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        e.preventDefault();
        jumpCut(e.key === "ArrowDown" ? 1 : -1); // like CapCut: ↑ previous cut, ↓ next cut
      } else if (e.key === "Escape") setSelection(null);
      else if (e.key === "+" || e.key === "=") setZoom((z) => Math.min(400, z * 1.25));
      else if (e.key === "-") setZoom((z) => Math.max(4, z / 1.25));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // drag the bar between the player and the timeline to resize them
  const startResize = (e) => {
    e.preventDefault();
    const y0 = e.clientY;
    const h0 = timelineHeight;
    const move = (ev) => setTimelineHeight(Math.max(160, Math.min(window.innerHeight - 260, h0 - (ev.clientY - y0))));
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      document.body.style.cursor = "";
      setTimelineHeight((h) => (store("timelineHeight", h), h));
    };
    document.body.style.cursor = "row-resize";
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  };

  // ---------------------------------------------------------------- page

  const saveLabel = { saved: "✓ Saved", unsaved: "Unsaved…", saving: "Saving…", error: "⚠ Not saved" }[save.state];
  const header = (
    <header className="flex h-12 shrink-0 items-center gap-3 border-b border-slate-800 bg-slate-950 px-3">
      <a href="#/projects" className="text-sm text-slate-400 hover:text-white" title="Back to projects">
        ←
      </a>
      <span className="max-w-[16rem] truncate text-sm font-semibold">{project.title}</span>
      <div className="min-w-0 flex-1 overflow-x-auto">{nav}</div>
      <span title={save.error} className={`rounded-md px-2 py-1 text-xs ${save.state === "error" ? "bg-red-500/15 text-red-300" : save.state === "saved" ? "text-emerald-400" : "text-slate-400"}`}>
        {saveLabel}
      </span>
      <button type="button" onClick={() => setStyling((on) => !on)} title="Style & theme: one-click looks for the whole video" className={`rounded-lg border px-3 py-1.5 text-sm ${styling ? "border-sky-400/60 bg-sky-400/15 text-sky-200" : "border-slate-700 text-slate-300 hover:border-slate-500"}`}>
        <Palette className="mr-1.5 inline h-4 w-4 align-[-3px]" />Style
      </button>
      {/* first the style & theme step (with the live player), then the export settings */}
      <button type="button" onClick={() => (styling ? setExporting(true) : setStyling(true))} className="rounded-lg bg-gradient-to-r from-sky-500 to-indigo-500 px-4 py-1.5 text-sm font-semibold text-white shadow hover:brightness-110">
        <Upload className="mr-1.5 inline h-4 w-4 align-[-3px]" />Export
      </button>
    </header>
  );

  if (error || !project.audio || !doc) {
    return (
      <div className="fixed inset-0 z-40 flex flex-col bg-slate-950 text-slate-100">
        {header}
        <div className="flex flex-1 items-center justify-center p-8 text-center text-slate-400">
          {error ? <p className="text-red-400">{error}</p> : !project.audio ? <p>Add a voiceover first (step 1): the timeline is built around it.</p> : <p>Loading the timeline…</p>}
        </div>
      </div>
    );
  }

  const platforms = PLATFORMS[aspect] ?? [];
  return (
    <div className="fixed inset-0 z-40 flex flex-col bg-slate-950 text-slate-100">
      {header}
      {save.state === "error" && (
        <div className="flex items-center gap-3 bg-red-500/15 px-4 py-1.5 text-sm text-red-200">
          ⚠ {save.error}
          <button type="button" onClick={undo} className="underline">
            Undo the last change
          </button>
        </div>
      )}

      {/* top: media · player · settings */}
      <div className="flex min-h-0 flex-1">
        {showMedia && (
          <aside className="w-[290px] shrink-0 border-r border-slate-800 bg-slate-900/40">
            <MediaBin
              slug={slug}
              canUse={selection?.type === "scene"}
              onAddOverlay={(item) => placeOverlay(item, time)}
              onUseForScene={(item) => selection?.type === "scene" && usePicture(selection.index, item)}
              onAddSound={addSound}
              fx={{
                aspect,
                time,
                onAddEffect: (kind) => addEffectAt(kind, time),
                onAddText: addTextAt,
                onAddSticker: addStickerAt,
                onAddLogo: addLogo,
                transitions: options.transitions,
                transitionTarget: transitionTarget > 0 ? transitionTarget : null,
                currentTransition: transitionTarget > 0 ? doc.scenes[transitionTarget]?.transition : null,
                onApplyTransition: (name) => commit(setTransition(doc, name, transitionTarget)),
                onApplyAllTransitions: (name) => commit(setTransition(doc, name)),
              }}
            />
          </aside>
        )}
        <section ref={playerBox} className="flex min-w-0 flex-1 flex-col bg-[#0b1020]">
          <div className="flex h-9 shrink-0 items-center justify-between border-b border-slate-800 px-3 text-xs text-slate-400">
            <button type="button" onClick={() => setShowMedia((s) => !s)} className="hover:text-white" title={showMedia ? "Hide the media panel" : "Show the media panel"}>
              {showMedia ? "◧ Hide media" : "◧ Show media"}
            </button>
            <span>Player</span>
            <label className="flex items-center gap-1.5">
              Preview on
              <select value={platform} onChange={(e) => setPlatform(e.target.value)} className="rounded border border-slate-700 bg-slate-900 px-1.5 py-0.5 text-xs text-slate-200">
                <option value="none">Off (clean)</option>
                {platforms.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="min-h-0 flex-1 p-3">
            <PreviewPlayer
              project={project}
              doc={doc}
              time={time}
              playing={playing}
              aspect={aspect}
              styles={styles}
              durations={durations}
              platform={platform}
              mixer={mixer.current}
              onCaptionDrag={playing ? null : dragCaption}
              textStyles={textStyles}
              selectedText={selection?.type === "text" ? selection.id : null}
              onTextDrag={
                playing
                  ? null
                  : (id, pos, live) => {
                      if (!pos) return setSelection({ type: "text", id });
                      const next = setTextLook(doc, id, pos);
                      if (live) setDraft(next);
                      else {
                        commit(next);
                        setSelection({ type: "text", id });
                      }
                    }
              }
              selectedLine={selection?.type === "line" ? selection.id : null}
            />
          </div>
          <div className="flex h-11 shrink-0 items-center gap-3 border-t border-slate-800 px-3">
            <span className="w-[13.5rem] font-mono text-sm tabular-nums">
              <span className="text-sky-400">{timecode(time)}</span>
              <span className="text-slate-600"> / {timecode(total)}</span>
            </span>
            <div className="flex flex-1 items-center justify-center gap-2">
              <ToolButton label="To the start" onClick={() => seek(0)}>
                <SkipBack className="h-4 w-4" />
              </ToolButton>
              <ToolButton label="Back 1 frame" shortcut="←" onClick={() => seek(time - 1 / FPS)}>
                ◂
              </ToolButton>
              <button type="button" onClick={() => setPlaying((p) => !p)} title="Play / pause (Space)" className="flex h-9 w-9 items-center justify-center rounded-full bg-white text-slate-900 shadow transition hover:scale-105">
                {playing ? <Pause className="h-4 w-4 fill-current" /> : <Play className="h-4 w-4 translate-x-px fill-current" />}
              </button>
              <ToolButton label="Forward 1 frame" shortcut="→" onClick={() => seek(time + 1 / FPS)}>
                ▸
              </ToolButton>
            </div>
            <select value={aspect} onChange={(e) => chooseAspect(e.target.value)} title="Video shape (it stays until you change it)" className="w-[13.5rem] rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs text-slate-200">
              {Object.entries(RATIO_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
            <ToolButton label="Full screen" onClick={() => playerBox.current?.requestFullscreen?.()}>
              <Maximize className="h-4 w-4" />
            </ToolButton>
          </div>
          <audio ref={voice} src={`/api/projects/${slug}/files/${project.audio}`} preload="auto" crossOrigin="anonymous" onLoadedMetadata={(e) => (e.currentTarget.currentTime = Math.max(0, time - voiceStart))} />
        </section>
        <aside className="editor-scroll w-[340px] shrink-0 overflow-y-auto border-l border-slate-800 bg-slate-900/60 p-4">
          {styling ? (
            <ThemePanel
              doc={doc}
              options={options}
              captionStyles={styles}
              onTheme={(theme) => commit(applyTheme(doc, theme))}
              onStyle={(changes) => commit(setStyle(doc, changes))}
              onClear={() => commit(clearTheme(doc))}
              onNext={() => setExporting(true)}
              onClose={() => setStyling(false)}
            />
          ) : (
          <Inspector
            selection={selection}
            doc={doc}
            total={total}
            options={options}
            slug={slug}
            durations={durations}
            time={time}
            actions={actions}
            captionKit={{ styles, fonts, textStyles, scope: captionScope, setScope: setCaptionScope }}
            effectCatalog={effectCatalog}
          />
          )}
        </aside>
      </div>

      {/* resize bar */}
      <div onPointerDown={startResize} className="group flex h-2 shrink-0 cursor-row-resize items-center justify-center border-y border-slate-800 bg-slate-900 hover:bg-sky-500/30" title="Drag to resize the timeline">
        <span className="h-0.5 w-10 rounded bg-slate-600 group-hover:bg-sky-300" />
      </div>

      {/* timeline */}
      <div ref={timelineBox} className="flex shrink-0 flex-col" style={{ height: timelineHeight }}>
        <div className="flex h-10 shrink-0 items-center gap-1 border-b border-slate-800 bg-slate-900/80 px-2">
          <ToolButton label="Undo" shortcut="Ctrl+Z" onClick={undo} disabled={!history.past.length}>
            ↶
          </ToolButton>
          <ToolButton label="Redo" shortcut="Ctrl+Y" onClick={redo} disabled={!history.future.length}>
            ↷
          </ToolButton>
          <span className="mx-1 h-5 w-px bg-slate-700" />
          <ToolButton label="Split at the playhead" shortcut="S" onClick={split}>
            <Scissors className="h-4 w-4" /> <span className="hidden text-xs xl:inline">Split</span>
          </ToolButton>
          <ToolButton label="Delete selected" shortcut="Delete" onClick={remove} disabled={!selection || selection.type === "voice"}>
            <Trash2 className="h-4 w-4" /> <span className="hidden text-xs xl:inline">Delete</span>
          </ToolButton>
          <span className="mx-1 h-5 w-px bg-slate-700" />
          <ToolButton label="Snap to edges and the playhead" onClick={() => setSnapping((s) => !s)}>
            <Magnet className={`h-4 w-4 ${snapping ? "text-sky-400" : "text-slate-500"}`} /> <span className="hidden text-xs xl:inline">{snapping ? "Snap on" : "Snap off"}</span>
          </ToolButton>
          <span className="ml-3 hidden text-[11px] text-slate-500 lg:inline">
            {doc.scenes.length} scenes · {doc.overlays.length} overlays · {doc.effects.length} effects · {doc.texts.length} texts · {doc.lines.length} captions · {doc.clips.length} sounds
          </span>
          <div className="ml-auto flex items-center gap-1">
            <ToolButton label="Zoom out" shortcut="-" onClick={() => setZoom((z) => Math.max(4, z / 1.25))}>
              −
            </ToolButton>
            <input type="range" min={Math.log(4)} max={Math.log(400)} step={0.01} value={Math.log(zoom ?? 40)} onChange={(e) => setZoom(Math.exp(Number(e.target.value)))} className="w-28 accent-sky-500" title="Zoom" />
            <ToolButton label="Zoom in" shortcut="+" onClick={() => setZoom((z) => Math.min(400, z * 1.25))}>
              +
            </ToolButton>
            <ToolButton label="Fit the whole video" onClick={fit}>
              ⤢
            </ToolButton>
          </div>
        </div>
        <div className="flex min-h-0 flex-1">
          <div className="min-w-0 flex-1">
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
                captionsOn={doc.captions?.enabled ?? project.captions.enabled}
                cuts={cuts()}
                effectNames={Object.fromEntries(effectCatalog.map((e) => [e.id, e.name]))}
                onDropEffect={addEffectAt}
                voiceVolume={doc.voiceVolume}
                voiceStart={voiceStart}
                voiceLength={voiceLength}
                hidden={hidden}
                onToggleHidden={(track) => commit(toggleHidden(doc, track))}
                heights={heights}
                onResizeTrack={(track, h) => setHeights((all) => ({ ...all, [track]: h }))}
                coverUrl={`/api/projects/${slug}/cover.png?aspect=${encodeURIComponent(aspect)}&v=${coverVersion}`}
                onEditCover={() => setEditingCover(true)}
                order={order}
                onReorder={(track, to) => setOrder((o) => moveTrack(o, track, to))}
                locked={locked}
                onLock={(track) => setLocked((l) => ({ ...l, [track]: !l[track] }))}
                onDropMedia={(item, where, at, layer) => (where === "picture" ? usePicture(doc.scenes.findLastIndex((s, i) => i === 0 || s.start <= at), item) : placeOverlay(item, at, layer))}
                height="100%"
              />
            )}
          </div>
          <LevelMeter mixer={mixer.current} playing={playing} height="100%" />
        </div>
      </div>
      {exporting && (
        <ExportDialog
          project={project}
          busy={save.state !== "saved"}
          coverVersion={coverVersion}
          onEditCover={() => setEditingCover(true)}
          onClose={() => setExporting(false)}
        />
      )}
      {editingCover && (
        <CoverEditor
          project={project}
          aspect={aspect}
          duration={total}
          playhead={time}
          onClose={() => setEditingCover(false)}
          onSaved={(saved) => {
            setProject((p) => ({ ...p, cover: saved.cover }));
            onProjectChange?.({ ...project, cover: saved.cover });
            setCoverVersion(Date.now());
            setEditingCover(false);
          }}
        />
      )}
    </div>
  );
}
