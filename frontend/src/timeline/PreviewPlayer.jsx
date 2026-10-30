// A live preview, drawn by the browser: no rendering needed, so every edit shows
// at once. It's close to the final video but not exact (FX and some transitions
// only appear in the rendered file).
import { useEffect, useMemo, useRef, useState } from "react";

import { setVolume } from "./audioGraph.js";
import ChromaCanvas from "./ChromaCanvas.jsx";
import { atmosphereLook, effectLook } from "./effectPreview.jsx";
import { maskStyle, overlayMotion } from "./maskShape.js";
import { clipLength, flattenWords, sceneSpans } from "./model.js";
import PlatformOverlay from "./PlatformOverlay.jsx";
import { effectiveLook } from "../components/CaptionLookEditor.jsx";
import { DEFAULT_VISUAL, OVERLAY_VISUAL, cssBlend, cssFilter, naturalSizes, resolveFit, tintStyle, vignetteStyle, withDefaults } from "./visual.js";

const AUTO = ["zoom-in", "pan-right", "zoom-out", "pan-left", "ken-burns", "diagonal-down"]; // as studio/effects.py
const FADE = 0.6; // seconds, as plan_render()
const VIDEO = /\.(mp4|mov|mkv|webm|m4v)$/i;
const RATIOS = { "16:9": 16 / 9, "9:16": 9 / 16, "1:1": 1 };

// An approximation of each camera motion as a CSS transform (p = 0 → 1 through the scene)
function motionTransform(motion, p, index) {
  const m = motion === "auto" ? AUTO[index % AUTO.length] : motion;
  const pan = (dx, dy) => `scale(1.18) translate(${dx * 7}%, ${dy * 7}%)`;
  switch (m) {
    case "zoom-in": return `scale(${1 + 0.15 * p})`;
    case "zoom-out": return `scale(${1.15 - 0.15 * p})`;
    case "zoom-in-fast": return `scale(${1 + 0.3 * p})`;
    case "zoom-out-fast": return `scale(${1.3 - 0.3 * p})`;
    case "slow-zoom": return `scale(${1 + 0.07 * p})`;
    case "pan-left": return pan(0.5 - p, 0);
    case "pan-right": return pan(p - 0.5, 0);
    case "pan-up": return pan(0, 0.5 - p);
    case "pan-down": return pan(0, p - 0.5);
    case "diagonal-down": return `scale(${1.12 + 0.06 * p}) translate(${(p - 0.5) * 6}%, ${(p - 0.5) * 6}%)`;
    case "diagonal-up": return `scale(${1.12 + 0.06 * p}) translate(${(0.5 - p) * 6}%, ${(0.5 - p) * 6}%)`;
    case "ken-burns": return `scale(${1.05 + 0.12 * p}) translate(${-3 * p}%, ${-2 * p}%)`;
    case "drift": return `scale(1.1) translate(${Math.sin(p * Math.PI * 2) * 2}%, ${Math.cos(p * Math.PI * 2) * 1.5}%)`;
    case "pulse": return `scale(${1.04 + 0.03 * Math.sin(p * Math.PI * 6)})`;
    case "shake": return `scale(1.08) translate(${Math.sin(p * 97) * 0.8}%, ${Math.cos(p * 83) * 0.8}%)`;
    default: return "none";
  }
}

// One picture or clip, drawn with its framing, size, place, colour and chroma key.
// `media` is the file, `local` the time inside it, `extra` the camera motion (scenes).
export function MediaLayer({ slug, media, visual, overlay = false, local = 0, playing = false, frame, fade = 1, extra = "none", label, speed = 1, motion = null }) {
  const v = withDefaults(visual, overlay ? OVERLAY_VISUAL : DEFAULT_VISUAL);
  const [natural, setNatural] = useState(null);
  const [source, setSource] = useState(null);
  const videoRef = useRef(null);
  const isVid = VIDEO.test(media ?? "");
  const url = media ? `/api/projects/${slug}/files/${media}` : null;

  // keep a clip in step with the playhead
  useEffect(() => {
    const el = videoRef.current;
    if (!el || !isVid) return;
    if (el.playbackRate !== speed) el.playbackRate = speed;
    if (playing) {
      if (el.paused) el.play().catch(() => {});
      if (Math.abs(el.currentTime - local) > 0.3) el.currentTime = local;
    } else {
      if (!el.paused) el.pause();
      if (Math.abs(el.currentTime - local) > 0.04) el.currentTime = local;
    }
  });

  if (!url) {
    return (
      <div className="absolute inset-0 flex items-center justify-center bg-slate-800 text-sm text-slate-500" style={{ opacity: fade }}>
        {label ?? "No picture"}
      </div>
    );
  }
  const frameRatio = frame.width / frame.height;
  const ratio = natural ? natural.w / natural.h : null;
  const fit = resolveFit(v.fit, ratio, frameRatio, overlay);
  let box = { width: frame.width, height: frame.height };
  if (overlay && fit === "fit" && ratio) {
    const k = Math.min(frame.width / natural.w, frame.height / natural.h);
    box = { width: natural.w * k, height: natural.h * k };
  }
  const objectFit = fit === "fill" ? "cover" : "contain";
  const filter = cssFilter(v);
  const onLoad = (e) => {
    const el = e.currentTarget;
    const w = el.videoWidth || el.naturalWidth;
    const h = el.videoHeight || el.naturalHeight;
    if (w && h) {
      setNatural({ w, h });
      naturalSizes.set(media, { w, h });
    }
    setSource(el);
  };
  const common = { className: "absolute inset-0 h-full w-full", style: { objectFit, filter, transform: extra } };
  const element = isVid ? (
    <video ref={videoRef} src={url} muted playsInline preload="auto" crossOrigin="anonymous" onLoadedData={onLoad} {...common} style={{ ...common.style, opacity: v.chroma.enabled ? 0 : 1 }} />
  ) : (
    <img src={url} alt="" draggable={false} onLoad={onLoad} {...common} style={{ ...common.style, opacity: v.chroma.enabled ? 0 : 1 }} />
  );
  const tint = tintStyle(v);
  const vignette = vignetteStyle(v);

  return (
    <div className="pointer-events-none absolute inset-0" style={{ opacity: v.opacity * fade * (motion?.opacity ?? 1), mixBlendMode: cssBlend(v), transform: motion?.transform }}>
      <div
        className="absolute left-1/2 top-1/2 overflow-hidden"
        style={{
          width: box.width,
          height: box.height,
          transform: `translate(-50%, -50%) translate(${v.x * frame.width}px, ${v.y * frame.height}px) rotate(${v.rotate}deg) scale(${v.scale_x}, ${v.scale_y})`,
          ...maskStyle(v.mask, box.width, box.height),
        }}
      >
        {fit === "blur" && (
          <img src={isVid ? undefined : url} alt="" className="absolute inset-0 h-full w-full scale-110 object-cover blur-xl" style={{ filter: `${filter === "none" ? "" : filter} blur(16px)` }} />
        )}
        {element}
        {v.chroma.enabled && source && (
          <ChromaCanvas source={source} chroma={v.chroma} className="absolute inset-0 h-full w-full" style={{ objectFit, filter, transform: extra }} />
        )}
        {tint && <div className="absolute inset-0" style={tint} />}
        {vignette && <div className="absolute inset-0" style={vignette} />}
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ captions

// Same grouping as group_words() in studio/captions.py
function groups(words, maxWords, maxChars) {
  const out = [];
  let cur = [];
  for (const w of words) {
    const last = cur[cur.length - 1];
    const length = cur.reduce((n, x) => n + x.text.length + 1, 0) + w.text.length;
    if (cur.length && (cur.length >= maxWords || (maxChars && length > maxChars) || w.start - last.end > 0.6 || /[.!?…।۔]$/.test(last.text))) {
      out.push(cur);
      cur = [];
    }
    cur.push(w);
  }
  if (cur.length) out.push(cur);
  return out;
}

function hexToCss(hex) {
  if (!hex || hex.length < 9) return hex;
  const alpha = 1 - parseInt(hex.slice(7, 9), 16) / 255;
  return `${hex.slice(0, 7)}${Math.round(alpha * 255).toString(16).padStart(2, "0")}`;
}

// How far into an animation we are (0 → 1) after `seconds` of a `length`-second move
const ease = (seconds, length) => Math.max(0, Math.min(1, seconds / length));

// In / out / loop animations as a CSS transform and opacity (like build_ass)
function motion(g, sinceStart, untilEnd, rise) {
  let scale = 1;
  let y = 0;
  let rotate = 0;
  let opacity = 1;
  const k = ease(sinceStart, 0.22);
  if (g.anim_in === "fade") opacity *= k;
  if (g.anim_in === "pop") scale *= sinceStart < 0.12 ? 0.6 + 0.48 * (sinceStart / 0.12) : 1.08 - 0.08 * ease(sinceStart - 0.12, 0.08);
  if (g.anim_in === "zoom") [scale, opacity] = [scale * (1.4 - 0.4 * k), opacity * k];
  if (g.anim_in === "slide-up") [y, opacity] = [y + rise * (1 - k), opacity * Math.min(1, k * 1.4)];
  const o = ease(0.22 - untilEnd, 0.22);
  if (g.anim_out === "fade") opacity *= 1 - o;
  if (g.anim_out === "pop") scale *= 1 - ease(0.15 - untilEnd, 0.15);
  if (g.anim_out === "zoom") [scale, opacity] = [scale * (1 + 0.4 * o), opacity * (1 - o)];
  if (g.anim_out === "slide-down") y += rise * o;
  if (g.anim_loop === "pulse") scale *= 1 + 0.03 * (1 - Math.cos((sinceStart / 0.6) * 2 * Math.PI));
  if (g.anim_loop === "wobble") rotate += 3 * Math.sin((sinceStart / 0.4) * 2 * Math.PI);
  if (g.animation === "fade") opacity *= Math.min(ease(sinceStart, 0.15), ease(untilEnd, 0.1));
  if (g.animation === "slide") [y, opacity] = [y + rise * (1 - k), opacity * ease(sinceStart, 0.16)];
  return { transform: `translateY(${y}px) rotate(${rotate}deg) scale(${scale})`, opacity };
}

function CaptionOverlay({ words, style, captions, aspect, time, height, width, onDrag, selectedWords }) {
  const maxWords = captions.max_words || style.max_words || { "16:9": 6, "9:16": 3, "1:1": 4 }[aspect];
  const maxChars = maxWords === 1 ? null : style.max_chars || { "16:9": 36, "9:16": 20, "1:1": 26 }[aspect];
  const all = useMemo(() => groups(words, maxWords, maxChars), [words, maxWords, maxChars]);
  const drag = useRef(null);
  const index = all.findIndex((g, i) => time >= g[0].start && time < Math.min(g[g.length - 1].end + 0.4, all[i + 1]?.[0].start ?? Infinity));
  if (index < 0) return null;
  const group = all[index];
  const end = Math.min(group[group.length - 1].end + 0.4, all[index + 1]?.[0].start ?? Infinity);
  const g = effectiveLook(style, captions.custom, group[0].look, captions);
  const scale = (Math.min(width, height) / 1080) * { "16:9": 1.2, "9:16": 1.35, "1:1": 1.2 }[aspect];
  const anim = g.animation;
  const spoken = group.findIndex((w) => time >= w.start && time < w.end + 0.05);
  const outline = Math.max(0.5, g.outline * scale);
  const free = g.pos_x !== null && g.pos_x !== undefined;
  const place = free
    ? { left: g.pos_x * width, top: g.pos_y * height, transform: "translate(-50%, -50%)", width: width * 0.88 }
    : g.position === "top"
      ? { top: "8%", left: "6%", right: "6%" }
      : g.position === "middle"
        ? { top: "50%", left: "6%", right: "6%", transform: "translateY(-50%)" }
        : { bottom: aspect === "9:16" ? "22%" : "8%", left: "6%", right: "6%" };
  const editing = selectedWords && group.some((w) => selectedWords.has(w));

  let shown = group;
  if (anim === "typewriter") shown = group.filter((w) => w.start <= time);
  if ((anim === "word" || maxWords === 1) && spoken >= 0) shown = [group[spoken]];

  // drag the caption to put it anywhere on the video
  const dragProps = onDrag
    ? {
        onPointerDown: (e) => {
          e.stopPropagation();
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { rect: e.currentTarget.closest("[data-frame]").getBoundingClientRect(), moved: false };
        },
        onPointerMove: (e) => {
          const d = drag.current;
          if (!d) return;
          d.moved = true;
          const pos = {
            pos_x: Math.round(Math.max(0, Math.min(1, (e.clientX - d.rect.left) / d.rect.width)) * 1000) / 1000,
            pos_y: Math.round(Math.max(0, Math.min(1, (e.clientY - d.rect.top) / d.rect.height)) * 1000) / 1000,
          };
          d.pos = pos;
          onDrag(pos, true, group[0]);
        },
        onPointerUp: () => {
          const d = drag.current;
          drag.current = null;
          if (d?.moved && d.pos) onDrag(d.pos, false, group[0]);
          else onDrag(null, false, group[0]); // a click selects the caption
        },
      }
    : {};

  return (
    <div className="pointer-events-none absolute z-10 flex justify-center text-center" style={place}>
      <span
        {...dragProps}
        title={onDrag ? "Drag to move the caption · click to select it" : undefined}
        className={onDrag ? `pointer-events-auto cursor-move rounded outline-dashed outline-1 outline-offset-4 ${editing ? "outline-sky-400" : "outline-transparent hover:outline-white/60"}` : ""}
        style={{
          fontFamily: `"${g.font}", sans-serif`,
          fontSize: g.size * scale,
          fontWeight: g.bold ? 800 : undefined,
          fontStyle: g.italic ? "italic" : "normal",
          letterSpacing: g.spacing ? g.spacing * scale : undefined,
          lineHeight: 1.15,
          color: g.color,
          textTransform: g.uppercase ? "uppercase" : "none",
          background: g.box ? hexToCss(g.box_color) : "transparent",
          padding: g.box ? `${4 * scale}px ${12 * scale}px` : 0,
          borderRadius: 6 * scale,
          WebkitTextStroke: g.box ? undefined : `${outline}px ${g.outline_color}`,
          paintOrder: "stroke fill",
          textShadow: g.glow ? `0 0 ${10 * scale}px ${g.highlight}, 0 0 ${20 * scale}px ${g.highlight}` : g.shadow ? `0 ${g.shadow * scale}px ${g.shadow * 2 * scale}px #000a` : "none",
          display: "inline-block",
          ...motion(g, time - group[0].start, end - time, height * 0.035),
        }}
      >
        {shown.map((w) => {
          const i = group.indexOf(w);
          const now = i === spoken;
          let look = {};
          if (g.word_box && now && !["karaoke", "static", "fade", "slide", "typewriter"].includes(anim)) {
            look = { background: g.word_box_color, color: g.word_box_text, WebkitTextStroke: "0", textShadow: "none", borderRadius: 10 * scale, padding: `0 ${8 * scale}px` };
          } else if (anim === "karaoke" ? time >= w.start : now && !["static", "fade", "slide", "typewriter", "word"].includes(anim)) {
            look = { color: g.glow ? "#ffffff" : g.highlight };
          } else if (g.accent && /\d/.test(w.text)) {
            look = { color: g.accent };
          }
          const wl = w.word_look;
          if (wl) {
            const factor = Math.max(wl.size ?? 1, wl.emphasis ? 1.25 : 1);
            if (wl.color || wl.emphasis) look.color = now && !wl.color ? look.color : wl.color ?? g.accent ?? g.highlight;
            if (factor !== 1) look.fontSize = g.size * scale * factor;
            if (wl.bold || wl.emphasis) look.fontWeight = 900;
            if (wl.italic) look.fontStyle = "italic";
            if (wl.font) look.fontFamily = `"${wl.font}"`;
          }
          if (now && ["pop", "bounce", "wobble"].includes(anim)) {
            const k = Math.min(1, (time - w.start) / 0.15);
            look.transform = anim === "wobble" ? `rotate(${-9 * (1 - k)}deg)` : anim === "bounce" ? `translateY(${-12 * scale * Math.sin(k * Math.PI)}px)` : `scale(${0.6 + 0.4 * k + 0.15 * Math.sin(k * Math.PI)})`;
          }
          return (
            <span key={`${w.start}-${i}`} className="inline-block" style={{ ...look, margin: `0 ${6 * scale}px` }}>
              {w.text}
            </span>
          );
        })}
      </span>
    </div>
  );
}

// ------------------------------------------------------------------ text

function TextLayer({ clip, template, time, width, height, aspect, onDrag, selected }) {
  const drag = useRef(null);
  const pick = (o) => Object.fromEntries(Object.entries(o ?? {}).filter(([, v]) => v !== null && v !== undefined));
  const g = { pos_x: 0.5, pos_y: 0.45, anim_in: "none", anim_out: "none", anim_loop: "none", ...template, ...pick(clip.look) };
  const scale = (Math.min(width, height) / 1080) * { "16:9": 1.2, "9:16": 1.35, "1:1": 1.2 }[aspect];
  const outline = Math.max(0.5, g.outline * scale);
  const dragProps = onDrag
    ? {
        onPointerDown: (e) => {
          e.stopPropagation();
          e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { rect: e.currentTarget.closest("[data-frame]").getBoundingClientRect(), moved: false };
        },
        onPointerMove: (e) => {
          const d = drag.current;
          if (!d) return;
          d.moved = true;
          d.pos = {
            pos_x: Math.round(Math.max(0, Math.min(1, (e.clientX - d.rect.left) / d.rect.width)) * 1000) / 1000,
            pos_y: Math.round(Math.max(0, Math.min(1, (e.clientY - d.rect.top) / d.rect.height)) * 1000) / 1000,
          };
          onDrag(clip.id, d.pos, true);
        },
        onPointerUp: () => {
          const d = drag.current;
          drag.current = null;
          onDrag(clip.id, d?.moved ? d.pos : null, false);
        },
      }
    : {};
  return (
    <div className="pointer-events-none absolute z-20" style={{ left: g.pos_x * width, top: g.pos_y * height, transform: "translate(-50%, -50%)", maxWidth: width * 0.92 }}>
      <span
        {...dragProps}
        title={onDrag ? "Drag to move the text · click to select it" : undefined}
        className={onDrag ? `pointer-events-auto cursor-move rounded outline-dashed outline-1 outline-offset-4 ${selected ? "outline-sky-400" : "outline-transparent hover:outline-white/60"}` : ""}
        style={{
          display: "inline-block",
          whiteSpace: "pre-line",
          textAlign: "center",
          fontFamily: `"${g.font}", sans-serif`,
          fontSize: g.size * scale,
          fontWeight: g.bold ? 800 : undefined,
          fontStyle: g.italic ? "italic" : "normal",
          letterSpacing: g.spacing ? g.spacing * scale : undefined,
          lineHeight: 1.15,
          color: g.color,
          textTransform: g.uppercase ? "uppercase" : "none",
          background: g.box ? hexToCss(g.box_color) : "transparent",
          padding: g.box ? `${6 * scale}px ${16 * scale}px` : 0,
          borderRadius: 6 * scale,
          WebkitTextStroke: g.box ? undefined : `${outline}px ${g.outline_color}`,
          paintOrder: "stroke fill",
          textShadow: g.glow ? `0 0 ${10 * scale}px ${g.highlight}, 0 0 ${20 * scale}px ${g.highlight}` : g.shadow ? `0 ${g.shadow * scale}px ${g.shadow * 2 * scale}px #000a` : "none",
          ...motion(g, time - clip.start, clip.start + clip.duration - time, height * 0.04),
        }}
      >
        {clip.text}
      </span>
    </div>
  );
}

// ------------------------------------------------------------------ sounds

// One hidden <audio> per music / sound clip, kept in step with the playhead
function ClipAudio({ slug, clip, time, playing, total, fileDuration, words, mixer }) {
  const ref = useRef(null);
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const length = clipLength(clip, fileDuration, total);
    const inside = time >= clip.start && time < clip.start + length;
    if (!playing || !inside) {
      if (!el.paused) el.pause();
      return;
    }
    let position = clip.offset + (time - clip.start);
    if (clip.loop && fileDuration) position %= fileDuration;
    if (el.paused) {
      el.currentTime = position;
      el.play().catch(() => {});
    } else if (Math.abs(el.currentTime - position) > 0.3) {
      el.currentTime = position;
    }
    const fadeIn = clip.fade_in ? Math.min(1, (time - clip.start) / clip.fade_in) : 1;
    const fadeOut = clip.fade_out ? Math.min(1, (clip.start + length - time) / clip.fade_out) : 1;
    const speaking = clip.duck && clip.kind === "music" && words.some((w) => time >= w.start - 0.1 && time <= w.end + 0.3);
    setVolume(mixer, el, clip.volume * fadeIn * fadeOut * (speaking ? 0.35 : 1));
  });
  useEffect(() => () => ref.current?.pause(), []);
  return <audio ref={ref} src={`/api/projects/${slug}/files/${clip.path}`} preload="auto" crossOrigin="anonymous" />;
}

export default function PreviewPlayer({ project, doc, time, playing, aspect, styles, durations, platform, mixer, onCaptionDrag, selectedLine, textStyles = [], onTextDrag, selectedText }) {
  const box = useRef(null);
  const [space, setSpace] = useState({ width: 640, height: 360 });
  const total = project.audio_duration ?? 0;
  const words = useMemo(() => flattenWords(doc.lines), [doc.lines]);
  const hidden = doc.hidden ?? [];

  useEffect(() => {
    const el = box.current;
    if (!el) return undefined;
    const observer = new ResizeObserver(([entry]) => setSpace({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  // the biggest frame of this shape that fits the space
  const ratio = RATIOS[aspect];
  const fitW = Math.max(80, Math.min(space.width, space.height * ratio));
  const frame = { width: Math.round(fitW), height: Math.round(fitW / ratio) };

  const spans = sceneSpans(doc.scenes, total);
  const current = spans.findIndex((s) => time >= s.start && time < s.end);
  const i = current < 0 ? spans.length - 1 : current;
  const layers = [];
  if (spans[i]) {
    const s = spans[i];
    layers.push({ index: i, p: (time - s.start) / Math.max(0.01, s.end - s.start), fade: 1, local: time - s.start });
    const next = spans[i + 1];
    if (next && doc.scenes[i + 1].transition !== "cut" && time > next.start - FADE) {
      layers.push({ index: i + 1, p: 0, fade: (time - (next.start - FADE)) / FADE, local: 0 });
    }
  }
  const overlays = (hidden.includes("overlays") ? [] : doc.overlays ?? [])
    .filter((o) => time >= o.start - 0.002 && time < o.start + o.duration)
    .sort((a, b) => a.layer - b.layer || a.start - b.start);
  const activeEffects = hidden.includes("effects") ? [] : (doc.effects ?? []).filter((e) => time >= e.start - 0.002 && time < e.start + e.duration);
  const fxLook = effectLook(activeEffects, time, frame.width, frame.height);
  const look = atmosphereLook(doc.fx ?? project.fx, time); // the theme's colour look
  const captions = doc.captions ?? project.captions;
  const style = styles.find((s) => s.name === captions.style) ?? styles[0];
  const selectedWords = useMemo(() => new Set(doc.lines.find((l) => l.id === selectedLine)?.words ?? []), [doc.lines, selectedLine]);

  return (
    <div ref={box} className="relative flex h-full w-full items-center justify-center">
      <div data-frame className="relative select-none overflow-hidden bg-black shadow-2xl ring-1 ring-white/10" style={{ width: frame.width, height: frame.height, isolation: "isolate" }}>
        {fxLook.defs.length > 0 && (
          <svg width="0" height="0" className="absolute" aria-hidden="true">
            <defs>{fxLook.defs}</defs>
          </svg>
        )}
        {/* pictures + overlays, with the video effects on top (captions stay clean, as in the render) */}
        <div className="absolute inset-0 overflow-hidden" style={{ filter: `${look.filter} ${fxLook.filter === "none" ? "" : fxLook.filter}`.trim() || "none", transform: fxLook.transform, isolation: "isolate" }}>
        {!hidden.includes("picture") && layers.map((l) => {
          const scene = doc.scenes[l.index];
          return (
            <MediaLayer
              key={`${l.index}-${scene.media}`}
              slug={project.slug}
              media={scene.media}
              visual={scene.visual}
              local={l.local * (scene.speed ?? 1)}
              speed={scene.speed ?? 1}
              playing={playing}
              frame={frame}
              fade={l.fade}
              extra={motionTransform(scene.motion, l.p, l.index)}
              label={`Scene ${l.index + 1}: no picture`}
            />
          );
        })}
        {overlays.map((o) => (
          <MediaLayer
            key={o.id}
            slug={project.slug}
            media={o.media}
            visual={o.visual}
            overlay
            local={o.offset + (time - o.start) * (o.speed ?? 1)}
            speed={o.speed ?? 1}
            motion={overlayMotion(o, time, frame)}
            playing={playing}
            frame={frame}
          />
        ))}
          {look.layers}
          {fxLook.layers}
        </div>
        {captions.enabled && !hidden.includes("captions") && style && words.length > 0 && (
          <CaptionOverlay words={words} style={style} captions={captions} aspect={aspect} time={time} width={frame.width} height={frame.height} onDrag={onCaptionDrag} selectedWords={selectedWords} />
        )}
        {!hidden.includes("text") &&
          (doc.texts ?? [])
            .filter((t) => time >= t.start - 0.002 && time < t.start + t.duration)
            .sort((a, b) => a.lane - b.lane)
            .map((t) => (
              <TextLayer
                key={t.id}
                clip={t}
                template={textStyles.find((s) => s.name === t.template) ?? textStyles[0] ?? {}}
                time={time}
                width={frame.width}
                height={frame.height}
                aspect={aspect}
                onDrag={onTextDrag}
                selected={selectedText === t.id}
              />
            ))}
        <PlatformOverlay platform={platform} width={frame.width} height={frame.height} />
      </div>
      {doc.clips.filter((clip) => !hidden.includes(clip.kind)).map((clip) => (
        <ClipAudio key={clip.id} slug={project.slug} clip={clip} time={time} playing={playing} total={total} fileDuration={durations[clip.path]} words={words} mixer={mixer} />
      ))}
    </div>
  );
}
