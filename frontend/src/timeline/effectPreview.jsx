// Quick browser versions of the video effects for the live player (the exported
// video uses the exact FFmpeg versions in studio/video_effects.py).
import { useEffect, useRef } from "react";

// Animated TV noise: a tiny canvas refilled with random grey pixels every frame
export function NoiseLayer({ opacity }) {
  const canvas = useRef(null);
  useEffect(() => {
    const c = canvas.current;
    const ctx = c.getContext("2d");
    const image = ctx.createImageData(c.width, c.height);
    let frame;
    const draw = () => {
      for (let i = 0; i < image.data.length; i += 4) {
        const v = Math.random() * 255;
        image.data[i] = image.data[i + 1] = image.data[i + 2] = v;
        image.data[i + 3] = 255;
      }
      ctx.putImageData(image, 0, 0);
      frame = requestAnimationFrame(draw);
    };
    draw();
    return () => cancelAnimationFrame(frame);
  }, []);
  return <canvas ref={canvas} width={160} height={90} className="pointer-events-none absolute inset-0 h-full w-full" style={{ opacity, mixBlendMode: "overlay", imageRendering: "pixelated" }} />;
}

// Same "random but repeatable" numbers as the render (studio/video_effects._random)
function random(t, speed, seed) {
  const x = Math.sin(Math.floor(t * speed) * seed) * 43758.5453;
  return x - Math.floor(x);
}
const frac = (x) => x - Math.floor(x);
const clamp01 = (x) => Math.max(0, Math.min(1, x));
const ease = (p) => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(2 - 2 * p, 3) / 2); // video_effects._ease

// ------------------------------------------------------------------ particles
// The same table and maths as PARTICLES / particle_alpha in studio/video_effects.py, so the
// flakes, drops and confetti are in the same places as in the exported video.
export const PARTICLES = {
  snow: [[26, 0, 32, 1.7, 0.72, 2.6, "dot", 6], [16, 0, 55, 9.1, 0.8, 1.5, "dot", 4]],
  rain: [[22, -60, 520, 3.3, 0.6, 1.4, "streak", 0]],
  bokeh: [[42, 5, -10, 5.9, 0.4, 11, "bokeh", 0]],
  confetti: [[28, 0, 60, 7.7, 0.7, 4.2, "square", 8]],
  sparkle: [[26, 0, 0, 2.2, 0.45, 3, "star", 0]],
};
const STRENGTH = { rain: 0.45, bokeh: 0.7 };

function particleColor(kind, h) {
  if (kind === "confetti") return [0, 2.1, 4.2].map((p) => Math.round(128 + 127 * Math.sin(h * 41 + p)));
  if (kind === "bokeh") return [255, Math.round(170 + 70 * Math.sin(h * 31)), Math.round(90 + 80 * Math.sin(h * 17 + 1))];
  if (kind === "sparkle") return [255, 245, 200];
  if (kind === "rain") return [210, 225, 255];
  return [255, 255, 255];
}

function drawParticles(ctx, kind, T, width, height, k) {
  const lw = width / 3;
  const lh = height / 3;
  const f = Math.min(lw, lh) / 360;
  const strength = (STRENGTH[kind] ?? 0.95) * (0.5 + 0.5 * k);
  ctx.save();
  ctx.scale(3, 3); // drawn in the 1/3-size layer's pixels, like the render
  for (const [cell0, vx0, vy0, seed, density, radius0, shape, sway0] of PARTICLES[kind]) {
    const [cell, vx, vy, radius, sway] = [cell0 * f, vx0 * f, vy0 * f, radius0 * f, sway0 * f];
    const y0 = Math.floor(-T * vy / cell) - 2;
    const y1 = Math.floor((lh - T * vy) / cell) + 2;
    const x0 = Math.floor((-T * vx - sway) / cell) - 2;
    const x1 = Math.floor((lw - T * vx + sway) / cell) + 2;
    for (let cy = y0; cy <= y1; cy++) {
      for (let cx = x0; cx <= x1; cx++) {
        const h = frac(Math.sin(cx * 12.9898 + cy * 78.233 + seed) * 43758.5453);
        if (h <= density) continue;
        const r = radius * (0.6 + 0.8 * frac(h * 5.13));
        const Y = (cy + 0.25 + 0.5 * frac(h * 3.77)) * cell + T * vy;
        const X = (cx + 0.25 + 0.5 * frac(h * 7.31)) * cell + T * vx - (sway ? sway * Math.sin(T * 1.7 + Y * 0.05) : 0);
        const [cr, cg, cb] = particleColor(kind, h);
        const color = (a) => `rgba(${cr},${cg},${cb},${a * strength})`;
        if (shape === "dot" || shape === "bokeh") {
          const g = ctx.createRadialGradient(X, Y, 0, X, Y, r);
          if (shape === "dot") {
            g.addColorStop(0, color(1));
            g.addColorStop(1, color(0));
          } else {
            const pulse = 0.7 + 0.3 * Math.sin(T * 2 + h * 6.28);
            g.addColorStop(0, color(0.55 * pulse));
            g.addColorStop(0.83, color(0.8 * pulse));
            g.addColorStop(1, color(0));
          }
          ctx.fillStyle = g;
          ctx.beginPath();
          ctx.arc(X, Y, r, 0, Math.PI * 2);
          ctx.fill();
        } else if (shape === "streak") {
          ctx.strokeStyle = color(0.8);
          ctx.lineWidth = r;
          ctx.lineCap = "round";
          ctx.beginPath();
          ctx.moveTo(X + 0.2 * 9 * r * 0.7, Y - 9 * r * 0.7);
          ctx.lineTo(X - 0.2 * 9 * r * 0.7, Y + 9 * r * 0.7);
          ctx.stroke();
        } else if (shape === "square") {
          const flutter = Math.max(0.15, Math.abs(Math.sin(T * 6 + h * 20)));
          ctx.fillStyle = color(1);
          ctx.fillRect(X - r, Y - r * flutter, 2 * r, 2 * r * flutter);
        } else if (shape === "star") {
          const twinkle = Math.pow(Math.max(0, Math.sin(T * 3 + h * 40)), 2);
          if (twinkle < 0.02) continue;
          ctx.fillStyle = color(twinkle);
          const arm = r * 4;
          ctx.beginPath();
          ctx.moveTo(X - arm, Y);
          ctx.quadraticCurveTo(X, Y - 0.6, X + arm, Y);
          ctx.quadraticCurveTo(X, Y + 0.6, X - arm, Y);
          ctx.moveTo(X, Y - arm);
          ctx.quadraticCurveTo(X + 0.6, Y, X, Y + arm);
          ctx.quadraticCurveTo(X - 0.6, Y, X, Y - arm);
          ctx.fill();
          ctx.beginPath();
          ctx.arc(X, Y, 1.1, 0, Math.PI * 2);
          ctx.fill();
        }
      }
    }
  }
  ctx.restore();
}

export function ParticleLayer({ kind, time, width, height, k }) {
  const canvas = useRef(null);
  useEffect(() => {
    const c = canvas.current;
    if (!c) return;
    const ctx = c.getContext("2d");
    ctx.clearRect(0, 0, c.width, c.height);
    drawParticles(ctx, kind, time, width, height, k);
  }, [kind, time, width, height, k]);
  return <canvas ref={canvas} width={Math.round(width)} height={Math.round(height)} className="pointer-events-none absolute inset-0 h-full w-full" />;
}

// ------------------------------------------------------------------ SVG filters
// Things CSS filters can't do (colours pulled apart, poster colours, pencil edges,
// heat-camera colours) as SVG filters, applied with filter: url(#id).
const GRAY = "0.299 0.587 0.114 0 0  0.299 0.587 0.114 0 0  0.299 0.587 0.114 0 0  0 0 0 1 0";

function rgbSplitFilter(id, dx, dy = 0) {
  const only = (r, g, b) => `${r} 0 0 0 0  0 ${g} 0 0 0  0 0 ${b} 0 0  0 0 0 1 0`;
  return (
    <filter key={id} id={id} x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
      <feColorMatrix in="SourceGraphic" type="matrix" values={only(1, 0, 0)} result="r" />
      <feOffset in="r" dx={-dx} dy={0} result="r2" />
      <feColorMatrix in="SourceGraphic" type="matrix" values={only(0, 1, 0)} result="g" />
      <feOffset in="g" dx={0} dy={dy} result="g2" />
      <feColorMatrix in="SourceGraphic" type="matrix" values={only(0, 0, 1)} result="b" />
      <feOffset in="b" dx={dx} dy={0} result="b2" />
      <feBlend in="r2" in2="g2" mode="screen" result="rg" />
      <feBlend in="rg" in2="b2" mode="screen" />
    </filter>
  );
}

function tableFilter(id, r, g, b, gray = true, mix = 1) {
  return (
    <filter key={id} id={id} x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
      {gray && <feColorMatrix in="SourceGraphic" type="matrix" values={GRAY} result="gray" />}
      <feComponentTransfer in={gray ? "gray" : "SourceGraphic"} result="mapped">
        <feFuncR {...r} />
        <feFuncG {...g} />
        <feFuncB {...b} />
      </feComponentTransfer>
      <feComposite in="mapped" in2="SourceGraphic" operator="arithmetic" k1="0" k2={mix} k3={1 - mix} k4="0" />
    </filter>
  );
}

function edgeFilter(id, neon) {
  return (
    <filter key={id} id={id} x="0" y="0" width="100%" height="100%" colorInterpolationFilters="sRGB">
      {!neon && <feColorMatrix in="SourceGraphic" type="matrix" values={GRAY} result="src" />}
      <feConvolveMatrix in={neon ? "SourceGraphic" : "src"} order="3" kernelMatrix="-1 -1 -1 -1 8 -1 -1 -1 -1" preserveAlpha="true" result="edges" />
      {neon ? (
        <>
          <feComponentTransfer in="SourceGraphic" result="dim">
            <feFuncR type="linear" slope="0.35" />
            <feFuncG type="linear" slope="0.35" />
            <feFuncB type="linear" slope="0.35" />
          </feComponentTransfer>
          <feComponentTransfer in="edges" result="bright">
            <feFuncR type="linear" slope="3" />
            <feFuncG type="linear" slope="3" />
            <feFuncB type="linear" slope="3" />
          </feComponentTransfer>
          <feBlend in="dim" in2="bright" mode="screen" />
        </>
      ) : (
        <feComponentTransfer in="edges">
          <feFuncR type="linear" slope="-4" intercept="1" />
          <feFuncG type="linear" slope="-4" intercept="1" />
          <feFuncB type="linear" slope="-4" intercept="1" />
        </feComponentTransfer>
      )}
    </filter>
  );
}

const layer = (style, key) => <div key={key} className="pointer-events-none absolute inset-0" style={style} />;

// What the active effects do to the picture right now: CSS filter, transform and layers
export function effectLook(effects, time, width, height = (width * 9) / 16) {
  const filters = [];
  const transforms = [];
  const layers = [];
  const defs = [];
  let noise = 0;
  const svg = (def) => {
    defs.push(def);
    filters.push(`url(#${def.props.id})`);
  };
  // camera shake: a bigger copy jumping to a random spot `speed` times a second (_jitter)
  const jitter = (amount, turn, speed, grow) => {
    const a = width * amount;
    const jx = (random(time, speed, 12.9898) - 0.5) * 2 * a;
    const jy = (random(time, speed, 78.233) - 0.5) * 2 * a;
    const tilt = (random(time, speed, 37.719) - 0.5) * turn;
    transforms.push(`translate(${jx}px, ${jy}px) rotate(${tilt}rad) scale(${grow})`);
  };
  for (const e of effects) {
    const k = e.intensity / 100;
    const u = time - e.start;
    const p = Math.max(0, Math.min(1, u / e.duration));
    const id = e.id;
    const fid = `fx-${id}`;
    switch (e.kind) {
      case "fade-in-black":
        layers.push(layer({ background: "black", opacity: 1 - p }, id));
        break;
      case "fade-out-black":
        layers.push(layer({ background: "black", opacity: p }, id));
        break;
      case "fade-in-white":
        layers.push(layer({ background: "white", opacity: 1 - p }, id));
        break;
      case "fade-out-white":
        layers.push(layer({ background: "white", opacity: p }, id));
        break;
      case "flash": {
        const env = u < 0.06 ? u / 0.06 : Math.exp(-(u - 0.06) / (0.12 + 0.2 * k));
        layers.push(layer({ background: "white", opacity: (0.6 + 0.4 * k) * env }, id));
        break;
      }
      case "strobe":
        if (u % 0.24 < 0.12) layers.push(layer({ background: "white", opacity: 0.2 + 0.5 * k }, id));
        break;
      case "static":
        filters.push(`grayscale(1) contrast(${1 + 0.6 * k})`);
        noise = Math.max(noise, 0.45 + 0.45 * k);
        break;
      case "black-noise":
        filters.push(`brightness(${0.8 - 0.3 * k}) grayscale(0.8)`);
        noise = Math.max(noise, 0.4 + 0.3 * k);
        break;
      case "vhs": {
        svg(rgbSplitFilter(fid, Math.max(1, width * 0.004 * (0.5 + k))));
        filters.push("saturate(1.35) contrast(1.1) blur(0.4px)");
        layers.push(layer({ background: `repeating-linear-gradient(0deg, rgba(0,0,0,${0.12 + 0.25 * k}) 0 1px, transparent 1px 4px)` }, id));
        const band = ((time * 0.35) % 1) * 100;
        layers.push(layer({ background: `linear-gradient(transparent ${band}%, rgba(255,255,255,0.13) ${band}%, rgba(255,255,255,0.13) ${band + 5}%, transparent ${band + 5}%)` }, `${id}b`));
        noise = Math.max(noise, 0.15);
        break;
      }
      case "old-film":
        filters.push(`sepia(1) brightness(${1 + (0.04 + 0.06 * k) * Math.sin(time * 37)})`);
        layers.push(layer({ background: "radial-gradient(ellipse at center, transparent 55%, rgba(0,0,0,0.55) 100%)" }, id));
        if (random(time, 8, 4.1) > 0.4) layers.push(layer({ left: `${random(time, 8, 17.3) * 100}%`, width: 2, right: "auto", background: "rgba(255,255,255,0.35)" }, `${id}s`));
        noise = Math.max(noise, 0.25);
        break;
      case "glitch":
        if (random(time, 15, 12.9898) > 0.7 - 0.4 * k) {
          // the same hits as the render: two bands shifted sideways, colours pulled apart
          svg(rgbSplitFilter(fid, Math.max(2, width * 0.012 * (0.5 + k))));
          for (const [seed, ySeed, size, spread, at] of [[37.719, 78.233, 0.12, 0.08 + 0.14 * k, 0.86], [93.989, 51.17, 0.05, 0.06 + 0.1 * k, 0.93]]) {
            const y = at * random(time, 15, ySeed) * 100;
            const dx = (random(time, 15, seed) - 0.5) * width * spread;
            layers.push(layer({ top: `${y}%`, height: `${size * 100}%`, bottom: "auto", backdropFilter: "hue-rotate(70deg) saturate(1.8) brightness(1.15)", transform: `translateX(${dx}px)` }, `${id}${seed}`));
          }
          transforms.push(`translateX(${(random(time, 15, 37.719) - 0.5) * width * 0.02}px)`);
          noise = Math.max(noise, 0.25);
        }
        break;
      case "rgb-split": {
        const px = Math.max(1, width * 0.012 * (0.3 + k));
        svg(rgbSplitFilter(fid, px, px / 2));
        break;
      }
      case "pixelate":
        filters.push(`blur(${1 + 2 * k}px) contrast(1.15)`);
        break;
      case "shake":
        jitter(0.02 * (0.3 + k), 0.012 + 0.02 * k, 15, 1.12);
        break;
      case "zoom-pulse":
        transforms.push(`scale(${1 + (0.05 + 0.12 * k) * Math.exp(-(u % 0.5) * 9)})`);
        break;
      case "zoom-in":
        transforms.push(`scale(${1 + (0.15 + 0.45 * k) * ease(p)})`);
        break;
      case "zoom-blur":
        transforms.push(`scale(${1 + (0.3 + 0.6 * k) * p * p})`);
        filters.push(`blur(${(2 + 8 * k) * (width / 1080)}px)`);
        break;
      case "light-leak":
        layers.push(layer({ background: `radial-gradient(circle at ${-20 + 140 * p}% 30%, rgba(255,150,50,0.95), transparent 45%)`, mixBlendMode: "screen", opacity: 0.3 + 0.7 * k }, id));
        break;
      case "film-burn":
        layers.push(
          layer({ background: `radial-gradient(circle at ${10 + 30 * p}% 80%, rgba(255,120,25,0.95), transparent 35%), radial-gradient(circle at ${95 - 20 * p}% 15%, rgba(255,90,20,0.9), transparent 30%)`, mixBlendMode: "screen", opacity: (0.3 + 0.7 * k) * (0.75 + 0.25 * Math.sin(time * 23)) }, id),
        );
        break;
      case "dream-glow":
        filters.push(`brightness(${1.05 + 0.1 * k}) saturate(1.15) contrast(${1 - 0.15 * k})`);
        break;
      case "black-white":
        filters.push(`grayscale(${k})`);
        break;
      case "sepia":
        filters.push("sepia(1)");
        break;
      case "invert":
        filters.push("invert(1)");
        break;
      case "color-cycle":
        filters.push(`hue-rotate(${time * (90 + 270 * k)}deg)`);
        break;
      case "blur":
        filters.push(`blur(${(1 + 12 * k) * (width / 1080) * 1.5}px)`);
        break;
      case "vignette":
        layers.push(layer({ background: `radial-gradient(ellipse at center, transparent ${60 - 30 * k}%, rgba(0,0,0,${0.5 + 0.4 * k}) 100%)` }, id));
        break;
      case "mirror":
        transforms.push("scaleX(-1)");
        break;
      case "blink": {
        const m = u % 2;
        const lid = m < 0.5 ? Math.sin((Math.PI * m) / 0.5) * (0.5 + 0.5 * k) : 0;
        layers.push(layer({ background: `linear-gradient(black ${lid * 50}%, transparent ${lid * 50}%, transparent ${100 - lid * 50}%, black ${100 - lid * 50}%)` }, id));
        break;
      }
      case "cinematic-bars": {
        const bar = (6 + 8 * k) * ease(Math.min(1, u / 0.4));
        layers.push(layer({ background: `linear-gradient(black ${bar}%, transparent ${bar}%, transparent ${100 - bar}%, black ${100 - bar}%)` }, id));
        break;
      }
      case "film-grain":
        noise = Math.max(noise, 0.15 + 0.25 * k);
        break;
      case "night-vision":
        filters.push("grayscale(1) sepia(1) hue-rotate(60deg) saturate(3) brightness(1.1)");
        layers.push(layer({ background: "radial-gradient(ellipse at center, transparent 50%, rgba(0,0,0,0.6) 100%)" }, id));
        noise = Math.max(noise, 0.3 + 0.3 * k);
        break;
      case "thermal": {
        // the "turbo" colour scale FFmpeg's pseudocolor uses: dark blue → green → red
        const table = (values) => ({ type: "table", tableValues: values });
        svg(tableFilter(fid, table("0.19 0.16 0.05 0.45 0.9 0.98 0.48"), table("0.07 0.55 0.9 0.98 0.7 0.27 0.02"), table("0.23 0.95 0.65 0.2 0.08 0.03 0.01"), true, 0.4 + 0.6 * k));
        break;
      }
      case "posterize": {
        const step = Math.round(96 - 64 * k);
        const levels = Array.from({ length: Math.ceil(256 / step) }, (_, i) => Math.min(1, (i * step + step / 2) / 255).toFixed(3)).join(" ");
        const fn = { type: "discrete", tableValues: levels };
        svg(tableFilter(fid, fn, fn, fn, false));
        break;
      }
      case "rgb-shake": {
        const px = Math.max(2, width * 0.015 * (0.3 + k)) * (Math.floor(time * 10) % 2 ? 1 : -1);
        svg(rgbSplitFilter(fid, px));
        break;
      }
      case "earthquake":
        jitter(0.05 * (0.4 + k), 0.03 + 0.04 * k, 20, 1.3);
        break;
      case "heartbeat": {
        const b = u % 1;
        const pulse = b < 0.12 ? Math.sin((Math.PI * b) / 0.12) : b >= 0.2 && b <= 0.32 ? 0.7 * Math.sin((Math.PI * (b - 0.2)) / 0.12) : 0;
        transforms.push(`scale(${1 + (0.05 + 0.12 * k) * pulse})`);
        break;
      }
      case "zoom-out":
        transforms.push(`scale(${1 + (0.15 + 0.45 * k) * (1 - ease(p))})`);
        break;
      case "lens-flare":
        layers.push(layer({ background: `radial-gradient(circle at ${15 + 70 * p}% 30%, rgba(255,250,220,1), transparent 12%), linear-gradient(transparent 28%, rgba(255,240,200,0.6) 30%, transparent 32%)`, mixBlendMode: "screen", opacity: 0.3 + 0.7 * k }, id));
        break;
      case "sparkle":
      case "snow":
      case "rain":
      case "bokeh":
      case "confetti":
        if (e.kind === "rain") filters.push("brightness(0.94) saturate(0.85)");
        layers.push(<ParticleLayer key={id} kind={e.kind} time={time} width={width} height={height} k={k} />);
        break;
      case "glow-pulse":
        filters.push(`brightness(${1 + (0.05 + 0.15 * k) * (0.5 + 0.5 * Math.sin(time * 6))}) saturate(1.1)`);
        break;
      case "neon-edges":
        svg(edgeFilter(fid, true));
        break;
      case "sketch":
        svg(edgeFilter(fid, false));
        break;
      case "kaleidoscope":
      case "split-screen":
        filters.push("saturate(1.2)"); // the real look is in the hover preview and the export
        break;
      case "flip-vertical":
        transforms.push("scaleY(-1)");
        break;
      case "warm":
        layers.push(layer({ background: "#ff9a3c", opacity: 0.25 * k, mixBlendMode: "soft-light" }, id));
        break;
      case "cool":
        layers.push(layer({ background: "#3c8dff", opacity: 0.3 * k, mixBlendMode: "soft-light" }, id));
        break;
      case "duotone":
        svg(tableFilter(fid, { type: "linear", slope: 0.92, intercept: 0.078 }, { type: "linear", slope: 0.353, intercept: 0.118 }, { type: "linear", slope: 0.43, intercept: 0.353 }, true, k));
        break;
      case "black-flash":
        if (random(time, 12, 91.7) > 0.6 - 0.3 * k) layers.push(layer({ background: "black" }, id));
        break;
      case "blur-in":
      case "blur-out": {
        const amount = e.kind === "blur-in" ? 1 - ease(p) : ease(p);
        filters.push(`blur(${amount * (6 + 18 * k) * (width / 1080) * 1.2}px)`);
        break;
      }
      case "impact": {
        const hit = u < 0.1 ? u / 0.1 : Math.exp(-(u - 0.1) * 5);
        transforms.push(`scale(${1 + (0.12 + 0.25 * k) * hit})`);
        if (u < 0.12) filters.push(`blur(${(2 + 4 * k) * (width / 1080)}px)`);
        break;
      }
      case "swing":
        transforms.push(`rotate(${(0.03 + 0.06 * k) * Math.sin(u * Math.PI * 1.8)}rad) scale(${1.1 + 0.1 * k})`);
        break;
      case "spin":
        transforms.push(`rotate(${2 * Math.PI * ease(p)}rad) scale(${Math.hypot(width, height) / Math.min(width, height) + 0.02})`);
        break;
      case "rainbow": {
        const shift = (time * 0.25 * 100) % 100;
        layers.push(layer({ background: `linear-gradient(120deg, #ff3d3d ${-shift}%, #ffd23d ${16 - shift}%, #4dff7a ${33 - shift}%, #3dd8ff ${50 - shift}%, #6a5cff ${66 - shift}%, #ff4df0 ${83 - shift}%, #ff3d3d ${100 - shift}%, #ffd23d ${116 - shift}%, #4dff7a ${133 - shift}%, #3dd8ff ${150 - shift}%, #6a5cff ${166 - shift}%, #ff4df0 ${183 - shift}%, #ff3d3d ${200 - shift}%)`, mixBlendMode: "screen", opacity: 0.15 + 0.35 * k }, id));
        break;
      }
      case "mist":
        layers.push(
          layer({ background: `radial-gradient(ellipse at ${30 + 20 * Math.sin(time * 0.4)}% ${40 + 10 * Math.sin(time * 0.25)}%, rgba(230,235,240,0.9), transparent 60%), radial-gradient(ellipse at ${75 - 15 * Math.sin(time * 0.3)}% 70%, rgba(220,225,232,0.8), transparent 55%), linear-gradient(transparent, rgba(220,225,232,0.4))`, mixBlendMode: "screen", opacity: 0.15 + 0.35 * k }, id),
        );
        break;
      default:
        break;
    }
  }
  if (noise) layers.push(<NoiseLayer key="noise" opacity={noise} />);
  return { filter: filters.join(" ") || "none", transform: transforms.join(" ") || "none", layers, defs };
}

// The whole-video colour looks (a theme's FX, studio/effects.py FX), close enough to judge
// in the player; the export uses the exact FFmpeg versions.
export function atmosphereLook(names = [], time = 0) {
  const filters = [];
  const layers = [];
  let noise = 0;
  const tint = (color, opacity, mode = "soft-light") => layers.push(layer({ background: color, opacity, mixBlendMode: mode }, `atm-${color}-${layers.length}`));
  const vignette = (strength) => layers.push(layer({ background: `radial-gradient(ellipse at center, transparent ${strength > 0.6 ? 45 : 58}%, rgba(0,0,0,${strength}) 100%)` }, `atm-vig-${layers.length}`));
  for (const name of names) {
    switch (name) {
      case "grain": noise = Math.max(noise, 0.1); break;
      case "heavy-grain": noise = Math.max(noise, 0.22); break;
      case "vignette": vignette(0.5); break;
      case "strong-vignette": vignette(0.75); break;
      case "flicker": filters.push(`brightness(${1 + 0.025 * Math.sin(2 * Math.PI * time * 7)})`); break;
      case "letterbox": layers.push(layer({ background: "linear-gradient(black 10%, transparent 10%, transparent 90%, black 90%)" }, "atm-bars")); break;
      case "sharpen": filters.push("contrast(1.05)"); break;
      case "soft-glow": filters.push("brightness(1.05) saturate(1.08)"); break;
      case "dreamy": filters.push("brightness(1.1) contrast(0.9) saturate(1.1)"); break;
      case "vhs": filters.push("saturate(1.25)"); noise = Math.max(noise, 0.1); break;
      case "warm": tint("#ff9a3c", 0.22); break;
      case "cool": tint("#3c8dff", 0.22); break;
      case "teal-orange": filters.push("contrast(1.08)"); tint("linear-gradient(135deg, #1aa6a6, #ff8a3c)", 0.28); break;
      case "golden-hour": filters.push("sepia(0.25) saturate(1.2)"); tint("#ffb347", 0.18); break;
      case "night": filters.push("brightness(0.88) saturate(0.8)"); tint("#2747a8", 0.3); break;
      case "sepia": filters.push("sepia(1)"); break;
      case "black-white": filters.push("grayscale(1)"); break;
      case "faded": filters.push("contrast(0.85) saturate(0.8) brightness(1.03)"); break;
      case "vivid": filters.push("saturate(1.35) contrast(1.08)"); break;
      case "dark-moody": filters.push("brightness(0.9) contrast(1.15) saturate(0.75)"); break;
      case "horror": filters.push("saturate(0.3) contrast(1.25) brightness(0.95)"); break;
      case "old-film": filters.push(`sepia(1) brightness(${1 + 0.03 * Math.sin(2 * Math.PI * time * 6)})`); vignette(0.6); noise = Math.max(noise, 0.18); break;
      default: break;
    }
  }
  if (noise) layers.push(<NoiseLayer key="atm-noise" opacity={noise} />);
  return { filter: filters.join(" "), layers };
}
