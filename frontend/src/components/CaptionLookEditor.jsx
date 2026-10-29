// Every caption setting in one panel: template, font, colours, outline, box,
// animations and position. Used for all captions (Captions step and editor) and for
// a single caption (editor). `value` is what the caption looks like now (the style
// with all changes applied); onChange gets only what changed (null = back to the style).
import { useState } from "react";

import { Section, SliderRow, Stepper, Switch, Tabs } from "./controls.jsx";

export const WORD_ANIMATIONS = [
  ["karaoke", "Karaoke fill"],
  ["highlight", "Highlight spoken word"],
  ["pop", "Pop in, word by word"],
  ["bounce", "Bounce spoken word"],
  ["wobble", "Wobble spoken word"],
  ["word", "One word at a time"],
  ["typewriter", "Typewriter"],
  ["fade", "Fade"],
  ["slide", "Slide up"],
  ["static", "Still"],
];
export const IN_ANIMATIONS = [["none", "None"], ["fade", "Fade in"], ["pop", "Pop"], ["slide-up", "Slide up"], ["zoom", "Zoom in"]];
export const OUT_ANIMATIONS = [["none", "None"], ["fade", "Fade out"], ["pop", "Pop away"], ["slide-down", "Slide down"], ["zoom", "Zoom out"]];
export const LOOP_ANIMATIONS = [["none", "None"], ["pulse", "Pulse"], ["wobble", "Wobble"]];

const select = "w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm outline-none focus:border-sky-500";

function ColorRow({ label, value, onChange }) {
  const hex = (value ?? "#FFFFFF").slice(0, 7);
  return (
    <label className="flex items-center justify-between gap-2 text-xs text-slate-400">
      {label}
      <span className="flex items-center gap-1.5">
        <input type="color" value={hex} onChange={(e) => onChange(e.target.value.toUpperCase())} className="h-7 w-9 rounded border border-slate-700 bg-transparent" />
        <span className="w-16 font-mono text-[11px] uppercase text-slate-300">{hex}</span>
      </span>
    </label>
  );
}

function Toggle({ label, checked, onChange }) {
  return (
    <div className="flex items-center justify-between text-sm text-slate-300">
      {label}
      <Switch label={label} checked={!!checked} onChange={onChange} />
    </div>
  );
}

function Choice({ label, value, options, onChange }) {
  return (
    <label className="block text-xs text-slate-400">
      {label}
      <select value={value ?? "none"} onChange={(e) => onChange(e.target.value)} className={`${select} mt-1`}>
        {options.map(([v, text]) => (
          <option key={v} value={v}>
            {text}
          </option>
        ))}
      </select>
    </label>
  );
}

export default function CaptionLookEditor({ value, onChange, onReset, fonts, styles, onTemplate, template, tabs = ["style", "animation", "position"], single = false, textMode = false }) {
  const [tab, setTab] = useState(tabs[0]);
  const set = (changes) => onChange(changes, false);
  const live = (changes) => onChange(changes, true);
  const free = value.pos_x !== null && value.pos_x !== undefined;
  const names = { style: "Style", animation: "Animation", position: "Position" };

  return (
    <div>
      {tabs.length > 1 && <Tabs small value={tab} onChange={setTab} tabs={tabs.map((t) => [t, names[t]])} />}

      {tab === "style" && (
        <div>
          {styles && (
            <Section title="Template" onReset={onReset}>
              <select value={template} onChange={(e) => onTemplate(e.target.value)} className={select}>
                {template === "__mixed" && (
                  <option value="__mixed" disabled>
                    Choose a template for this caption…
                  </option>
                )}
                {styles.map((s) => (
                  <option key={s.name} value={s.name}>
                    {s.name} · {s.description}
                  </option>
                ))}
              </select>
              <p className="text-[11px] text-slate-500">A template replaces the look; the settings below fine-tune it.</p>
            </Section>
          )}
          <Section title="Text">
            <label className="block text-xs text-slate-400">
              Font
              <select value={value.font} onChange={(e) => set({ font: e.target.value })} className={`${select} mt-1`} style={{ fontFamily: `"${value.font}"` }}>
                {[...new Set([value.font, ...fonts])].map((f) => (
                  <option key={f} value={f} style={{ fontFamily: `"${f}"` }}>
                    {f}
                  </option>
                ))}
              </select>
            </label>
            <SliderRow label="Size" value={value.size} min={16} max={260} onLive={(n) => live({ size: n })} onCommit={(n) => set({ size: Math.round(n) })} />
            <div className="grid grid-cols-3 gap-2">
              {[
                ["bold", "B", "font-bold"],
                ["italic", "I", "italic"],
                ["uppercase", "AA", "tracking-wider"],
              ].map(([key, glyph, cls]) => (
                <button
                  key={key}
                  type="button"
                  title={key === "uppercase" ? "CAPITALS" : key}
                  onClick={() => set({ [key]: !value[key] })}
                  className={`rounded-lg border py-1.5 text-sm ${cls} ${value[key] ? "border-sky-500 bg-sky-500/15 text-sky-200" : "border-slate-700 text-slate-400 hover:border-slate-500"}`}
                >
                  {glyph}
                </button>
              ))}
            </div>
            <SliderRow label="Letter spacing" value={value.spacing} min={-5} max={30} onLive={(n) => live({ spacing: n })} onCommit={(n) => set({ spacing: n })} />
          </Section>
          <Section title="Colours">
            <ColorRow label="Text" value={value.color} onChange={(c) => set({ color: c })} />
            {!textMode && <ColorRow label="Spoken word" value={value.highlight} onChange={(c) => set({ highlight: c })} />}
            {!textMode && <ColorRow label="Key word (numbers, long words)" value={value.accent ?? value.highlight} onChange={(c) => set({ accent: c })} />}
            {textMode && value.glow && <ColorRow label="Glow" value={value.highlight} onChange={(c) => set({ highlight: c })} />}
          </Section>
          <Section title="Outline & shadow">
            <ColorRow label="Outline" value={value.outline_color} onChange={(c) => set({ outline_color: c })} />
            <SliderRow label="Outline width" value={value.outline} min={0} max={20} step={0.5} onLive={(n) => live({ outline: n })} onCommit={(n) => set({ outline: n })} />
            <SliderRow label="Shadow" value={value.shadow} min={0} max={20} step={0.5} onLive={(n) => live({ shadow: n })} onCommit={(n) => set({ shadow: n })} />
            <Toggle label="Glow" checked={value.glow} onChange={(on) => set({ glow: on })} />
          </Section>
          <Section title="Background">
            {!single && <Toggle label="Box behind the caption" checked={value.box} onChange={(on) => set({ box: on })} />}
            {value.box && <ColorRow label="Box colour" value={value.box_color} onChange={(c) => set({ box_color: c.slice(0, 7) + (value.box_color?.slice(7) || "") })} />}
            {!textMode && <Toggle label="Pill behind the spoken word" checked={value.word_box} onChange={(on) => set({ word_box: on })} />}
            {!textMode && value.word_box && (
              <>
                <ColorRow label="Pill colour" value={value.word_box_color} onChange={(c) => set({ word_box_color: c })} />
                <ColorRow label="Text on the pill" value={value.word_box_text} onChange={(c) => set({ word_box_text: c })} />
              </>
            )}
          </Section>
        </div>
      )}

      {tab === "animation" && (
        <div className="space-y-3 py-3">
          {!textMode && <Choice label="Words" value={value.animation} options={WORD_ANIMATIONS} onChange={(v) => set({ animation: v })} />}
          <Choice label="In (how it appears)" value={value.anim_in} options={IN_ANIMATIONS} onChange={(v) => set({ anim_in: v })} />
          <Choice label="Out (how it leaves)" value={value.anim_out} options={OUT_ANIMATIONS} onChange={(v) => set({ anim_out: v })} />
          <Choice label="Loop (while on screen)" value={value.anim_loop} options={LOOP_ANIMATIONS} onChange={(v) => set({ anim_loop: v })} />
        </div>
      )}

      {tab === "position" && (
        <div className="space-y-3 py-3">
          <div className="grid grid-cols-3 gap-2">
            {["top", "middle", "bottom"].map((p) => (
              <button
                key={p}
                type="button"
                onClick={() => (textMode ? set({ pos_x: 0.5, pos_y: { top: 0.14, middle: 0.5, bottom: 0.84 }[p] }) : set({ position: p, pos_x: null, pos_y: null }))}
                className={`rounded-lg border py-1.5 text-sm capitalize ${!textMode && !free && value.position === p ? "border-sky-500 bg-sky-500/15 text-sky-200" : "border-slate-700 text-slate-400 hover:border-slate-500"}`}
              >
                {p}
              </button>
            ))}
          </div>
          <p className="text-[11px] text-slate-500">Or drag the caption on the video to put it anywhere.</p>
          <div className={`grid grid-cols-2 gap-2 text-xs text-slate-400 ${free ? "" : "opacity-60"}`}>
            <label>
              Across (X)
              <Stepper value={Math.round((value.pos_x ?? 0.5) * 100)} min={0} max={100} suffix="%" width="w-full" onCommit={(n) => set({ pos_x: n / 100, pos_y: value.pos_y ?? 0.8 })} />
            </label>
            <label>
              Down (Y)
              <Stepper value={Math.round((value.pos_y ?? 0.8) * 100)} min={0} max={100} suffix="%" width="w-full" onCommit={(n) => set({ pos_y: n / 100, pos_x: value.pos_x ?? 0.5 })} />
            </label>
          </div>
          {free && !textMode && (
            <button type="button" onClick={() => set({ pos_x: null, pos_y: null })} className="text-xs text-sky-400 hover:underline">
              ↺ Back to {value.position}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

// The style with changes applied, in the order the render uses
export function effectiveLook(style, custom, look, settings) {
  const pick = (obj) => Object.fromEntries(Object.entries(obj ?? {}).filter(([, v]) => v !== null && v !== undefined));
  const out = { anim_in: "none", anim_out: "none", anim_loop: "none", pos_x: null, pos_y: null, ...style, ...pick(custom), ...pick(look) };
  if (!custom?.position && !look?.position && settings?.position) out.position = settings.position;
  if (custom?.uppercase == null && look?.uppercase == null && settings?.uppercase != null) out.uppercase = settings.uppercase;
  return out;
}
