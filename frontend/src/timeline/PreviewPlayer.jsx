// A live preview, drawn by the browser: no rendering needed, so every edit shows
// at once. It's close to the final video but not exact (FX and some transitions
// only appear in the rendered file).
import { useEffect, useMemo, useRef, useState } from "react";

import { setVolume } from "./audioGraph.js";
import ChromaCanvas from "./ChromaCanvas.jsx";
import { clipLength, flattenWords, sceneSpans } from "./model.js";
import PlatformOverlay from "./PlatformOverlay.jsx";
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
export function MediaLayer({ slug, media, visual, overlay = false, local = 0, playing = false, frame, fade = 1, extra = "none", label }) {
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
    <div className="pointer-events-none absolute inset-0" style={{ opacity: v.opacity * fade, mixBlendMode: cssBlend(v) }}>
      <div
        className="absolute left-1/2 top-1/2 overflow-hidden"
        style={{
          width: box.width,
          height: box.height,
          transform: `translate(-50%, -50%) translate(${v.x * frame.width}px, ${v.y * frame.height}px) rotate(${v.rotate}deg) scale(${v.scale_x}, ${v.scale_y})`,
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

export default function PreviewPlayer({ project, doc, time, playing, aspect, styles, durations, platform, mixer }) {
  const box = useRef(null);
  const [space, setSpace] = useState({ width: 640, height: 360 });
  const total = project.audio_duration ?? 0;
  const words = useMemo(() => flattenWords(doc.lines), [doc.lines]);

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
  const overlays = (doc.overlays ?? [])
    .filter((o) => time >= o.start && time < o.start + o.duration)
    .sort((a, b) => a.layer - b.layer || a.start - b.start);
  const style = styles.find((s) => s.name === project.captions.style) ?? styles[0];

  return (
    <div ref={box} className="relative flex h-full w-full items-center justify-center">
      <div className="relative overflow-hidden bg-black shadow-2xl ring-1 ring-white/10" style={{ width: frame.width, height: frame.height, isolation: "isolate" }}>
        {layers.map((l) => {
          const scene = doc.scenes[l.index];
          return (
            <MediaLayer
              key={`${l.index}-${scene.media}`}
              slug={project.slug}
              media={scene.media}
              visual={scene.visual}
              local={l.local}
              playing={playing}
              frame={frame}
              fade={l.fade}
              extra={motionTransform(scene.motion, l.p, l.index)}
              label={`Scene ${l.index + 1}: no picture`}
            />
          );
        })}
        {overlays.map((o) => (
          <MediaLayer key={o.id} slug={project.slug} media={o.media} visual={o.visual} overlay local={o.offset + (time - o.start)} playing={playing} frame={frame} />
        ))}
        {project.captions.enabled && style && words.length > 0 && (
          <CaptionOverlay words={words} style={style} settings={project.captions} aspect={aspect} time={time} width={frame.width} height={frame.height} />
        )}
        <PlatformOverlay platform={platform} width={frame.width} height={frame.height} />
      </div>
      {doc.clips.map((clip) => (
        <ClipAudio key={clip.id} slug={project.slug} clip={clip} time={time} playing={playing} total={total} fileDuration={durations[clip.path]} words={words} mixer={mixer} />
      ))}
    </div>
  );
}
