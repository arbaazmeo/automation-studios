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

const layer = (style, key) => <div key={key} className="pointer-events-none absolute inset-0" style={style} />;

// What the active effects do to the picture right now: CSS filter, transform and layers
export function effectLook(effects, time, width) {
  const filters = [];
  const transforms = [];
  const layers = [];
  let noise = 0;
  for (const e of effects) {
    const k = e.intensity / 100;
    const u = time - e.start;
    const p = Math.max(0, Math.min(1, u / e.duration));
    const id = e.id;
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
      case "flash":
        if (u < 0.5) layers.push(layer({ background: "white", opacity: (1 - u / 0.5) * (0.4 + 0.6 * k) }, id));
        break;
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
      case "vhs":
        filters.push("saturate(1.35) contrast(1.1) blur(0.4px)");
        layers.push(layer({ background: `repeating-linear-gradient(0deg, rgba(0,0,0,${0.12 + 0.25 * k}) 0 1px, transparent 1px 4px)` }, id));
        noise = Math.max(noise, 0.15);
        break;
      case "old-film":
        filters.push(`sepia(1) brightness(${1 + (0.04 + 0.06 * k) * Math.sin(time * 37)})`);
        layers.push(layer({ background: "radial-gradient(ellipse at center, transparent 55%, rgba(0,0,0,0.55) 100%)" }, id));
        noise = Math.max(noise, 0.25);
        break;
      case "glitch":
        if (random(time, 12, 12.9898) > 0.75 - 0.45 * k) {
          transforms.push(`translateX(${(random(time, 12, 37.719) - 0.5) * width * 0.06}px)`);
          filters.push("hue-rotate(90deg) saturate(2)");
          noise = Math.max(noise, 0.35);
        }
        break;
      case "rgb-split":
        filters.push(`saturate(1.4) hue-rotate(${8 * k}deg)`);
        break;
      case "pixelate":
        filters.push(`blur(${1 + 2 * k}px) contrast(1.15)`);
        break;
      case "shake": {
        const a = width * 0.025 * (0.3 + k);
        transforms.push(`translate(${a * Math.sin(time * 53)}px, ${a * Math.cos(time * 47)}px) scale(1.1)`);
        break;
      }
      case "zoom-pulse":
        transforms.push(`scale(${1 + (0.04 + 0.12 * k) * Math.abs(Math.sin(u * Math.PI * 2))})`);
        break;
      case "zoom-in":
        transforms.push(`scale(${1 + (0.15 + 0.45 * k) * p})`);
        break;
      case "zoom-blur":
        transforms.push(`scale(${1 + (0.3 + 0.6 * k) * p})`);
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
        const bar = (6 + 8 * k) * Math.min(1, u / 0.4);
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
      case "thermal":
        filters.push(`invert(1) hue-rotate(180deg) saturate(${2 + 2 * k}) contrast(1.4)`);
        break;
      case "posterize":
        filters.push(`contrast(${1.3 + 0.5 * k}) saturate(1.4)`);
        break;
      case "rgb-shake":
        transforms.push(`translateX(${(Math.floor(time * 10) % 2 ? 1 : -1) * width * 0.008 * (0.3 + k)}px)`);
        filters.push("saturate(1.5)");
        break;
      case "earthquake": {
        const a = width * 0.06 * (0.4 + k);
        transforms.push(`translate(${a * Math.sin(time * 71) * Math.sin(time * 13)}px, ${a * Math.cos(time * 67) * Math.sin(time * 11)}px) scale(1.25)`);
        break;
      }
      case "heartbeat": {
        const b = u % 1;
        const pulse = b < 0.12 ? Math.sin((Math.PI * b) / 0.12) : b >= 0.2 && b <= 0.32 ? 0.7 * Math.sin((Math.PI * (b - 0.2)) / 0.12) : 0;
        transforms.push(`scale(${1 + (0.05 + 0.12 * k) * pulse})`);
        break;
      }
      case "zoom-out":
        transforms.push(`scale(${1 + (0.15 + 0.45 * k) * (1 - p)})`);
        break;
      case "lens-flare":
        layers.push(layer({ background: `radial-gradient(circle at ${15 + 70 * p}% 30%, rgba(255,250,220,1), transparent 12%), linear-gradient(transparent 28%, rgba(255,240,200,0.6) 30%, transparent 32%)`, mixBlendMode: "screen", opacity: 0.3 + 0.7 * k }, id));
        break;
      case "sparkle":
        noise = Math.max(noise, 0.12);
        filters.push("brightness(1.08)");
        break;
      case "glow-pulse":
        filters.push(`brightness(${1 + (0.05 + 0.15 * k) * (0.5 + 0.5 * Math.sin(time * 6))}) saturate(1.1)`);
        break;
      case "neon-edges":
        filters.push("contrast(2) saturate(2.5) brightness(0.7)");
        break;
      case "sketch":
        filters.push("grayscale(1) contrast(3) brightness(1.4) invert(0.1)");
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
        filters.push(`grayscale(${k}) sepia(${0.6 * k}) hue-rotate(${280 * k}deg) saturate(${1 + 1.5 * k})`);
        break;
      default:
        break;
    }
  }
  if (noise) layers.push(<NoiseLayer key="noise" opacity={noise} />);
  return { filter: filters.join(" ") || "none", transform: transforms.join(" ") || "none", layers };
}
