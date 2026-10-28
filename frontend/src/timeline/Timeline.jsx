// The multi-track timeline: picture, captions, voice, music and sound effects.
// Drag a clip to move it, drag its edges to trim, click the ruler to jump.
import { useEffect, useRef, useState } from "react";

import { formatTime } from "../api.js";
import {
  clipLength, lineEnd, lineStart, lineText, moveClip, moveCut, moveLine, sceneAt, sceneSpans, snap,
  snapPoints, swapScenes, trimClipEnd, trimClipStart, trimLine,
} from "./model.js";

export const HEAD = 124; // width of the track names column (px)
const PAD = 16; // space before 0:00 (px)
const EDGE = 7; // grab zone for trimming (px)
const TRACKS = [
  { id: "picture", label: "Picture", icon: "▣", height: 64 },
  { id: "captions", label: "Captions", icon: "T", height: 38 },
  { id: "voice", label: "Voice", icon: "◉", height: 46 },
  { id: "music", label: "Music", icon: "♪", height: 42 },
  { id: "sfx", label: "Sound FX", icon: "✦", height: 42 },
];
const VIDEO = /\.(mp4|mov|mkv|webm|m4v)$/i;

function tickStep(zoom) {
  for (const s of [0.1, 0.25, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600]) if (s * zoom >= 64) return s;
  return 1200;
}

// Loudness bars of an audio file, from `from` seconds into it, `length` seconds long
function Wave({ wave, from = 0, length, loop, fileDuration, width, height, color }) {
  if (!wave || width < 4 || !length) return null;
  const bars = Math.max(1, Math.floor(width / 3));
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
    const h = Math.max(1, (peak / 100) * height * 0.85);
    d += `M${b * 3},${((height - h) / 2).toFixed(1)}h2v${h.toFixed(1)}h-2z`;
  }
  return (
    <svg width={width} height={height} className="pointer-events-none absolute inset-0">
      <path d={d} fill={color} />
    </svg>
  );
}

export default function Timeline({
  doc, total, time, zoom, setZoom, durations, waves, selection, onSelect, onSeek, onDraft, onCommit,
  snapping, slug, captionsOn, voiceVolume,
}) {
  const scroller = useRef(null);
  const drag = useRef(null);
  const [guide, setGuide] = useState(null);
  const [ghost, setGhost] = useState(null);
  const width = total * zoom + PAD * 2 + 120;
  const lengthOf = (clip) => clipLength(clip, durations[clip.path], total);
  const x = (t) => PAD + t * zoom;

  const timeAt = (clientX) => {
    const box = scroller.current.getBoundingClientRect();
    return Math.max(0, Math.min(total, (clientX - box.left + scroller.current.scrollLeft - PAD) / zoom));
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

  // ---------------------------------------------------------------- dragging

  function snapTo(t, skip) {
    if (!snapping) return { time: t, point: null };
    return snap(t, snapPoints(drag.current.base, total, time, lengthOf, skip), 8 / zoom);
  }

  const dragProps = (info) => ({
    onPointerDown: (e) => {
      if (e.button !== 0) return;
      e.stopPropagation();
      e.currentTarget.setPointerCapture(e.pointerId);
      drag.current = { ...info, x0: e.clientX, base: doc, moved: false, last: null };
      if (info.kind === "scrub") onSeek(timeAt(e.clientX));
    },
    onPointerMove: (e) => {
      const d = drag.current;
      if (!d) return;
      if (d.kind === "scrub") return onSeek(timeAt(e.clientX));
      const dx = e.clientX - d.x0;
      if (!d.moved && Math.abs(dx) < 4) return;
      d.moved = true;
      const dt = dx / zoom;
      const base = d.base;
      let next = null;
      let point = null;
      if (d.kind === "cut") {
        ({ time: d.t, point } = snapTo(base.scenes[d.index].start + dt, { scene: d.index }));
        next = moveCut(base, d.index, d.t, total);
      } else if (d.kind === "scene") {
        const target = sceneAt(base.scenes, timeAt(e.clientX));
        d.target = target;
        setGhost({ index: d.index, target, left: e.clientX });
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
        } else if (d.kind === "clip-start") {
          const a = snapTo(clip.start + dt, skip);
          point = a.point;
          next = trimClipStart(base, d.id, a.time, durations[clip.path], total);
        } else {
          const a = snapTo(clip.start + len + dt, skip);
          point = a.point;
          next = trimClipEnd(base, d.id, a.time, durations[clip.path], total);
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
      if (d.last) onCommit(d.last);
      if (d.select) onSelect(d.select);
    },
  });

  const isSelected = (type, key) => selection && selection.type === type && (selection.id ?? selection.index) === key;

  // ---------------------------------------------------------------- drawing

  const step = tickStep(zoom);
  const ticks = [];
  for (let t = 0; t <= total + 1e-6; t += step) ticks.push(t);
  const spans = sceneSpans(doc.scenes, total);
  const trackTop = {};
  let y = 0;
  for (const track of TRACKS) {
    trackTop[track.id] = y;
    y += track.height + 6;
  }
  const height = y;

  const clipBlock = (clip) => {
    const len = lengthOf(clip);
    const w = Math.max(6, len * zoom);
    const selected = isSelected("clip", clip.id);
    const music = clip.kind === "music";
    return (
      <div
        key={clip.id}
        {...dragProps({ kind: "clip-move", id: clip.id, select: { type: "clip", id: clip.id } })}
        className={`group absolute top-0 h-full cursor-grab overflow-hidden rounded-md border active:cursor-grabbing ${
          music ? "border-sky-400/40 bg-sky-500/20" : "border-amber-400/40 bg-amber-500/20"
        } ${selected ? "ring-2 ring-white" : ""}`}
        style={{ left: x(clip.start), width: w }}
        title={`${clip.name || clip.path} · ${formatTime(clip.start)}–${formatTime(clip.start + len)}`}
      >
        <Wave wave={waves[clip.path]} from={clip.offset} length={len} loop={clip.loop} fileDuration={durations[clip.path]} width={w} height={TRACKS[3].height - 2} color={music ? "#7dd3fc80" : "#fcd34d80"} />
        <span className="pointer-events-none relative block truncate px-2 pt-0.5 text-[11px] font-medium text-white drop-shadow">
          {clip.loop && music ? "⟳ " : ""}
          {clip.name || clip.path.split("/").pop()}
        </span>
        <div {...dragProps({ kind: "clip-start", id: clip.id, select: { type: "clip", id: clip.id } })} className="absolute inset-y-0 left-0 cursor-ew-resize bg-white/0 hover:bg-white/30" style={{ width: EDGE }} />
        <div {...dragProps({ kind: "clip-end", id: clip.id, select: { type: "clip", id: clip.id } })} className="absolute inset-y-0 right-0 cursor-ew-resize bg-white/0 hover:bg-white/30" style={{ width: EDGE }} />
      </div>
    );
  };

  return (
    <div className="flex select-none overflow-hidden rounded-xl border border-slate-800 bg-slate-950">
      {/* track names */}
      <div className="shrink-0 border-r border-slate-800 bg-slate-900/80" style={{ width: HEAD }}>
        <div className="h-7 border-b border-slate-800" />
        <div className="pt-2">
          {TRACKS.map((track) => (
            <div key={track.id} className="flex items-center gap-2 px-3 text-xs text-slate-400" style={{ height: track.height, marginBottom: 6 }}>
              <span className="flex h-5 w-5 items-center justify-center rounded bg-slate-800 text-[11px] text-slate-300">{track.icon}</span>
              <span className="truncate">{track.label}</span>
              {track.id === "captions" && !captionsOn && <span className="rounded bg-slate-800 px-1 text-[9px] uppercase">off</span>}
              {track.id === "voice" && <span className="ml-auto text-[10px] text-slate-500">{Math.round(voiceVolume * 100)}%</span>}
            </div>
          ))}
        </div>
      </div>

      {/* the scrolling part */}
      <div ref={scroller} className="relative min-w-0 flex-1 overflow-x-auto overflow-y-hidden">
        <div className="relative" style={{ width, height: height + 36 }}>
          {/* ruler */}
          <div {...dragProps({ kind: "scrub" })} className="sticky top-0 z-20 h-7 cursor-pointer border-b border-slate-800 bg-slate-900/95">
            {ticks.map((t) => (
              <div key={t} className="absolute top-0 h-full border-l border-slate-700" style={{ left: x(t) }}>
                <span className="absolute left-1 top-1 text-[10px] text-slate-500">{formatTime(t)}</span>
              </div>
            ))}
          </div>

          {/* tracks (clicking an empty spot moves the playhead there) */}
          <div className="relative pt-2" style={{ height: height + 8 }} onPointerDown={(e) => e.target === e.currentTarget && onSeek(timeAt(e.clientX))}>
            {TRACKS.map((track) => (
              <div
                key={track.id}
                className="absolute inset-x-0 rounded bg-slate-900/40"
                style={{ top: trackTop[track.id] + 8, height: track.height }}
                onPointerDown={(e) => {
                  if (e.target !== e.currentTarget) return;
                  onSelect(null);
                  onSeek(timeAt(e.clientX));
                }}
              >
                {track.id === "picture" &&
                  spans.map((span) => {
                    const scene = doc.scenes[span.index];
                    const w = Math.max(4, (span.end - span.start) * zoom);
                    const url = scene.media && !VIDEO.test(scene.media) ? `/api/projects/${slug}/files/${scene.media}` : null;
                    const target = ghost && ghost.target === span.index && ghost.index !== span.index;
                    return (
                      <div
                        key={span.index}
                        {...dragProps({ kind: "scene", index: span.index, select: { type: "scene", index: span.index } })}
                        className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-slate-600 bg-slate-800 active:cursor-grabbing ${
                          isSelected("scene", span.index) ? "ring-2 ring-white" : ""
                        } ${target ? "ring-2 ring-fuchsia-400" : ""} ${ghost?.index === span.index ? "opacity-50" : ""}`}
                        style={{
                          left: x(span.start),
                          width: w,
                          backgroundImage: url ? `url("${url}")` : undefined,
                          backgroundSize: "auto 100%",
                          backgroundRepeat: "repeat-x",
                        }}
                        title={`Scene ${span.index + 1} · ${formatTime(span.start)}–${formatTime(span.end)}${scene.text ? ` · ${scene.text}` : ""}`}
                      >
                        <span className="pointer-events-none absolute left-1 top-1 rounded bg-black/70 px-1.5 text-[10px] font-semibold text-white">
                          {span.index + 1}
                          {!url && scene.media ? " 🎬" : ""}
                        </span>
                        {span.index > 0 && scene.transition !== "cut" && (
                          <span className="pointer-events-none absolute bottom-1 left-1 rounded bg-fuchsia-600/80 px-1 text-[9px] text-white">⇄</span>
                        )}
                        {span.index > 0 && (
                          <div {...dragProps({ kind: "cut", index: span.index, select: { type: "scene", index: span.index } })} className="absolute inset-y-0 left-0 z-10 cursor-ew-resize hover:bg-white/40" style={{ width: EDGE }} />
                        )}
                        {span.index < spans.length - 1 && (
                          <div {...dragProps({ kind: "cut", index: span.index + 1, select: { type: "scene", index: span.index } })} className="absolute inset-y-0 right-0 z-10 cursor-ew-resize hover:bg-white/40" style={{ width: EDGE }} />
                        )}
                      </div>
                    );
                  })}

                {track.id === "captions" &&
                  doc.lines.map((line) => {
                    const s = lineStart(line);
                    const w = Math.max(6, (lineEnd(line) - s) * zoom);
                    return (
                      <div
                        key={line.id}
                        {...dragProps({ kind: "line-move", id: line.id, select: { type: "line", id: line.id } })}
                        className={`absolute top-0 h-full cursor-grab overflow-hidden rounded-md border border-fuchsia-400/40 bg-fuchsia-500/25 active:cursor-grabbing ${
                          isSelected("line", line.id) ? "ring-2 ring-white" : ""
                        } ${captionsOn ? "" : "opacity-50"}`}
                        style={{ left: x(s), width: w }}
                        title={lineText(line)}
                      >
                        <span className="pointer-events-none block truncate px-2 pt-2.5 text-[11px] text-fuchsia-50">{lineText(line)}</span>
                        <div {...dragProps({ kind: "line-start", id: line.id, select: { type: "line", id: line.id } })} className="absolute inset-y-0 left-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
                        <div {...dragProps({ kind: "line-end", id: line.id, select: { type: "line", id: line.id } })} className="absolute inset-y-0 right-0 cursor-ew-resize hover:bg-white/30" style={{ width: EDGE }} />
                      </div>
                    );
                  })}

                {track.id === "voice" && (
                  <div
                    onPointerDown={() => onSelect({ type: "voice" })}
                    className={`absolute top-0 h-full overflow-hidden rounded-md border border-emerald-400/40 bg-emerald-500/15 ${isSelected("voice", undefined) ? "ring-2 ring-white" : ""}`}
                    style={{ left: x(0), width: total * zoom }}
                  >
                    <Wave wave={waves.voice} length={total} width={total * zoom} height={track.height - 2} color="#6ee7b7b0" />
                  </div>
                )}

                {track.id === "music" && doc.clips.filter((c) => c.kind === "music").map(clipBlock)}
                {track.id === "sfx" && doc.clips.filter((c) => c.kind === "sfx").map(clipBlock)}
              </div>
            ))}
          </div>

          {/* snap guide and playhead */}
          {guide !== null && <div className="pointer-events-none absolute top-7 z-20 w-px bg-yellow-300" style={{ left: x(guide), height: height + 8 }} />}
          <div className="pointer-events-none absolute top-0 z-30" style={{ left: x(time) - 6, height: height + 36 }}>
            <div className="h-3 w-3 translate-x-[0.5px] rotate-45 rounded-sm bg-red-500" style={{ marginLeft: 0.5, marginTop: 12 }} />
            <div className="absolute left-1.5 top-4 w-0.5 bg-red-500" style={{ height: height + 20 }} />
          </div>
        </div>
      </div>
    </div>
  );
}
