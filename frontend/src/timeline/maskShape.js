// Masks for the live player: an SVG picture used as a CSS mask (the render uses
// studio/masks.py; the shapes match).

function shape(m, w, h) {
  const r = (m.size * Math.min(w, h)) / 2;
  const cx = w / 2;
  const cy = h / 2;
  switch (m.shape) {
    case "circle":
      return `<circle cx="${cx}" cy="${cy}" r="${r}"/>`;
    case "rectangle": {
      const rw = m.size * w;
      const rh = m.size * h;
      const round = (m.round / 100) * Math.min(rw, rh) / 2;
      return `<rect x="${cx - rw / 2}" y="${cy - rh / 2}" width="${rw}" height="${rh}" rx="${round}"/>`;
    }
    case "heart": {
      const k = r / 0.55; // the path spans about ±0.55 units
      return `<path transform="translate(${cx} ${cy + r * 0.05}) scale(${k})" d="M0 0.45 L-0.43 0.02 A0.25 0.25 0 0 1 0 -0.33 A0.25 0.25 0 0 1 0.43 0.02 Z"/>`;
    }
    case "star": {
      const points = [];
      for (let i = 0; i < 10; i++) {
        const angle = -Math.PI / 2 + (i * Math.PI) / 5;
        const radius = i % 2 ? r * 0.45 : r;
        points.push(`${cx + radius * Math.cos(angle)},${cy + radius * Math.sin(angle)}`);
      }
      return `<polygon points="${points.join(" ")}"/>`;
    }
    case "split":
      return `<rect x="0" y="0" width="${m.size * w}" height="${h}"/>`;
    default:
      return "";
  }
}

// CSS for a mask on a box of w × h pixels (empty object = no mask)
export function maskStyle(m, w, h) {
  if (!m || m.shape === "none" || !w || !h) return {};
  const blur = (m.feather / 100) * 0.25 * Math.min(w, h) * 0.5;
  const filter = `<filter id="f" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="${blur}"/></filter>`;
  const body = m.invert
    ? `<mask id="m"><rect width="${w}" height="${h}" fill="white"/><g fill="black" filter="url(#f)">${shape(m, w, h)}</g></mask><rect width="${w}" height="${h}" fill="white" mask="url(#m)"/>`
    : `<g fill="white" filter="url(#f)">${shape(m, w, h)}</g>`;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><defs>${filter}</defs>${body}</svg>`;
  const url = `url("data:image/svg+xml;utf8,${encodeURIComponent(svg)}")`;
  return { maskImage: url, WebkitMaskImage: url, maskSize: "100% 100%", WebkitMaskSize: "100% 100%", maskRepeat: "no-repeat", WebkitMaskRepeat: "no-repeat" };
}

// Overlay in / out animations for the live player (the render: render._overlay_motion)
export function overlayMotion(o, time, frame) {
  const since = time - o.start;
  const until = o.start + o.duration - time;
  const din = Math.min(o.anim_in_duration ?? 0.5, o.duration / 2);
  const dout = Math.min(o.anim_out_duration ?? 0.5, o.duration / 2);
  const pIn = Math.max(0, Math.min(1, since / din));
  const pOut = Math.max(0, Math.min(1, (dout - until) / dout));
  let opacity = 1;
  let scale = 1;
  let x = 0;
  let y = 0;
  const slides = { "slide-left": [1, 0], "slide-right": [-1, 0], "slide-up": [0, 1], "slide-down": [0, -1] };
  if (o.anim_in === "fade") opacity *= pIn;
  if (o.anim_out === "fade") opacity *= 1 - pOut;
  if (o.anim_in === "zoom") scale *= 0.3 + 0.7 * pIn;
  if (o.anim_in === "pop") scale *= pIn < 0.7 ? 0.5 + (0.6 * pIn) / 0.7 : 1.1 - (0.1 * (pIn - 0.7)) / 0.3;
  if (o.anim_out === "zoom" || o.anim_out === "pop") scale *= 1 - 0.95 * pOut;
  if (slides[o.anim_in]) {
    x += slides[o.anim_in][0] * frame.width * (1 - pIn);
    y += slides[o.anim_in][1] * frame.height * (1 - pIn);
  }
  if (slides[o.anim_out]) {
    x -= slides[o.anim_out][0] * frame.width * pOut;
    y -= slides[o.anim_out][1] * frame.height * pOut;
  }
  return { opacity, transform: `translate(${x}px, ${y}px) scale(${scale})` };
}
