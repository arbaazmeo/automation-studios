// Style & theme: the last step before exporting. One click gives the whole video a
// look (colours, transitions, camera motion and caption style); fine-tune below.
// Every change shows in the player straight away and can be undone (Ctrl+Z).
import { useState } from "react";

import { Chip } from "../components/ui.jsx";

const nice = (name) => name[0].toUpperCase() + name.slice(1).replaceAll("-", " ");
const select = "w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm outline-none focus:border-sky-500";

export default function ThemePanel({ doc, options, captionStyles = [], onTheme, onStyle, onClear, onNext, onClose }) {
  const [category, setCategory] = useState("");
  const themes = options.templates ?? [];
  const categories = [...new Set(themes.map((t) => t.category))];
  const transition = doc.scenes[1]?.transition ?? doc.scenes[0]?.transition ?? "fade";
  const motion = doc.scenes[0]?.motion ?? "auto";
  const fx = doc.fx ?? [];
  const toggleFx = (name) => onStyle({ fx: fx.includes(name) ? fx.filter((f) => f !== name) : [...fx, name] });
  const captionsOn = doc.captions?.enabled;

  return (
    <div className="flex h-full flex-col">
      <div className="mb-3 flex items-start justify-between gap-2">
        <div>
          <div className="text-[10px] font-semibold uppercase tracking-wider text-fuchsia-300">Before you export</div>
          <h3 className="text-lg font-semibold">🎨 Style & theme</h3>
          <p className="text-xs text-slate-400">One click styles the whole video. Watch the player, then export.</p>
        </div>
        {onClose && (
          <button type="button" onClick={onClose} title="Close" className="rounded px-1.5 text-slate-400 hover:bg-slate-800 hover:text-white">
            ✕
          </button>
        )}
      </div>

      <div className="mb-2 flex flex-wrap gap-1.5">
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
        {themes
          .filter((t) => !category || t.category === category)
          .map((t) => {
            const on = doc.stylePreset === t.name;
            return (
              <button
                key={t.name}
                type="button"
                onClick={() => onTheme(t)}
                title={`${t.description}: ${nice(t.transition)} transitions, ${nice(t.motion)} motion${t.caption_style ? `, ${nice(t.caption_style)} captions` : ""}`}
                className={`overflow-hidden rounded-lg text-left ring-2 transition ${on ? "ring-fuchsia-400" : "ring-transparent hover:ring-slate-500"}`}
              >
                <div className="relative flex h-12 items-end p-1.5" style={{ background: `linear-gradient(135deg, ${t.colors[0]}, ${t.colors[1]})` }}>
                  <span className="text-xs font-bold text-white drop-shadow">{nice(t.name)}</span>
                  {on && <span className="absolute right-1.5 top-1 rounded-full bg-fuchsia-500 px-1.5 text-[10px] font-bold text-white">✓</span>}
                </div>
                <div className="truncate bg-slate-900 px-1.5 py-1 text-[10px] text-slate-400">{t.description}</div>
              </button>
            );
          })}
      </div>

      <h4 className="mt-5 text-xs font-semibold uppercase tracking-wider text-slate-400">Fine-tune</h4>
      <div className="mt-2 space-y-3">
        <div>
          <div className="mb-1 text-xs text-slate-400">Colour look & filters (combine)</div>
          <div className="flex flex-wrap gap-1">
            {(options.fx ?? []).map((name) => (
              <button
                key={name}
                type="button"
                onClick={() => toggleFx(name)}
                className={`rounded-full border px-2 py-0.5 text-[11px] ${fx.includes(name) ? "border-fuchsia-500 bg-fuchsia-500/15 text-fuchsia-200" : "border-slate-700 text-slate-400 hover:border-slate-500"}`}
              >
                {nice(name)}
              </button>
            ))}
          </div>
        </div>
        <label className="block text-xs text-slate-400">
          Transition (every scene)
          <select value={transition} onChange={(e) => onStyle({ transition: e.target.value })} className={`${select} mt-1`}>
            {(options.transitions ?? []).map((t) => (
              <option key={t} value={t}>
                {nice(t)}
              </option>
            ))}
          </select>
        </label>
        <label className="block text-xs text-slate-400">
          Camera motion (every scene)
          <select value={motion} onChange={(e) => onStyle({ motion: e.target.value })} className={`${select} mt-1`}>
            {(options.motions ?? []).map((m) => (
              <option key={m} value={m}>
                {m === "auto" ? "Auto mix" : nice(m)}
              </option>
            ))}
          </select>
        </label>
        {captionsOn && (
          <label className="block text-xs text-slate-400">
            Caption style
            <select value={doc.captions.style} onChange={(e) => onStyle({ captionStyle: e.target.value })} className={`${select} mt-1`}>
              {[...new Set(captionStyles.map((s) => s.category))].map((cat) => (
                <optgroup key={cat} label={cat}>
                  {captionStyles
                    .filter((s) => s.category === cat)
                    .map((s) => (
                      <option key={s.name} value={s.name}>
                        {nice(s.name)} · {s.description}
                      </option>
                    ))}
                </optgroup>
              ))}
            </select>
          </label>
        )}
        {(fx.length > 0 || doc.stylePreset) && (
          <button type="button" onClick={onClear} className="text-xs text-sky-400 hover:underline">
            ↺ Remove the theme's colours
          </button>
        )}
      </div>

      {onNext && (
        <div className="sticky -bottom-4 -mx-4 mt-auto border-t border-slate-800 bg-slate-900 px-4 pb-4 pt-3">
          <button type="button" onClick={onNext} className="w-full rounded-lg bg-gradient-to-r from-cyan-500 to-sky-500 py-2.5 text-sm font-semibold text-slate-950 hover:brightness-110">
            Next: export settings ⇪
          </button>
          <p className="mt-1.5 text-center text-[11px] text-slate-500">Changed your mind? Ctrl+Z undoes any style change.</p>
        </div>
      )}
    </div>
  );
}
