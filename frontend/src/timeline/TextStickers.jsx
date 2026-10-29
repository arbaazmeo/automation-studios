// The Text and Stickers tabs of the editor's left panel.
import { useEffect, useState } from "react";

import { api } from "../api.js";
import { Chip } from "../components/ui.jsx";

const SAMPLE = { Titles: "TITLE", Text: "Your text", Labels: "Label" };

function hexToCss(hex) {
  if (!hex || hex.length < 9) return hex;
  const alpha = 1 - parseInt(hex.slice(7, 9), 16) / 255;
  return `${hex.slice(0, 7)}${Math.round(alpha * 255).toString(16).padStart(2, "0")}`;
}

// A small look-alike of a text template (the video uses the exact one)
export function TextSample({ style, text }) {
  return (
    <span
      style={{
        fontFamily: `"${style.font}", sans-serif`,
        fontWeight: style.bold ? 800 : undefined,
        fontStyle: style.italic ? "italic" : undefined,
        fontSize: 20,
        letterSpacing: style.spacing ? style.spacing / 4 : undefined,
        color: style.color,
        textTransform: style.uppercase ? "uppercase" : undefined,
        background: style.box ? hexToCss(style.box_color) : undefined,
        padding: style.box ? "2px 8px" : undefined,
        borderRadius: 4,
        WebkitTextStroke: style.box ? undefined : `${Math.min(3, style.outline / 3)}px ${style.outline_color}`,
        paintOrder: "stroke fill",
        textShadow: style.glow ? `0 0 8px ${style.highlight}` : undefined,
      }}
    >
      {text}
    </span>
  );
}

export function TextGallery({ onAdd }) {
  const [styles, setStyles] = useState([]);
  const [category, setCategory] = useState("");
  useEffect(() => {
    api("/text-styles").then(setStyles).catch(() => {});
  }, []);
  const categories = [...new Set(styles.map((s) => s.category))];
  return (
    <div>
      <p className="mb-2 text-[11px] text-slate-500">+ adds the text at the playhead. Click it on the timeline to type, restyle and animate it; drag it on the video to place it.</p>
      <div className="mb-3 flex flex-wrap gap-1.5">
        <Chip active={!category} onClick={() => setCategory("")}>
          All
        </Chip>
        {categories.map((c) => (
          <Chip key={c} active={category === c} onClick={() => setCategory(c)}>
            {c}
          </Chip>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-2">
        {styles
          .filter((s) => !category || s.category === category)
          .map((s) => (
            <button
              key={s.name}
              type="button"
              onClick={() => onAdd(s.name)}
              title={s.description}
              className="group overflow-hidden rounded-lg border border-slate-800 text-left hover:border-sky-500"
            >
              <div className="flex h-16 items-center justify-center bg-gradient-to-br from-slate-600 to-slate-800 px-1">
                <TextSample style={s} text={SAMPLE[s.category] ?? "Text"} />
              </div>
              <div className="flex items-center justify-between bg-slate-900 px-1.5 py-1 text-[11px] text-slate-200">
                <span className="truncate">{s.name.replaceAll("-", " ")}</span>
                <span className="rounded bg-sky-600 px-1.5 font-bold text-white group-hover:bg-sky-500">+</span>
              </div>
            </button>
          ))}
      </div>
    </div>
  );
}

export function StickerGallery({ onAdd }) {
  const [stickers, setStickers] = useState([]);
  const [category, setCategory] = useState("");
  useEffect(() => {
    api("/stickers").then(setStickers).catch(() => {});
  }, []);
  const categories = [...new Set(stickers.map((s) => s.category))];
  return (
    <div>
      <p className="mb-2 text-[11px] text-slate-500">Click a sticker to put it on the video at the playhead. Free emoji by Twemoji: the credit is added to your video description automatically.</p>
      <div className="mb-3 flex flex-wrap gap-1.5">
        <Chip active={!category} onClick={() => setCategory("")}>
          All
        </Chip>
        {categories.map((c) => (
          <Chip key={c} active={category === c} onClick={() => setCategory(c)}>
            {c}
          </Chip>
        ))}
      </div>
      <div className="grid grid-cols-4 gap-1.5">
        {stickers
          .filter((s) => !category || s.category === category)
          .map((s) => (
            <button key={s.id} type="button" onClick={() => onAdd(s.id)} title={s.name} className="rounded-lg p-1.5 transition hover:scale-110 hover:bg-slate-800">
              <img src={`/api/sticker-files/${s.file}`} alt={s.name} loading="lazy" className="aspect-square w-full" />
            </button>
          ))}
      </div>
    </div>
  );
}
