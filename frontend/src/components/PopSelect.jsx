// A dropdown like CapCut's: click it and the choices pop up underneath, with a tick
// on the current one and an optional line explaining each choice.
import { useEffect, useRef, useState } from "react";

export default function PopSelect({ value, options, onChange, disabled = false, label }) {
  const [open, setOpen] = useState(false);
  const box = useRef(null);
  useEffect(() => {
    if (!open) return undefined;
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false);
    const key = (e) => e.key === "Escape" && setOpen(false);
    window.addEventListener("mousedown", close);
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("mousedown", close);
      window.removeEventListener("keydown", key);
    };
  }, [open]);
  const current = options.find((o) => o.value === value);
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        disabled={disabled}
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center justify-between rounded-md bg-slate-800 px-3 py-1.5 text-left text-sm font-medium text-slate-100 hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-40"
      >
        <span className="truncate">{current?.label ?? value}</span>
        <span className={`ml-2 text-[10px] text-slate-400 transition ${open ? "rotate-180" : ""}`}>▼</span>
      </button>
      {open && (
        <ul role="listbox" className="absolute left-0 right-0 z-50 mt-1 max-h-80 overflow-y-auto rounded-lg border border-slate-700 bg-slate-900 py-1 shadow-2xl">
          {options.map((o) => (
            <li key={o.value}>
              <button
                type="button"
                role="option"
                aria-selected={o.value === value}
                disabled={o.disabled}
                title={o.disabled ? o.why : undefined}
                onClick={() => {
                  onChange(o.value);
                  setOpen(false);
                }}
                className="flex w-full items-start gap-2 px-3 py-2 text-left hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-40"
              >
                <span className="w-3 shrink-0 text-sky-400">{o.value === value ? "✓" : ""}</span>
                <span>
                  <span className="block text-sm font-medium text-slate-100">{o.label}</span>
                  {o.description && <span className="block text-xs text-slate-500">{o.description}</span>}
                  {o.disabled && o.why && <span className="block text-xs text-amber-400/80">{o.why}</span>}
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
