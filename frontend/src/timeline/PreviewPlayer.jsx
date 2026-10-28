// A live preview, drawn by the browser: no rendering needed, so every edit shows
// at once. It's close to the final video but not exact (FX and some transitions
// only appear in the rendered file).
import { useEffect, useMemo, useRef, useState } from "react";

import { clipLength, flattenWords, sceneSpans } from "./model.js";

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

function Layer({ slug, scene, index, p, opacity, time }) {
  const ref = useRef(null);
  const isVideo = scene.media && VIDEO.test(scene.media);
  const url = scene.media ? `/api/projects/${slug}/files/${scene.media}` : null;
  useEffect(() => {
    const v = ref.current;
    if (v && isVideo && Math.abs(v.currentTime - time) > 0.3) v.currentTime = Math.max(0, time);
  });
  const style = { opacity, transform: motionTransform(scene.motion, p, index) };
  if (!url) {
    return (
      <div className="absolute inset-0 flex items-center justify-center bg-slate-800 text-sm text-slate-500" style={{ opacity }}>
        Scene {index + 1}: no picture
      </div>
    );
  }
  return isVideo ? (
    <video ref={ref} src={url} muted playsInline className="absolute inset-0 h-full w-full object-cover" style={style} />
  ) : (
    <img src={url} alt="" draggable={false} className="absolute inset-0 h-full w-full object-cover" style={style} />
  );
}

// ------------------------------------------------------------------ captions

function groups(words, maxWords) {
  const out = [];
  let cur = [];
  for (const w of words) {
    const last = cur[cur.length - 1];
    if (cur.length && (cur.length >= maxWords || w.start - last.end > 0.6 || /[.!?…।۔]$/.test(last.text))) {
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

function CaptionOverlay({ words, style, settings, aspect, time, height, width }) {
  const maxWords = settings.max_words || style.max_words || { "16:9": 6, "9:16": 3, "1:1": 4 }[aspect];
  const all = useMemo(() => groups(words, maxWords), [words, maxWords]);
  const index = all.findIndex((g, i) => time >= g[0].start && time < Math.min(g[g.length - 1].end + 0.25, all[i + 1]?.[0].start ?? Infinity));
  if (index < 0) return null;
  const group = all[index];
  const scale = (Math.min(width, height) / 1080) * { "16:9": 1.2, "9:16": 1.35, "1:1": 1.2 }[aspect];
  const position = settings.position || style.position;
  const upper = settings.uppercase ?? style.uppercase;
  const anim = style.animation;
  const spoken = group.findIndex((w) => time >= w.start && time < w.end + 0.05);
  const outline = Math.max(0.5, style.outline * scale);
  const place =
    position === "top" ? { top: "8%" } : position === "middle" ? { top: "50%", transform: "translateY(-50%)" } : { bottom: aspect === "9:16" ? "22%" : "8%" };

  let shown = group;
  if (anim === "typewriter") shown = group.filter((w) => w.start <= time);
  if (maxWords === 1 && spoken >= 0) shown = [group[spoken]];

  return (
    <div className="pointer-events-none absolute inset-x-0 flex justify-center px-[6%] text-center" style={place}>
      <span
        style={{
          fontFamily: `"${style.font}", sans-serif`,
          fontSize: style.size * scale,
          fontStyle: style.italic ? "italic" : "normal",
          letterSpacing: style.spacing ? style.spacing * scale : undefined,
          lineHeight: 1.15,
          color: style.color,
          textTransform: upper ? "uppercase" : "none",
          background: style.box ? hexToCss(style.box_color) : "transparent",
          padding: style.box ? `${4 * scale}px ${12 * scale}px` : 0,
          borderRadius: 6 * scale,
          WebkitTextStroke: style.box ? undefined : `${outline}px ${style.outline_color}`,
          paintOrder: "stroke fill",
          textShadow: style.glow ? `0 0 ${10 * scale}px ${style.highlight}, 0 0 ${20 * scale}px ${style.highlight}` : style.shadow ? `0 ${style.shadow * scale}px ${style.shadow * 2 * scale}px #000a` : "none",
          opacity: anim === "fade" ? Math.min(1, (time - group[0].start) / 0.3) : 1,
        }}
      >
        {shown.map((w) => {
          const i = group.indexOf(w);
          const now = i === spoken;
          let look = {};
          if (style.word_box && now) {
            look = { background: style.word_box_color, color: style.word_box_text, WebkitTextStroke: "0", textShadow: "none", borderRadius: 10 * scale, padding: `0 ${8 * scale}px` };
          } else if (anim === "karaoke" ? time >= w.start : now && !["static", "fade", "slide", "typewriter"].includes(anim)) {
            look = { color: style.glow ? "#ffffff" : style.highlight };
          } else if (style.accent && /\d/.test(w.text)) {
            look = { color: style.accent };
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

// ------------------------------------------------------------------ sounds

// One hidden <audio> per music / sound clip, kept in step with the playhead
function ClipAudio({ slug, clip, time, playing, total, fileDuration, words }) {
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
    el.volume = Math.max(0, Math.min(1, clip.volume * fadeIn * fadeOut * (speaking ? 0.35 : 1)));
  });
  useEffect(() => () => ref.current?.pause(), []);
  return <audio ref={ref} src={`/api/projects/${slug}/files/${clip.path}`} preload="auto" />;
}

export default function PreviewPlayer({ project, doc, time, playing, aspect, styles, durations, maxHeight = 380 }) {
  const stage = useRef(null);
  const [size, setSize] = useState({ width: 640, height: 360 });
  const total = project.audio_duration ?? 0;
  const words = useMemo(() => flattenWords(doc.lines), [doc.lines]);

  useEffect(() => {
    const el = stage.current;
    if (!el) return undefined;
    const observer = new ResizeObserver(([entry]) => setSize({ width: entry.contentRect.width, height: entry.contentRect.height }));
    observer.observe(el);
    return () => observer.disconnect();
  }, []);

  const spans = sceneSpans(doc.scenes, total);
  const current = spans.findIndex((s) => time >= s.start && time < s.end);
  const i = current < 0 ? spans.length - 1 : current;
  const layers = [];
  if (spans[i]) {
    const s = spans[i];
    layers.push({ index: i, p: (time - s.start) / Math.max(0.01, s.end - s.start), opacity: 1, local: time - s.start });
    const next = spans[i + 1];
    if (next && doc.scenes[i + 1].transition !== "cut" && time > next.start - FADE) {
      layers.push({ index: i + 1, p: 0, opacity: (time - (next.start - FADE)) / FADE, local: 0 });
    }
  }
  const style = styles.find((s) => s.name === project.captions.style) ?? styles[0];
  const ratio = RATIOS[aspect];
  const height = Math.min(maxHeight, 900);
  const width = Math.round(height * ratio);

  return (
    <div className="flex w-full items-center justify-center">
      <div ref={stage} className="relative overflow-hidden rounded-lg bg-black shadow-2xl ring-1 ring-white/10" style={{ aspectRatio: `${ratio}`, height, maxWidth: "100%", width }}>
        {layers.map((l) => (
          <Layer key={`${l.index}-${doc.scenes[l.index].media}`} slug={project.slug} scene={doc.scenes[l.index]} index={l.index} p={l.p} opacity={l.opacity} time={l.local} />
        ))}
        {project.captions.enabled && style && words.length > 0 && (
          <CaptionOverlay words={words} style={style} settings={project.captions} aspect={aspect} time={time} width={size.width} height={size.height} />
        )}
      </div>
      {doc.clips.map((clip) => (
        <ClipAudio key={clip.id} slug={project.slug} clip={clip} time={time} playing={playing} total={total} fileDuration={durations[clip.path]} words={words} />
      ))}
    </div>
  );
}
