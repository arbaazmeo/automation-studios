import { ArrowLeftRight, Film, Palette, Snowflake, Sparkles, Sun, Video, Zap } from "lucide-react";
// Effects and transitions, CapCut-style: point at a tile and it plays on your own
// picture; click + (or drag onto the timeline) to use it.
import { useEffect, useRef, useState } from "react";

import { api } from "../api.js";
import { Chip } from "../components/ui.jsx";

export const EFFECT_TYPE = "application/x-studio-effect";
const ICONS = { Basic: Sun, Retro: Film, Glitch: Zap, Motion: Video, Light: Sparkles, Particles: Snowflake, Color: Palette, Transition: ArrowLeftRight };
const HUES = { Basic: "from-slate-500 to-slate-700", Particles: "from-cyan-500 to-blue-700", Retro: "from-amber-600 to-rose-700", Glitch: "from-fuchsia-600 to-cyan-600", Motion: "from-sky-600 to-indigo-700", Light: "from-orange-400 to-rose-600", Color: "from-emerald-500 to-violet-600", Transition: "from-indigo-500 to-fuchsia-600" };
const previews = new Map(); // made once per session; the server keeps them too

const nice = (name) => name[0].toUpperCase() + name.slice(1).replaceAll("-", " ");

// One tile: shows its sample video while you point at it
function Tile({ label, category, request, active, onClick, onAdd, dragData, title }) {
  const [url, setUrl] = useState(null);
  const [state, setState] = useState("idle");
  const timer = useRef(null);
  const key = JSON.stringify(request.body) + request.path;

  const start = () => {
    clearTimeout(timer.current);
    timer.current = setTimeout(async () => {
      if (previews.has(key)) return setUrl(previews.get(key));
      setState("loading");
      try {
        const res = await api(request.path, { method: "POST", body: request.body });
        previews.set(key, res.url);
        setUrl(res.url);
        setState("idle");
      } catch {
        setState("error");
      }
    }, 350);
  };
  const stop = () => {
    clearTimeout(timer.current);
    setUrl(null);
    setState("idle");
  };
  useEffect(() => () => clearTimeout(timer.current), []);

  return (
    <div
      draggable={!!dragData}
      onDragStart={(e) => dragData && e.dataTransfer.setData(EFFECT_TYPE, JSON.stringify(dragData))}
      onMouseEnter={start}
      onMouseLeave={stop}
      onClick={onClick}
      title={title}
      className={`group relative cursor-pointer overflow-hidden rounded-lg ring-sky-400 transition hover:ring-2 ${active ? "ring-2 ring-sky-300" : ""} ${dragData ? "active:cursor-grabbing" : ""}`}
    >
      <div className={`flex aspect-video items-center justify-center bg-gradient-to-br ${HUES[category] ?? HUES.Basic} text-2xl`}>
        {url ? <video src={url} autoPlay loop muted playsInline className="h-full w-full object-cover" /> : <span className="drop-shadow">{(() => { const Glyph = ICONS[category] ?? Sparkles; return <Glyph strokeWidth={1.5} className="h-7 w-7" />; })()}</span>}
        {state === "loading" && <span className="absolute inset-0 flex items-center justify-center bg-black/40"><span className="h-5 w-5 animate-spin rounded-full border-2 border-white/30 border-t-white" /></span>}
      </div>
      <div className="flex items-center justify-between gap-1 bg-slate-900 px-1.5 py-1">
        <span className="truncate text-[11px] text-slate-200">{label}</span>
        {onAdd && (
          <button
            type="button"
            onClick={(e) => {
              e.stopPropagation();
              onAdd();
            }}
            title="Add at the playhead"
            className="rounded bg-sky-600 px-1.5 text-xs font-bold text-white hover:bg-sky-500"
          >
            +
          </button>
        )}
      </div>
    </div>
  );
}

export function EffectsGallery({ slug, aspect, time, onAdd }) {
  const [effects, setEffects] = useState([]);
  const [category, setCategory] = useState("");
  useEffect(() => {
    api("/effects").then(setEffects).catch(() => {});
  }, []);
  const categories = [...new Set(effects.map((e) => e.category))];
  const shown = effects.filter((e) => !category || e.category === category);
  const at = Math.round(time * 2) / 2; // previews use the picture under the playhead
  return (
    <div>
      <p className="mb-2 text-[11px] text-slate-500">Point to preview on your picture · + adds it at the playhead · or drag it onto the Effects track.</p>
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
        {shown.map((e) => (
          <Tile
            key={e.id}
            label={e.name}
            category={e.category}
            title={e.description}
            request={{ path: `/projects/${slug}/effects/preview`, body: { kind: e.id, aspect, at } }}
            onAdd={() => onAdd(e.id)}
            dragData={{ kind: e.id }}
          />
        ))}
      </div>
    </div>
  );
}

export function TransitionsGallery({ slug, aspect, time, transitions, current, target, onApply, onApplyAll }) {
  const [filter, setFilter] = useState("");
  const at = Math.round(time * 2) / 2;
  const groups = {
    New: ["flash", "glitch", "spin", "pull-in", "pull-out", "zoom-blur"],
    Fades: ["cut", "fade", "fade-fast", "fade-slow", "fade-black", "fade-white", "fade-grays", "pixel-dissolve", "distance"],
  };
  const shown = transitions.filter((t) => !filter || (groups[filter] ? groups[filter].includes(t) : !Object.values(groups).flat().includes(t)));
  return (
    <div>
      <p className="mb-2 text-[11px] text-slate-500">
        {target ? (
          <>
            Click to put a transition into <b className="text-slate-300">scene {target + 1}</b>.
          </>
        ) : (
          "Select a scene (or move the playhead onto one) to choose its transition."
        )}
      </p>
      <div className="mb-3 flex flex-wrap gap-1.5">
        {["", "New", "Fades", "Moves & shapes"].map((f) => (
          <Chip key={f || "all"} active={filter === f} onClick={() => setFilter(f)}>
            {f || "All"}
          </Chip>
        ))}
      </div>
      {current && (
        <button type="button" onClick={() => onApplyAll(current)} className="mb-3 w-full rounded-lg border border-slate-700 py-1.5 text-xs text-slate-300 hover:border-slate-500">
          Use “{nice(current)}” for every scene
        </button>
      )}
      <div className="grid grid-cols-2 gap-2">
        {shown.map((t) => (
          <Tile
            key={t}
            label={nice(t)}
            category="Transition"
            active={t === current}
            request={{ path: `/projects/${slug}/transitions/preview`, body: { name: t, aspect, at } }}
            onClick={() => target && onApply(t)}
          />
        ))}
      </div>
    </div>
  );
}
