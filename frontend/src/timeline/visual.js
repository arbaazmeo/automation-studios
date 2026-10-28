// The browser's version of studio/visuals.py: turns a picture's settings into CSS
// for the live preview. Close to the render, not pixel-exact.

export const DEFAULT_VISUAL = {
  fit: "auto",
  scale_x: 1,
  scale_y: 1,
  x: 0,
  y: 0,
  rotate: 0,
  opacity: 1,
  blend: "normal",
  chroma: { enabled: false, color: "#00FF00", intensity: 30, feather: 10, cleanup: 40 },
  adjust: { brightness: 0, contrast: 0, saturation: 0, exposure: 0, temperature: 0, sharpen: 0, vignette: 0 },
  stabilize: 0,
  enhance: false,
  denoise: 0,
  deflicker: false,
  motion_blur: 0,
};
export const OVERLAY_VISUAL = { ...DEFAULT_VISUAL, fit: "fit" };

export const BLEND_MODES = ["normal", "screen", "multiply", "overlay", "lighten", "darken", "addition"];
const CSS_BLEND = { normal: "normal", screen: "screen", multiply: "multiply", overlay: "overlay", lighten: "lighten", darken: "darken", addition: "plus-lighter" };

export function withDefaults(visual, base = DEFAULT_VISUAL) {
  return { ...base, ...visual, chroma: { ...base.chroma, ...visual?.chroma }, adjust: { ...base.adjust, ...visual?.adjust } };
}

// CSS filter for the colour adjustments (temperature and vignette are separate layers)
export function cssFilter(v) {
  const a = v.adjust;
  const parts = [];
  const bright = (1 + a.brightness * 0.004) * 2 ** ((a.exposure / 100) * 1.5);
  if (bright !== 1) parts.push(`brightness(${bright.toFixed(3)})`);
  let contrast = 1 + (a.contrast / 100) * 0.6;
  let saturate = 1 + a.saturation / 100;
  if (v.enhance) {
    contrast *= 1.05;
    saturate *= 1.08;
  }
  if (a.sharpen) contrast *= 1 + a.sharpen * 0.0008;
  if (contrast !== 1) parts.push(`contrast(${contrast.toFixed(3)})`);
  if (saturate !== 1) parts.push(`saturate(${saturate.toFixed(3)})`);
  return parts.join(" ") || "none";
}

export function tintStyle(v) {
  const t = v.adjust.temperature;
  if (!t) return null;
  return { background: t > 0 ? "#ff9a3c" : "#3c8dff", opacity: (Math.abs(t) / 100) * 0.3, mixBlendMode: "soft-light" };
}

export function vignetteStyle(v) {
  const n = v.adjust.vignette;
  if (!n) return null;
  return { background: `radial-gradient(ellipse at center, transparent ${70 - n * 0.4}%, rgba(0,0,0,${(0.35 + n * 0.006).toFixed(2)}) 100%)` };
}

export const cssBlend = (v) => CSS_BLEND[v.blend] ?? "normal";

// How the auto framing decides (same rule as studio/visuals.fit_filter)
export function resolveFit(fit, mediaRatio, frameRatio, isOverlay) {
  if (fit !== "auto") return fit;
  if (isOverlay) return "fit";
  if (!mediaRatio) return "fill";
  const r = mediaRatio / frameRatio;
  return r >= 0.75 && r <= 1.33 ? "fill" : "blur";
}

// Width and height of every picture the player has loaded (for the align buttons)
export const naturalSizes = new Map();
