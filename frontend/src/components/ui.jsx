// Small building blocks shared by every page, so the whole app looks the same.
import { useEffect, useRef, useState } from "react";

export const input =
  "rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-sky-500";

const BUTTONS = {
  primary: "bg-gradient-to-r from-sky-500 to-indigo-500 text-white shadow-lg shadow-sky-900/30 hover:brightness-110",
  success: "bg-emerald-600 text-white hover:bg-emerald-500",
  danger: "border border-slate-700 text-slate-300 hover:border-red-500 hover:text-red-300",
  ghost: "border border-slate-700 text-slate-200 hover:border-slate-500 hover:bg-slate-800/60",
};

export function Button({ variant = "ghost", size = "md", className = "", ...props }) {
  const sizes = { sm: "px-3 py-1.5 text-xs", md: "px-4 py-2 text-sm" };
  return (
    <button
      type="button"
      {...props}
      className={`inline-flex items-center justify-center gap-2 rounded-lg font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${sizes[size]} ${BUTTONS[variant]} ${className}`}
    />
  );
}

export function Card({ title, subtitle, actions, children, className = "" }) {
  return (
    <section className={`rounded-2xl border border-slate-800 bg-slate-900/60 p-5 ${className}`}>
      {(title || actions) && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
          <div>
            {title && <h2 className="font-semibold">{title}</h2>}
            {subtitle && <p className="mt-1 text-sm text-slate-400">{subtitle}</p>}
          </div>
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

export function PageHeader({ title, subtitle, actions, eyebrow }) {
  return (
    <div className="mb-8 flex flex-wrap items-end justify-between gap-4">
      <div>
        {eyebrow && <div className="mb-1 text-xs font-semibold uppercase tracking-wider text-sky-400">{eyebrow}</div>}
        <h1 className="text-2xl font-bold sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-slate-400">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Tabs({ tabs, value, onChange }) {
  return (
    <div className="flex flex-wrap gap-1 rounded-xl border border-slate-800 bg-slate-900/60 p-1">
      {tabs.map((tab) => {
        const id = typeof tab === "string" ? tab : tab.id;
        const label = typeof tab === "string" ? tab : tab.label;
        return (
          <button
            key={id}
            type="button"
            onClick={() => onChange(id)}
            className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
              value === id ? "bg-slate-700 text-white shadow" : "text-slate-400 hover:text-slate-200"
            }`}
          >
            {label}
          </button>
        );
      })}
    </div>
  );
}

export function Chip({ active, children, ...props }) {
  return (
    <button
      type="button"
      {...props}
      className={`rounded-full px-3 py-1 text-xs font-medium transition ${
        active ? "bg-sky-500 text-white" : "bg-slate-800 text-slate-300 hover:bg-slate-700"
      }`}
    >
      {children}
    </button>
  );
}

export function Badge({ tone = "slate", children }) {
  const tones = {
    slate: "bg-slate-700/50 text-slate-300",
    green: "bg-emerald-500/15 text-emerald-300",
    sky: "bg-sky-500/15 text-sky-300",
    amber: "bg-amber-500/15 text-amber-300",
    pink: "bg-fuchsia-500/15 text-fuchsia-300",
  };
  return <span className={`rounded-md px-2 py-0.5 text-xs font-medium ${tones[tone]}`}>{children}</span>;
}

export function Notice({ tone = "info", children }) {
  const tones = {
    info: "border-sky-500/30 bg-sky-500/10 text-sky-200",
    warn: "border-amber-500/40 bg-amber-500/10 text-amber-200",
    error: "border-red-500/40 bg-red-500/10 text-red-200",
    ok: "border-emerald-500/30 bg-emerald-500/10 text-emerald-200",
  };
  return <div className={`rounded-lg border px-4 py-2 text-sm ${tones[tone]}`}>{children}</div>;
}

// A pop-up window. Closes with the ✕ button, the Escape key or a click outside.
export function Modal({ title, subtitle, onClose, children, wide = false }) {
  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    document.body.style.overflow = "hidden";
    return () => {
      window.removeEventListener("keydown", onKey);
      document.body.style.overflow = "";
    };
  }, [onClose]);
  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/70 p-4 backdrop-blur-sm sm:items-center"
      onMouseDown={(e) => e.target === e.currentTarget && onClose()}
    >
      <div
        role="dialog"
        aria-modal="true"
        className={`flex max-h-[90vh] w-full flex-col rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl ${wide ? "max-w-5xl" : "max-w-2xl"}`}
      >
        <div className="flex items-start justify-between gap-4 border-b border-slate-800 px-5 py-4">
          <div>
            <h2 className="text-lg font-semibold">{title}</h2>
            {subtitle && <p className="mt-0.5 text-sm text-slate-400">{subtitle}</p>}
          </div>
          <button onClick={onClose} className="rounded-lg px-2 text-xl text-slate-400 hover:bg-slate-800 hover:text-white" aria-label="Close">
            ✕
          </button>
        </div>
        <div className="overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}

// One shared player, so starting a new sample stops the previous one.
let shared = null;
const listeners = new Set();
function announce() {
  for (const fn of listeners) fn(shared?.dataset.key ?? null);
}

export function usePlayer() {
  const [playing, setPlaying] = useState(null);
  useEffect(() => {
    listeners.add(setPlaying);
    return () => listeners.delete(setPlaying);
  }, []);
  async function toggle(key, url) {
    if (shared && shared.dataset.key === key) {
      shared.pause();
      shared = null;
      announce();
      return;
    }
    if (shared) shared.pause();
    const audio = new Audio(url);
    audio.dataset.key = key;
    audio.onended = () => {
      if (shared === audio) shared = null;
      announce();
    };
    shared = audio;
    announce();
    try {
      await audio.play();
    } catch (err) {
      if (shared === audio) shared = null;
      announce();
      throw err;
    }
  }
  return { playing, toggle };
}

export function PlayButton({ playing, loading, onClick, title = "Listen" }) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={title}
      className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-sm transition ${
        playing ? "bg-sky-500 text-white" : "bg-slate-800 text-slate-200 hover:bg-slate-700"
      }`}
    >
      {loading ? <span className="h-3 w-3 animate-spin rounded-full border-2 border-white/30 border-t-white" /> : playing ? "■" : "▶"}
    </button>
  );
}

// Runs an async action with a busy label and an error message
export function useTask() {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const alive = useRef(true);
  useEffect(() => () => (alive.current = false), []);
  async function run(label, action) {
    setBusy(label);
    setError("");
    try {
      return await action();
    } catch (err) {
      if (alive.current) setError(err.message);
      return null;
    } finally {
      if (alive.current) setBusy("");
    }
  }
  return { busy, error, setError, run };
}
