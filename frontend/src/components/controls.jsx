// Small controls shared by the editor panels: tabs, switches, sliders, number boxes.
import { useEffect, useState } from "react";


export function Tabs({ tabs, value, onChange, small = false }) {
  return (
    <div className={`flex gap-1 ${small ? "rounded-lg bg-slate-950/70 p-1" : "border-b border-slate-800"}`}>
      {tabs.map(([id, label]) => (
        <button
          key={id}
          type="button"
          onClick={() => onChange(id)}
          className={
            small
              ? `flex-1 whitespace-nowrap rounded-md px-1.5 py-1 text-[11px] font-medium transition ${value === id ? "bg-slate-700 text-white" : "text-slate-400 hover:text-slate-200"}`
              : `-mb-px border-b-2 px-2.5 py-2 text-sm font-medium transition ${value === id ? "border-sky-400 text-sky-300" : "border-transparent text-slate-400 hover:text-slate-200"}`
          }
        >
          {label}
        </button>
      ))}
    </div>
  );
}

export function Switch({ checked, onChange, disabled, label }) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
      className={`relative h-5 w-9 shrink-0 rounded-full transition ${checked ? "bg-sky-500" : "bg-slate-700"} disabled:opacity-40`}
    >
      <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${checked ? "left-[18px]" : "left-0.5"}`} />
    </button>
  );
}

// A number box with ▲▼ that saves on Enter / leaving the box
export function Stepper({ value, onCommit, step = 1, min = -Infinity, max = Infinity, suffix = "", width = "w-20" }) {
  const [text, setText] = useState(String(value));
  useEffect(() => setText(String(value)), [value]);
  const commit = (n) => {
    if (Number.isNaN(n)) return setText(String(value));
    onCommit(Math.min(max, Math.max(min, n)));
  };
  return (
    <div className={`flex items-center rounded-lg border border-slate-700 bg-slate-950 ${width}`}>
      <input
        value={text}
        inputMode="decimal"
        onChange={(e) => setText(e.target.value)}
        onBlur={() => commit(Number(text))}
        onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
        className="min-w-0 flex-1 bg-transparent px-2 py-1 text-right text-sm tabular-nums outline-none"
      />
      {suffix && <span className="pr-1 text-xs text-slate-500">{suffix}</span>}
      <div className="flex flex-col border-l border-slate-700">
        <button type="button" onClick={() => commit(Number(value) + step)} className="px-1 text-[8px] leading-[10px] text-slate-400 hover:text-white">▲</button>
        <button type="button" onClick={() => commit(Number(value) - step)} className="px-1 text-[8px] leading-[10px] text-slate-400 hover:text-white">▼</button>
      </div>
    </div>
  );
}

// Slider + number box. Moving the slider previews live; letting go saves.
export function SliderRow({ label, value, min = 0, max = 100, step = 1, suffix = "", onLive, onCommit, disabled, scale = 1 }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  const shown = Math.round(v * scale * 100) / 100;
  return (
    <div className={disabled ? "opacity-40" : ""}>
      <div className="mb-1 text-xs text-slate-400">{label}</div>
      <div className="flex items-center gap-3">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={v}
          disabled={disabled}
          onChange={(e) => {
            const n = Number(e.target.value);
            setV(n);
            onLive?.(n);
          }}
          onPointerUp={() => onCommit(v)}
          onKeyUp={() => onCommit(v)}
          className="min-w-0 flex-1 accent-sky-500"
        />
        <Stepper value={shown} suffix={suffix} min={min * scale} max={max * scale} step={step * scale} onCommit={(n) => onCommit(n / scale)} />
      </div>
    </div>
  );
}

export function Section({ title, on, onToggle, onReset, children, soon, hint, open: startOpen = true }) {
  const [open, setOpen] = useState(startOpen);
  return (
    <div className="border-b border-slate-800 py-3 last:border-0">
      <div className="flex items-center gap-2">
        {onToggle && <input type="checkbox" checked={on} onChange={(e) => onToggle(e.target.checked)} className="h-4 w-4 accent-sky-500" aria-label={title} />}
        <button type="button" onClick={() => setOpen((o) => !o)} className="flex flex-1 items-center gap-1.5 text-left text-sm font-medium text-slate-200" title={hint}>
          {title}
          {soon && <span className="rounded bg-fuchsia-500/20 px-1.5 py-0.5 text-[9px] font-semibold uppercase text-fuchsia-300">Soon</span>}
          {children && <span className="text-[10px] text-slate-500">{open ? "▲" : "▼"}</span>}
        </button>
        {onReset && (
          <button type="button" onClick={onReset} title="Reset" className="text-slate-500 hover:text-white">
            ↺
          </button>
        )}
      </div>
      {open && children && <div className="mt-3 space-y-3">{children}</div>}
    </div>
  );
}

