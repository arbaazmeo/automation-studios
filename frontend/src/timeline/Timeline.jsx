import { Eye, EyeOff, Image as ImageIcon, Layers, Lock, LockOpen, Mic, Music2, Sparkles, Volume2, VolumeX } from "lucide-react";
// The multi-track timeline. Tracks can be dragged into any order (by their names on
// the left) and locked. Drag a clip to move it, drag its edges to trim, drop pictures
// from the media panel, click the ruler to jump.
import { useEffect, useRef, useState } from "react";

import { timecode } from "../api.js";
import { EFFECT_TYPE } from "./FxGallery.jsx";
import { AUDIO_TRACKS } from "./model.js";
import { MEDIA_TYPE } from "./MediaBin.jsx";
import {
  clipLength, isVideo, lineEnd, lineStart, lineText, moveClip, moveCut, moveLine, moveOverlay, overlayEnd,
  sceneAt, sceneSpans, snap, snapPoints, swapScenes, trimClipEnd, trimClipStart, trimLine, trimOverlayEnd,
  trimOverlayStart, updateOverlay, moveEffect, trimEffectStart, trimEffectEnd, moveVoice, updateClip, updateEffect,
  moveText, settleLane, trimTextEnd, trimTextStart, updateText,
} from "./model.js";

export const HEAD = 172;
// every row needs its own name: tracks with several lanes have one row per lane
const rowId = (row) => (row.kind === "overlay" ? `overlay${row.layer}` : `${row.key}${row.lane ?? ""}`); // width of the track names column (px)
const PAD = 16; // space before 0:00 (px)
const EDGE = 7; // grab zone for trimming (px)
const GAP = 4;
const TRACK = {
  captions: { label: "Captions", icon: "T", height: 34 },
  effects: { label: "Effects", icon: <Sparkles className="h-3 w-3" />, height: 30 },
  text: { label: "Text", icon: "Aa", height: 32 },
  overlay: { label: "Overlay", icon: <Layers className="h-3 w-3" />, height: 46 },
  picture: { label: "Picture", icon: <ImageIcon className="h-3 w-3" />, height: 60 },
  voice: { label: "Voiceover", icon: <Mic className="h-3 w-3" />, height: 52 },
  music: { label: "Music", icon: <Music2 className="h-3 w-3" />, height: 46 },
  sfx: { label: "Sound FX", icon: <Volume2 className="h-3 w-3" />, height: 46 },
};

function tickStep(zoom) {
  for (const s of [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600]) if (s * zoom >= 80) return s;
  return 1200;
}

// Loudness bars, mirrored around the middle like a sound editor
export function Wave({ wave, from = 0, length, loop, fileDuration, width, height, color }) {
  if (!wave || width < 4 || !length) return null;
  const bars = Math.max(1, Math.floor(width / 2));
  const mid = height / 2;
  let d = "";
  for (let b = 0; b < bars; b++) {
    let a = from + (b / bars) * length;
    let z = from + ((b + 1) / bars) * length;
    if (loop && fileDuration) {
      a %= fileDuration;
      z = a + length / bars;
    }
    const i0 = Math.floor(a * wave.per_second);
    const i1 = Math.max(i0 + 1, Math.floor(z * wave.per_second));
    let peak = 0;
    for (let i = i0; i < i1 && i < wave.peaks.length; i++) peak = Math.max(peak, wave.peaks[i]);
    const h = Math.max(0.6, (peak / 100) * mid * 0.92);
    d += `M${b * 2},${(mid - h).toFixed(1)}h1.4v${(h * 2).toFixed(1)}h-1.4z`;
  }
  return (
    <svg width={width} height={height} className="pointer-events-none absolute inset-0">
      <line x1="0" x2={width} y1={mid} y2={mid} stroke={color} strokeOpacity="0.35" />
      <path d={d} fill={color} />
    </svg>
  );
}

export default function Timeline({
  doc, total, time, zoom, setZoom, durations, waves, selection, onSelect, onSeek, onDraft, onCommit, snapping, slug,
  captionsOn, voiceVolume, order, onReorder, locked, onLock, onDropMedia, height: areaHeight, cuts = [],
  effectNames = {}, onDropEffect, voiceStart = 0, voiceLength = total, hidden = [], onToggleHidden,
  heights = {}, onResizeTrack, coverUrl, onEditCover,
}) {
  const scroller = useRef(null);
  const names = useRef(null);
  const rowsBox = useRef(null);
  const drag = useRef(null);
  const [guide, setGuide] = useState(null);
  const [ghost, setGhost] = useState(null);
  const [dragTrack, setDragTrack] = useState(null);
  const [dropRow, setDropRow] = useState(null);
  const [dragGroup, setDragGroup] = useState(null); // while dragging: show one more empty lane
  const [frozen, setFrozen] = useState(null); // the rows stay put while you drag
  const width = total * zoom + PAD * 2 + 160;
  const lengthOf = (clip) => clipLength(clip, durations[clip.path], total);
  const x = (t) => PAD + t * zoom;

  // rows, top to bottom. Overlays, effects and sounds can stack on several lanes
  // (overlays: highest layer on top); while you drag one, an empty lane appears too.
  const layout = frozen ?? doc;
  const most = (items, field) => Math.max(0, ...items.map((i) => i[field] ?? 0));
  const extra = (group) => (dragGroup === group ? 1 : 0);
  const height = (key, kind) => heights[key] ?? TRACK[kind].height;
  const rows = [];
  for (const key of order) {
    // the extra lane shown while dragging is a thin strip, so nothing jumps under the mouse
    const NEW = { height: 16, label: "+ new lane", fresh: true };
    if (key === "overlays") {
      const used = most(layout.overlays, "layer");
      const top = used + extra("overlays");
      for (let layer = top; layer >= 0; layer--) {
        const label = used ? `Overlay ${layer + 1}` : "Overlay";
        rows.push({ key, kind: "overlay", layer, ...TRACK.overlay, height: height(key, "overlay"), label, ...(layer > used ? NEW : {}) });
      }
    } else if (key === "effects" || key === "music" || key === "sfx" || key === "text") {
      const items = key === "effects" ? layout.effects : key === "text" ? layout.texts : layout.clips.filter((c) => c.kind === key);
      const used = most(items, "lane");
      const count = used + extra(key === "effects" ? "effects" : key === "text" ? "text" : "audio");
      for (let lane = 0; lane <= count; lane++) {
        const label = used ? `${TRACK[key].label} ${lane + 1}` : TRACK[key].label;
        rows.push({ key, kind: key, lane, ...TRACK[key], height: height(key, key), label, ...(lane > used ? NEW : {}) });
      }
    } else rows.push({ key, kind: key, ...TRACK[key], height: height(key, key) });
  }
  let y = 0;
  for (const row of rows) {
    row.top = y;
    y += row.height + GAP;
  }
  const rowsHeight = y;

  const timeAt = (clientX) => {
    const box = scroller.current.getBoundingClientRect();
    return Math.max(0, Math.min(total, (clientX - box.left + scroller.current.scrollLeft - PAD) / zoom));
  };
  const rowAt = (clientY) => {
    const top = rowsBox.current.getBoundingClientRect().top;
    return rows.find((r) => clientY - top >= r.top && clientY - top < r.top + r.height + GAP);
  };

  // Ctrl + mouse wheel zooms around the mouse
  useEffect(() => {
    const el = scroller.current;
    const onWheel = (e) => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      const t = timeAt(e.clientX);
      const next = Math.max(4, Math.min(400, zoom * (e.deltaY < 0 ? 1.2 : 1 / 1.2)));
      setZoom(next);
      requestAnimationFrame(() => {
        el.scrollLeft = PAD + t * next - (e.clientX - el.getBoundingClientRect().left);
      });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  });

  // Keep the playhead in view while playing
  useEffect(() => {
    const el = scroller.current;
    if (!el) return;
    const px = x(time);
    if (px < el.scrollLeft + 20 || px > el.scrollLeft + el.clientWidth - 60) el.scrollLeft = Math.max(0, px - 80);
  }, [time, zoom]);

  // ---------------------------------------------------------------- dragging clips

  // The playhead "stops" at every cut (where a picture, clip or overlay starts or ends),
  // like CapCut, so it's easy to see where one shot ends and the next begins
  function scrubTo(clientX) {
    const t = timeAt(clientX);
    if (!snapping) return t;
    const hit = snap(t, cuts, 10 / zoom);
    setGuide(hit.point);
    return hit.time;
  }

  function snapTo(t, skip) {
    if (!snapping) return { time: t, point: null };
    return snap(t, snapPoints(drag.current.base, total, time, lengthOf, skip), 8 / zoom);
  }

  const dragProps = (info, track) => ({
    onPointerDown: (e) => {
      if (e.button !== 0) return;
      e.stopPropagation();
      if (track && locked[track]) return info.select && onSelect(info.select);
      e.currentTarget.setPointerCapture(e.pointerId);
      drag.current = { ...info, x0: e.clientX, y0: e.clientY, base: doc, moved: false, last: null };
      if (info.kind === "scrub") onSeek(scrubTo(e.clientX));
    },
    onPointerMove: (e) => {
      const d = drag.current;
      if (!d) return;
      if (d.kind === "scrub") return onSeek(scrubTo(e.clientX));
      const dx = e.clientX - d.x0;
      const vertical = ["ov-move", "ef-move", "clip-move", "tx-move"].includes(d.kind) && Math.abs(e.clientY - d.y0) > 4;
      if (!d.moved && Math.abs(dx) < 4 && !vertical) return;
      d.moved = true;
      const dt = dx / zoom;
      const base = d.base;
      let next = null;
      let point = null;
      if (!d.grouped) {
        d.grouped = true;
        const group = { "ov-move": "overlays", "ef-move": "effects", "clip-move": "audio", "tx-move": "text" }[d.kind];
        if (group) {
          setDragGroup(group);
          setFrozen(base);
        }
      }
      if (d.kind === "voice-move") {
        let s = (base.voiceStart ?? 0) + dt;
        const a = snapTo(s, {});
        if (a.point !== null) [s, point] = [a.time, a.point];
        next = moveVoice(base, s);
      } else if (d.kind === "cut") {
        ({ time: d.t, point } = snapTo(base.scenes[d.index].start + dt, { scene: d.index }));
        next = moveCut(base, d.index, d.t, total);
      } else if (d.kind === "scene") {
        const target = sceneAt(base.scenes, timeAt(e.clientX));
        d.target = target;
        setGhost({ index: d.index, target });
      } else if (d.kind.startsWith("clip")) {
        const clip = base.clips.find((c) => c.id === d.id);
        const len = lengthOf(clip);
        const skip = { clip: d.id };
        if (d.kind === "clip-move") {
          let s = clip.start + dt;
          const a = snapTo(s, skip);
          const b = snapTo(s + len, skip);
          if (a.point !== null) [s, point] = [a.time, a.point];
          else if (b.point !== null) [s, point] = [b.time - len, b.point];
          next = moveClip(base, d.id, s, total);
          // drop it on another lane, or on the other sound track (music ↔ sound effects)
          const row = rowAt(e.clientY);
          if (next && (row?.kind === "music" || row?.kind === "sfx") && (row.kind !== clip.kind || row.lane !== (clip.lane ?? 0))) {
            next = updateClip(next, d.id, { kind: row.kind, lane: row.lane });
          }
        } else if (d.kind === "clip-start") {
          const a = snapTo(clip.start + dt, skip);
          point = a.point;
          next = trimClipStart(base, d.id, a.time, durations[clip.path], total);
        } else {
          const a = snapTo(clip.start + len + dt, skip);
          point = a.point;
          next = trimClipEnd(base, d.id, a.time, durations[clip.path], total);
        }
      } else if (d.kind.startsWith("ov")) {
        const o = base.overlays.find((v) => v.id === d.id);
        const skip = { overlay: d.id };
        if (d.kind === "ov-move") {
          let s = o.start + dt;
          const a = snapTo(s, skip);
          const b = snapTo(s + o.duration, skip);
          if (a.point !== null) [s, point] = [a.time, a.point];
          else if (b.point !== null) [s, point] = [b.time - o.duration, b.point];
          next = moveOverlay(base, d.id, s, total);
          const row = rowAt(e.clientY);
          if (next && row?.kind === "overlay" && row.layer !== o.layer) next = updateOverlay(next, d.id, { layer: row.layer });
        } else if (d.kind === "ov-start") {
          const a = snapTo(o.start + dt, skip);
          point = a.point;
          next = trimOverlayStart(base, d.id, a.time, durations[o.media]);
        } else {
          const a = snapTo(overlayEnd(o) + dt, skip);
          point = a.point;
          next = trimOverlayEnd(base, d.id, a.time, durations[o.media], total);
        }
      } else if (d.kind.startsWith("ef")) {
        const fx = base.effects.find((v) => v.id === d.id);
        const skip = { effect: d.id };
        const end = fx.start + fx.duration;
        if (d.kind === "ef-move") {
          let s = fx.start + dt;
          const a = snapTo(s, skip);
          const b = snapTo(s + fx.duration, skip);
          if (a.point !== null) [s, point] = [a.time, a.point];
          else if (b.point !== null) [s, point] = [b.time - fx.duration, b.point];
          next = moveEffect(base, d.id, s, total);
          const row = rowAt(e.clientY);
          if (next && row?.kind === "effects" && row.lane !== (fx.lane ?? 0)) next = updateEffect(next, d.id, { lane: row.lane });
        } else if (d.kind === "ef-start") {
          const a = snapTo(fx.start + dt, skip);
          point = a.point;
          next = trimEffectStart(base, d.id, a.time);
        } else {
          const a = snapTo(end + dt, skip);
          point = a.point;
          next = trimEffectEnd(base, d.id, a.time, total);
        }
      } else if (d.kind.startsWith("tx")) {
        const tx = base.texts.find((v) => v.id === d.id);
        const skip = { text: d.id };
        if (d.kind === "tx-move") {
          let s = tx.start + dt;
          const a = snapTo(s, skip);
          const b = snapTo(s + tx.duration, skip);
          if (a.point !== null) [s, point] = [a.time, a.point];
          else if (b.point !== null) [s, point] = [b.time - tx.duration, b.point];
          next = moveText(base, d.id, s, total);
          const row = rowAt(e.clientY);
          if (next && row?.kind === "text" && row.lane !== (tx.lane ?? 0)) next = updateText(next, d.id, { lane: row.lane });
        } else if (d.kind === "tx-start") {
          const a = snapTo(tx.start + dt, skip);
          point = a.point;
          next = trimTextStart(base, d.id, a.time);
        } else {
          const a = snapTo(tx.start + tx.duration + dt, skip);
          point = a.point;
          next = trimTextEnd(base, d.id, a.time, total);
        }
      } else if (d.kind.startsWith("line")) {
        const line = base.lines.find((l) => l.id === d.id);
        const skip = { line: d.id };
        if (d.kind === "line-move") {
          const a = snapTo(lineStart(line) + dt, skip);
          point = a.point;
          next = moveLine(base, d.id, a.time, total);
        } else {
          const edge = d.kind === "line-start" ? "start" : "end";
          const a = snapTo((edge === "start" ? lineStart(line) : lineEnd(line)) + dt, skip);
          point = a.point;
          next = trimLine(base, d.id, edge, a.time, total);
        }
      }
      setGuide(point);
      if (next) {
        d.last = next;
        onDraft(next);
      }
    },
    onPointerUp: () => {
      const d = drag.current;
      drag.current = null;
      setGuide(null);
      setGhost(null);
      setDragGroup(null);
      setFrozen(null);
      if (!d || d.kind === "scrub") return;
      if (!d.moved) return d.select && onSelect(d.select);
      if (d.kind === "scene") {
        if (d.target !== undefined && d.target !== d.index) {
          onCommit(swapScenes(d.base, d.index, d.target));
          onSelect({ type: "scene", index: d.target });
        }
        return;
      }
      onDraft(null);
      // dropped or stretched over something on the same lane: it moves to a free lane
      const group = { clip: "clips", ov: "overlays", ef: "effects", tx: "texts" }[d.kind.split("-")[0]];
      if (d.last) onCommit(group ? settleLane(d.last, group, d.id, group === "clips" ? lengthOf : undefined) : d.last);
      if (d.select) onSelect(d.select);
    },
  });

  const isSelected = (type, key) => selection && selection.type === type && (selection.id ?? selection.index) === key;

  // ---------------------------------------------------------------- dropping media from the panel

  const mediaDrop = (row) => ({
    onDragOver: (e) => {
      const wanted = row.kind === "effects" ? EFFECT_TYPE : MEDIA_TYPE;
      if (!e.dataTransfer.types.includes(wanted) || locked[row.key]) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "copy";
      setDropRow(rowId(row));
    },
    onDragLeave: () => setDropRow(null),
    onDrop: (e) => {
      setDropRow(null);
      if (row.kind === "text") {
      return doc.texts.filter((tx) => (tx.lane ?? 0) === row.lane).map((tx) => {
        const w = Math.max(6, tx.duration * zoom);
        const select = { type: "text", id: tx.id };
        return (
          <div
            key={tx.id}
            {...dragProps({ kind: "tx-move", id: tx.id, select }, row.key)}
            className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-amber-300/60 bg-gradient-to-r from-amber-600/80 to-orange-600/80 active:cursor-grabbing ${isSelected("text", tx.id) ? "ring-2 ring-white" : ""}`}
            style={{ left: x(tx.start), width: w }}
            title={`${tx.text} · ${timecode(tx.start)} – ${timecode(tx.start + tx.duration)}`}
          >
            <span className="pointer-events-none block truncate px-2 pt-1.5 text-[11px] font-semibold text-white">Aa {tx.text.replace(/\n/g, " ")}</span>
            <div {...dragProps({ kind: "tx-start", id: tx.id, select }, row.key)} className="absolute inset-y-0 left-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
            <div {...dragProps({ kind: "tx-end", id: tx.id, select }, row.key)} className="absolute inset-y-0 right-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
          </div>
        );
      });
    }
    if (row.kind === "effects") {
        const fx = e.dataTransfer.getData(EFFECT_TYPE);
        if (fx) {
          e.preventDefault();
          onDropEffect(JSON.parse(fx).kind, timeAt(e.clientX));
        }
        return;
      }
      const raw = e.dataTransfer.getData(MEDIA_TYPE);
      if (!raw) return;
      e.preventDefault();
      onDropMedia(JSON.parse(raw), row.kind === "picture" ? "picture" : "overlay", timeAt(e.clientX), row.layer);
    },
  });

  // ---------------------------------------------------------------- drawing

  const step = tickStep(zoom);
  const ticks = [];
  for (let t = 0; t <= total + 1e-6; t += step) ticks.push(t);
  const spans = sceneSpans(doc.scenes, total);

  const clipBlock = (clip, row) => {
    const len = lengthOf(clip);
    const w = Math.max(6, len * zoom);
    const music = clip.kind === "music";
    return (
      <div
        key={clip.id}
        {...dragProps({ kind: "clip-move", id: clip.id, select: { type: "clip", id: clip.id } }, row.key)}
        className={`group absolute top-0 h-full cursor-grab overflow-hidden rounded-md border active:cursor-grabbing ${
          music ? "border-sky-400/50 bg-sky-950/80" : "border-amber-400/50 bg-amber-950/80"
        } ${isSelected("clip", clip.id) ? "ring-2 ring-white" : ""}`}
        style={{ left: x(clip.start), width: w }}
        title={`${clip.name || clip.path} · ${timecode(clip.start)} – ${timecode(clip.start + len)}`}
      >
        <Wave wave={waves[clip.path]} from={clip.offset} length={len} loop={clip.loop} fileDuration={durations[clip.path]} width={w} height={row.height - 2} color={music ? "#38bdf8" : "#fbbf24"} />
        <span className="pointer-events-none relative inline-block max-w-full truncate rounded-br bg-black/50 px-1.5 text-[10px] font-medium text-white">
          {clip.loop && music ? "⟳ " : ""}
          {clip.name || clip.path.split("/").pop()}
        </span>
        <div {...dragProps({ kind: "clip-start", id: clip.id, select: { type: "clip", id: clip.id } }, row.key)} className="absolute inset-y-0 left-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
        <div {...dragProps({ kind: "clip-end", id: clip.id, select: { type: "clip", id: clip.id } }, row.key)} className="absolute inset-y-0 right-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
      </div>
    );
  };

  const rowContent = (row) => {
    if (row.kind === "picture") {
      return spans.map((span) => {
        const scene = doc.scenes[span.index];
        const w = Math.max(4, (span.end - span.start) * zoom);
        const url = scene.media && !isVideo(scene.media) ? `/api/projects/${slug}/files/${scene.media}` : null;
        const target = ghost && ghost.target === span.index && ghost.index !== span.index;
        return (
          <div
            key={span.index}
            {...dragProps({ kind: "scene", index: span.index, select: { type: "scene", index: span.index } }, row.key)}
            className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-slate-600 bg-slate-800 active:cursor-grabbing ${
              isSelected("scene", span.index) ? "ring-2 ring-white" : ""
            } ${target ? "ring-2 ring-fuchsia-400" : ""} ${ghost?.index === span.index ? "opacity-50" : ""}`}
            style={{ left: x(span.start), width: w, backgroundImage: url ? `url("${url}")` : undefined, backgroundSize: "auto 100%", backgroundRepeat: "repeat-x" }}
            title={`Scene ${span.index + 1} · ${timecode(span.start)} – ${timecode(span.end)}${scene.text ? ` · ${scene.text}` : ""}`}
          >
            {scene.media && isVideo(scene.media) && <video src={`/api/projects/${slug}/files/${scene.media}#t=0.5`} muted preload="metadata" className="pointer-events-none h-full w-auto" />}
            <span className="pointer-events-none absolute left-1 top-1 rounded bg-black/70 px-1.5 text-[10px] font-semibold text-white">{span.index + 1}</span>
            {span.index > 0 && scene.transition !== "cut" && <span className="pointer-events-none absolute bottom-1 left-1 rounded bg-fuchsia-600/80 px-1 text-[9px] text-white" title={scene.transition}>⇄</span>}
            {span.index > 0 && <div {...dragProps({ kind: "cut", index: span.index, select: { type: "scene", index: span.index } }, row.key)} className="absolute inset-y-0 left-0 z-10 cursor-ew-resize hover:bg-white/40" style={{ width: EDGE }} />}
            {span.index < spans.length - 1 && (
              <div {...dragProps({ kind: "cut", index: span.index + 1, select: { type: "scene", index: span.index } }, row.key)} className="absolute inset-y-0 right-0 z-10 cursor-ew-resize hover:bg-white/40" style={{ width: EDGE }} />
            )}
          </div>
        );
      });
    }
    if (row.kind === "overlay") {
      return doc.overlays
        .filter((o) => o.layer === row.layer)
        .map((o) => {
          const w = Math.max(6, o.duration * zoom);
          const url = `/api/projects/${slug}/files/${o.media}`;
          const select = { type: "overlay", id: o.id };
          return (
            <div
              key={o.id}
              {...dragProps({ kind: "ov-move", id: o.id, select }, row.key)}
              className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-violet-400/50 bg-violet-950/80 active:cursor-grabbing ${isSelected("overlay", o.id) ? "ring-2 ring-white" : ""}`}
              style={{ left: x(o.start), width: w, backgroundImage: isVideo(o.media) ? undefined : `url("${url}")`, backgroundSize: "auto 100%", backgroundRepeat: "repeat-x" }}
              title={`${o.media.split("/").pop()} · ${timecode(o.start)} – ${timecode(overlayEnd(o))}`}
            >
              {isVideo(o.media) && <video src={`${url}#t=${o.offset + 0.3}`} muted preload="metadata" className="pointer-events-none h-full w-auto" />}
              <span className="pointer-events-none absolute left-1 top-1 max-w-[90%] truncate rounded bg-black/70 px-1.5 text-[10px] text-white">
                {o.visual?.chroma?.enabled ? "Chroma · " : ""}
                {o.media.split("/").pop()}
              </span>
              <div {...dragProps({ kind: "ov-start", id: o.id, select }, row.key)} className="absolute inset-y-0 left-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
              <div {...dragProps({ kind: "ov-end", id: o.id, select }, row.key)} className="absolute inset-y-0 right-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
            </div>
          );
        });
    }
    if (row.kind === "text") {
      return doc.texts.filter((tx) => (tx.lane ?? 0) === row.lane).map((tx) => {
        const w = Math.max(6, tx.duration * zoom);
        const select = { type: "text", id: tx.id };
        return (
          <div
            key={tx.id}
            {...dragProps({ kind: "tx-move", id: tx.id, select }, row.key)}
            className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-amber-300/60 bg-gradient-to-r from-amber-600/80 to-orange-600/80 active:cursor-grabbing ${isSelected("text", tx.id) ? "ring-2 ring-white" : ""}`}
            style={{ left: x(tx.start), width: w }}
            title={`${tx.text} · ${timecode(tx.start)} – ${timecode(tx.start + tx.duration)}`}
          >
            <span className="pointer-events-none block truncate px-2 pt-1.5 text-[11px] font-semibold text-white">Aa {tx.text.replace(/\n/g, " ")}</span>
            <div {...dragProps({ kind: "tx-start", id: tx.id, select }, row.key)} className="absolute inset-y-0 left-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
            <div {...dragProps({ kind: "tx-end", id: tx.id, select }, row.key)} className="absolute inset-y-0 right-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
          </div>
        );
      });
    }
    if (row.kind === "effects") {
      return doc.effects.filter((fx) => (fx.lane ?? 0) === row.lane).map((fx) => {
        const w = Math.max(6, fx.duration * zoom);
        const select = { type: "effect", id: fx.id };
        return (
          <div
            key={fx.id}
            {...dragProps({ kind: "ef-move", id: fx.id, select }, row.key)}
            className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-pink-400/60 bg-gradient-to-r from-pink-700/80 to-violet-700/80 active:cursor-grabbing ${isSelected("effect", fx.id) ? "ring-2 ring-white" : ""}`}
            style={{ left: x(fx.start), width: w }}
            title={`${effectNames[fx.kind] ?? fx.kind} · ${timecode(fx.start)} – ${timecode(fx.start + fx.duration)}`}
          >
            <span className="pointer-events-none block truncate px-2 pt-1.5 text-[11px] font-medium text-white">{effectNames[fx.kind] ?? fx.kind}</span>
            <div {...dragProps({ kind: "ef-start", id: fx.id, select }, row.key)} className="absolute inset-y-0 left-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
            <div {...dragProps({ kind: "ef-end", id: fx.id, select }, row.key)} className="absolute inset-y-0 right-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
          </div>
        );
      });
    }
    if (row.kind === "captions") {
      return doc.lines.map((line) => {
        const s = lineStart(line);
        const w = Math.max(6, (lineEnd(line) - s) * zoom);
        const select = { type: "line", id: line.id };
        return (
          <div
            key={line.id}
            {...dragProps({ kind: "line-move", id: line.id, select }, row.key)}
            className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-orange-400/50 bg-orange-700/60 active:cursor-grabbing ${isSelected("line", line.id) ? "ring-2 ring-white" : ""} ${captionsOn ? "" : "opacity-50"}`}
            style={{ left: x(s), width: w }}
            title={lineText(line)}
          >
            <span className="pointer-events-none block truncate px-2 pt-2 text-[11px] text-orange-50">{lineText(line)}</span>
            <div {...dragProps({ kind: "line-start", id: line.id, select }, row.key)} className="absolute inset-y-0 left-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
            <div {...dragProps({ kind: "line-end", id: line.id, select }, row.key)} className="absolute inset-y-0 right-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
          </div>
        );
      });
    }
    if (row.kind === "voice") {
      return (
        <div
          {...dragProps({ kind: "voice-move", select: { type: "voice" } }, row.key)}
          className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-emerald-400/50 bg-emerald-950/80 active:cursor-grabbing ${isSelected("voice", undefined) ? "ring-2 ring-white" : ""}`}
          style={{ left: x(voiceStart), width: voiceLength * zoom }}
          title="Voiceover · drag to move it (its captions move with it)"
        >
          <Wave wave={waves.voice} length={voiceLength} width={voiceLength * zoom} height={row.height - 2} color="#34d399" />
          <span className="pointer-events-none relative rounded-br bg-black/50 px-1.5 text-[10px] text-white">Voiceover</span>
        </div>
      );
    }
    return doc.clips.filter((c) => c.kind === row.kind && (c.lane ?? 0) === row.lane).map((c) => clipBlock(c, row));
  };

  return (
    <div className="flex h-full min-h-0 select-none bg-slate-950" style={{ height: areaHeight }}>
      {/* track names: drag one up or down to change the order */}
      <div ref={names} className="shrink-0 overflow-hidden border-r border-slate-800 bg-slate-900" style={{ width: HEAD }}>
        <div className="sticky top-0 z-10 h-7 border-b border-slate-800 bg-slate-900" />
        <div className="pt-2" style={{ height: rowsHeight + 40 }}>
          {rows.map((row, i) => {
            const id = rowId(row);
            const first = rows.findIndex((r) => r.key === row.key) === i;
            const audio = AUDIO_TRACKS.includes(row.key);
            const off = hidden.includes(row.key);
            return (
              <div
                key={id}
                draggable={first}
                onDragStart={(e) => {
                  e.dataTransfer.setData("application/x-studio-track", row.key);
                  setDragTrack(row.key);
                }}
                onDragEnd={() => setDragTrack(null)}
                onDragOver={(e) => {
                  if (!e.dataTransfer.types.includes("application/x-studio-track")) return;
                  e.preventDefault();
                  if (dragTrack && dragTrack !== row.key) onReorder(dragTrack, order.indexOf(row.key));
                }}
                className={`group flex items-center gap-1.5 px-2 text-xs text-slate-400 ${dragTrack === row.key ? "opacity-50" : ""} ${first ? "cursor-grab active:cursor-grabbing" : ""}`}
                style={{ height: row.height, marginBottom: GAP, position: "relative" }}
                title={first ? "Drag to move this track up or down" : undefined}
              >
                <span className={`-ml-1 w-2 text-[10px] text-slate-700 ${first ? "group-hover:text-slate-300" : "invisible"}`}>⋮</span>
                <span className="flex h-5 w-5 items-center justify-center rounded bg-slate-800 text-[11px] text-slate-300">{row.icon}</span>
                <span className={`min-w-0 flex-1 truncate ${row.kind === "picture" && coverUrl ? "sr-only" : ""}`}>{row.label}</span>
                {row.kind === "picture" && coverUrl && (
                  // the video's cover, like CapCut: click to change it
                  <button
                    type="button"
                    onClick={onEditCover}
                    draggable={false}
                    onDragStart={(e) => e.preventDefault()}
                    title="Edit the cover (the video's thumbnail)"
                    className="group/cover relative mr-auto shrink-0 overflow-hidden rounded-md ring-1 ring-slate-600 hover:ring-cyan-400"
                    style={{ height: Math.max(20, row.height - 10), width: Math.max(28, (row.height - 10) * 0.75) }}
                  >
                    <img src={coverUrl} alt="Cover" className="h-full w-full object-cover" />
                    <span className="absolute inset-x-0 bottom-0 bg-black/70 text-center text-[9px] font-semibold leading-3 text-white">Cover</span>
                    <span className="absolute inset-0 hidden items-center justify-center bg-black/50 text-xs text-white group-hover/cover:flex">✎</span>
                  </button>
                )}
                {row.kind === "captions" && !captionsOn && <span className="rounded bg-slate-800 px-1 text-[9px] uppercase">off</span>}
                {row.kind === "voice" && <span className="text-[10px] text-slate-500">{Math.round(voiceVolume * 100)}%</span>}
                {first && (
                  <button
                    type="button"
                    onClick={() => onToggleHidden(row.key)}
                    title={audio ? (off ? "Unmute track" : "Mute track (also in the export)") : off ? "Show track" : "Hide track (also in the export)"}
                    className={`rounded px-0.5 text-sm ${off ? "text-red-400" : "text-slate-500 hover:text-slate-200"}`}
                  >
                    {audio ? (off ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />) : off ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                  </button>
                )}
                {first && (
                  <button type="button" onClick={() => onLock(row.key)} title={locked[row.key] ? "Unlock track" : "Lock track (no accidental edits)"} className={`rounded px-0.5 ${locked[row.key] ? "text-amber-400" : "text-slate-600 hover:text-slate-300"}`}>
                    {locked[row.key] ? <Lock className="h-3.5 w-3.5" /> : <LockOpen className="h-3.5 w-3.5" />}
                  </button>
                )}
                {/* drag the bottom edge to make the track taller or shorter */}
                <div
                  onPointerDown={(e) => {
                    e.preventDefault();
                    e.stopPropagation();
                    const y0 = e.clientY;
                    const h0 = row.height;
                    const move = (ev) => onResizeTrack(row.key, Math.max(22, Math.min(160, h0 + ev.clientY - y0)));
                    const up = () => {
                      window.removeEventListener("pointermove", move);
                      window.removeEventListener("pointerup", up);
                    };
                    window.addEventListener("pointermove", move);
                    window.addEventListener("pointerup", up);
                  }}
                  className="absolute inset-x-0 -bottom-1 h-2 cursor-row-resize hover:bg-sky-500/40"
                  title="Drag to resize the track"
                />
              </div>
            );
          })}
        </div>
      </div>

      {/* the scrolling part */}
      <div
        ref={scroller}
        className="editor-scroll relative min-w-0 flex-1 overflow-auto"
        onScroll={() => names.current && (names.current.scrollTop = scroller.current.scrollTop)}
      >
        <div className="relative" style={{ width, height: rowsHeight + 40 }}>
          {/* ruler */}
          <div {...dragProps({ kind: "scrub" })} className="sticky top-0 z-20 h-7 border-b border-slate-800 bg-slate-900/95" style={{ cursor: "col-resize" }}>
            {ticks.map((t) => (
              <div key={t} className="absolute top-0 h-full border-l border-slate-700" style={{ left: x(t) }}>
                <span className="absolute left-1 top-1 font-mono text-[10px] text-slate-500">{timecode(t).slice(3, 8)}</span>
              </div>
            ))}
            {/* a small marker at every cut */}
            {cuts.map((c) => (
              <span
                key={`cut${c}`}
                className={`pointer-events-none absolute bottom-0 h-1.5 w-1.5 -translate-x-1/2 rotate-45 ${Math.abs(c - time) < 0.02 ? "bg-yellow-300" : "bg-slate-500"}`}
                style={{ left: x(c) }}
              />
            ))}
          </div>

          <div ref={rowsBox} className="relative pt-2" style={{ height: rowsHeight + 8 }}>
            {rows.map((row) => {
              const id = rowId(row);
              return (
                <div
                  key={id}
                  {...mediaDrop(row)}
                  className={`absolute inset-x-0 rounded ${dropRow === id ? "bg-sky-500/20 ring-1 ring-sky-400" : "bg-slate-900/50"} ${locked[row.key] ? "opacity-60" : ""} ${hidden.includes(row.key) ? "opacity-35 grayscale" : ""} ${row.fresh ? "border border-dashed border-sky-400/60 bg-sky-500/10" : ""}`}
                  style={{ top: row.top + 8, height: row.height }}
                  onPointerDown={(e) => {
                    if (e.target !== e.currentTarget) return;
                    onSelect(null);
                    onSeek(timeAt(e.clientX));
                  }}
                >
                  {rowContent(row)}
                  {row.kind === "text" && !doc.texts.length && (
                    <span className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-[11px] text-slate-600">Add titles from the Text tab on the left</span>
                  )}
                  {row.kind === "effects" && !doc.effects.length && (
                    <span className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-[11px] text-slate-600">Drag effects here (Effects tab on the left)</span>
                  )}
                  {row.kind === "overlay" && !doc.overlays.some((o) => o.layer === row.layer) && (
                    <span className="pointer-events-none absolute left-4 top-1/2 -translate-y-1/2 text-[11px] text-slate-600">Drag pictures or clips here to put them on top</span>
                  )}
                </div>
              );
            })}
          </div>

          {/* snap guide and playhead */}
          {guide !== null && <div className="pointer-events-none absolute top-7 z-20 w-px bg-yellow-300 shadow-[0_0_6px_#fde047]" style={{ left: x(guide), height: rowsHeight + 8 }} />}
          <div className="absolute top-0 z-30" style={{ left: x(time) - 7, height: rowsHeight + 40 }}>
            <div {...dragProps({ kind: "scrub" })} className="relative mt-1 h-4 w-3.5 rounded-sm bg-white shadow" style={{ cursor: "col-resize", clipPath: "polygon(0 0,100% 0,100% 65%,50% 100%,0 65%)" }} title="Drag to move through the video" />
            <div
              className={`pointer-events-none absolute left-[6px] top-5 w-0.5 ${cuts.some((c) => Math.abs(c - time) < 0.02) ? "bg-yellow-300" : "bg-white"}`}
              style={{ height: rowsHeight + 16 }}
            />
            {/* a wider, invisible strip: grab the playhead anywhere along the line */}
            <div {...dragProps({ kind: "scrub" })} className="absolute left-0 top-5 w-3.5" style={{ height: rowsHeight + 16, cursor: "col-resize" }} title="Drag to move through the video" />
          </div>
        </div>
      </div>
    </div>
  );
}
