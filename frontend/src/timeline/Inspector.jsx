// The panel next to the player: settings for whatever is selected on the timeline.
// Pictures (scenes and overlays) get CapCut-style tabs: Video · Adjust · Animation · AI.
import { useEffect, useRef, useState } from "react";

import { formatTime } from "../api.js";
import { Button } from "../components/ui.jsx";
import { clipLength, isVideo, lineEnd, lineStart, lineText, sceneSpans } from "./model.js";
import { BLEND_MODES, DEFAULT_VISUAL, OVERLAY_VISUAL, naturalSizes, withDefaults } from "./visual.js";

const nice = (name) => name[0].toUpperCase() + name.slice(1).replaceAll("-", " ");
const field = "w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm outline-none focus:border-sky-500";

// ------------------------------------------------------------------ small controls

function Tabs({ tabs, value, onChange, small = false }) {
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

function Switch({ checked, onChange, disabled, label }) {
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
function Stepper({ value, onCommit, step = 1, min = -Infinity, max = Infinity, suffix = "", width = "w-20" }) {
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
function SliderRow({ label, value, min = 0, max = 100, step = 1, suffix = "", onLive, onCommit, disabled, scale = 1 }) {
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

function Section({ title, on, onToggle, onReset, children, soon, hint, open: startOpen = true }) {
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

const SOON = (what) => `${what} needs an AI model. It's on the roadmap and will appear here when it's ready.`;

// ------------------------------------------------------------------ picture tabs

function BasicTab({ v, set, live, video, boxFraction }) {
  const uniform = v.scale_x === v.scale_y;
  const [lockUniform, setLockUniform] = useState(uniform);
  const align = (where) => {
    const [fw, fh] = boxFraction(v);
    const dx = (1 - fw) / 2;
    const dy = (1 - fh) / 2;
    const move = { left: { x: -dx }, centerH: { x: 0 }, right: { x: dx }, top: { y: -dy }, centerV: { y: 0 }, bottom: { y: dy } }[where];
    set(move);
  };
  return (
    <>
      <Section title="Transform" onReset={() => set({ scale_x: 1, scale_y: 1, x: 0, y: 0, rotate: 0 })}>
        <SliderRow
          label="Scale"
          value={v.scale_x}
          min={0.05}
          max={5}
          step={0.01}
          scale={100}
          suffix="%"
          onLive={(n) => live(lockUniform ? { scale_x: n, scale_y: n } : { scale_x: n })}
          onCommit={(n) => set(lockUniform ? { scale_x: n, scale_y: n } : { scale_x: n })}
        />
        <div className="flex items-center justify-between text-sm text-slate-300">
          Uniform scale
          <Switch
            label="Uniform scale"
            checked={lockUniform}
            onChange={(on) => {
              setLockUniform(on);
              if (on) set({ scale_y: v.scale_x });
            }}
          />
        </div>
        {!lockUniform && (
          <SliderRow label="Scale height" value={v.scale_y} min={0.05} max={5} step={0.01} scale={100} suffix="%" onLive={(n) => live({ scale_y: n })} onCommit={(n) => set({ scale_y: n })} />
        )}
        <div className="grid grid-cols-[auto_1fr_1fr] items-center gap-2 text-xs text-slate-400">
          Position
          <div className="flex items-center gap-1">
            X <Stepper value={Math.round(v.x * 1000) / 10} step={1} min={-200} max={200} suffix="%" onCommit={(n) => set({ x: n / 100 })} />
          </div>
          <div className="flex items-center gap-1">
            Y <Stepper value={Math.round(v.y * 1000) / 10} step={1} min={-200} max={200} suffix="%" onCommit={(n) => set({ y: n / 100 })} />
          </div>
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-400">
          Rotate
          <Stepper value={v.rotate} step={1} min={-360} max={360} suffix="°" onCommit={(n) => set({ rotate: n })} />
          <button type="button" onClick={() => set({ rotate: ((v.rotate - 90 + 540) % 360) - 180 })} className="rounded-md border border-slate-700 px-2 py-1 hover:border-slate-500" title="Turn left 90°">
            ⟲
          </button>
          <button type="button" onClick={() => set({ rotate: ((v.rotate + 90 + 540) % 360) - 180 })} className="rounded-md border border-slate-700 px-2 py-1 hover:border-slate-500" title="Turn right 90°">
            ⟳
          </button>
        </div>
        <div className="grid grid-cols-6 overflow-hidden rounded-lg border border-slate-700">
          {[
            ["left", "⇤", "Align left"],
            ["centerH", "⇹", "Centre horizontally"],
            ["right", "⇥", "Align right"],
            ["top", "⤒", "Align top"],
            ["centerV", "⇳", "Centre vertically"],
            ["bottom", "⤓", "Align bottom"],
          ].map(([id, glyph, title]) => (
            <button key={id} type="button" title={title} onClick={() => align(id)} className="border-r border-slate-700 py-1.5 text-slate-300 last:border-0 hover:bg-slate-800">
              {glyph}
            </button>
          ))}
        </div>
      </Section>

      <Section title="Auto reframe (framing)" hint="How the picture fills each video shape" onReset={() => set({ fit: DEFAULT_VISUAL.fit })}>
        <Tabs
          small
          value={v.fit}
          onChange={(fit) => set({ fit })}
          tabs={[
            ["auto", "Auto"],
            ["fill", "Fill"],
            ["fit", "Fit"],
            ["blur", "Blur sides"],
          ]}
        />
        <p className="text-[11px] text-slate-500">Fill crops the edges, Fit shows the whole picture, Blur sides fills the gaps with a blurred copy. Auto picks for each shape.</p>
      </Section>

      <Section title="Blend" onReset={() => set({ opacity: 1, blend: "normal" })}>
        <SliderRow label="Opacity" value={v.opacity} min={0} max={1} step={0.01} scale={100} suffix="%" onLive={(n) => live({ opacity: n })} onCommit={(n) => set({ opacity: n })} />
        <div>
          <div className="mb-1 text-xs text-slate-400">Mode</div>
          <select value={v.blend} onChange={(e) => set({ blend: e.target.value })} className={field}>
            {BLEND_MODES.map((m) => (
              <option key={m} value={m}>
                {nice(m)}
              </option>
            ))}
          </select>
        </div>
      </Section>

      <Section title="Stabilize" on={v.stabilize > 0} onToggle={(on) => set({ stabilize: on ? 50 : 0 })} hint={video ? "Smooths shaky clips" : "For video clips"}>
        {video ? (
          v.stabilize > 0 && <SliderRow label="Strength" value={v.stabilize} onLive={(n) => live({ stabilize: n })} onCommit={(n) => set({ stabilize: n })} />
        ) : (
          <p className="text-[11px] text-slate-500">Only for video clips.</p>
        )}
      </Section>
      <Section title="Enhance quality" on={v.enhance} onToggle={(on) => set({ enhance: on })} hint="Clearer, crisper picture" />
      <Section title="Reduce image noise" on={v.denoise > 0} onToggle={(on) => set({ denoise: on ? 40 : 0 })}>
        {v.denoise > 0 && <SliderRow label="Strength" value={v.denoise} onLive={(n) => live({ denoise: n })} onCommit={(n) => set({ denoise: n })} />}
      </Section>
      <Section title="Remove flickers" on={v.deflicker} onToggle={(on) => set({ deflicker: on })} hint="Evens out flickering light in clips">
        {!video && <p className="text-[11px] text-slate-500">Only for video clips.</p>}
      </Section>
      <Section title="Motion blur" on={v.motion_blur > 0} onToggle={(on) => set({ motion_blur: on ? 40 : 0 })} hint="Smoother movement (shows in the rendered video)">
        {v.motion_blur > 0 && <SliderRow label="Strength" value={v.motion_blur} onLive={(n) => live({ motion_blur: n })} onCommit={(n) => set({ motion_blur: n })} />}
      </Section>

      <div className="mt-2 rounded-lg border border-fuchsia-500/20 bg-fuchsia-500/5 p-2">
        <div className="mb-1 px-1 text-[11px] font-semibold uppercase tracking-wide text-fuchsia-300">AI tools · coming soon</div>
        {["Optical flow", "AI remove", "AI expand", "AI remix", "Lip sync", "Relight", "AI movement", "Camera tracking"].map((name) => (
          <Section key={name} title={name} soon hint={SOON(name)} />
        ))}
      </div>
    </>
  );
}

function RemoveBgTab({ v, set, live }) {
  const c = v.chroma;
  const setC = (changes) => set({ chroma: changes });
  const liveC = (changes) => live({ chroma: changes });
  const pick = async () => {
    try {
      const { sRGBHex } = await new window.EyeDropper().open();
      setC({ color: sRGBHex.toUpperCase(), enabled: true });
    } catch {
      // cancelled
    }
  };
  return (
    <>
      <Section title="Auto removal" soon hint={SOON("Removing the background without a green screen")} />
      <Section title="Custom removal" soon hint={SOON("Brushing away parts of the background")} />
      <Section title="Chroma key" on={c.enabled} onToggle={(on) => setC({ enabled: on })} onReset={() => setC({ ...DEFAULT_VISUAL.chroma, enabled: c.enabled })}>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-400">Colour</span>
          <input type="color" value={c.color} onChange={(e) => setC({ color: e.target.value.toUpperCase(), enabled: true })} className="h-8 w-10 rounded border border-slate-700 bg-transparent" title="Choose the colour to remove" />
          {"EyeDropper" in window && (
            <button type="button" onClick={pick} title="Pick the colour from the screen" className="rounded-lg border border-slate-700 px-2 py-1 text-sm hover:border-slate-500" style={{ cursor: "crosshair" }}>
              💧 Pick
            </button>
          )}
          <input
            value={c.color}
            onChange={(e) => /^#[0-9a-fA-F]{6}$/.test(e.target.value) && setC({ color: e.target.value.toUpperCase() })}
            className="w-24 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 font-mono text-xs uppercase"
          />
        </div>
        <p className="text-[11px] text-slate-500">Pick the background colour (e.g. the green screen), then adjust the intensity.</p>
        <SliderRow label="Intensity" value={c.intensity} disabled={!c.enabled} onLive={(n) => liveC({ intensity: n })} onCommit={(n) => setC({ intensity: n })} />
        <SliderRow label="Feather edge" value={c.feather} disabled={!c.enabled} onLive={(n) => liveC({ feather: n })} onCommit={(n) => setC({ feather: n })} />
        <SliderRow label="Clean up edge" value={c.cleanup} disabled={!c.enabled} onLive={(n) => liveC({ cleanup: n })} onCommit={(n) => setC({ cleanup: n })} />
      </Section>
    </>
  );
}

const ADJUST = [
  ["brightness", "Brightness", -100],
  ["contrast", "Contrast", -100],
  ["saturation", "Saturation", -100],
  ["exposure", "Exposure", -100],
  ["temperature", "Temperature", -100],
  ["sharpen", "Sharpen", 0],
  ["vignette", "Vignette", 0],
];

function AdjustTab({ v, set, live }) {
  return (
    <Section title="Basic adjustments" onReset={() => set({ adjust: { ...DEFAULT_VISUAL.adjust } })}>
      {ADJUST.map(([key, label, min]) => (
        <SliderRow key={key} label={label} value={v.adjust[key]} min={min} max={100} onLive={(n) => live({ adjust: { [key]: n } })} onCommit={(n) => set({ adjust: { [key]: n } })} />
      ))}
    </Section>
  );
}

function ComingSoon({ title, items, note }) {
  return (
    <div className="py-3">
      <p className="text-sm text-slate-300">{title}</p>
      <div className="mt-3 grid grid-cols-3 gap-2">
        {items.map((name) => (
          <div key={name} className="flex h-16 cursor-not-allowed flex-col items-center justify-center rounded-lg border border-slate-800 bg-slate-950/50 text-[11px] text-slate-600">
            {name}
          </div>
        ))}
      </div>
      <p className="mt-3 text-[11px] text-slate-500">{note}</p>
    </div>
  );
}

function PictureInspector({ kind, item, index, doc, total, options, slug, time, actions, durations }) {
  const [tab, setTab] = useState("video");
  const [sub, setSub] = useState("basic");
  const overlay = kind === "overlay";
  const v = withDefaults(item.visual, overlay ? OVERLAY_VISUAL : DEFAULT_VISUAL);
  const video = isVideo(item.media);
  const target = overlay ? { type: "overlay", id: item.id } : { type: "scene", index };
  const set = (changes) => actions.visual(target, changes, false);
  const live = (changes) => actions.visual(target, changes, true);
  const fileInput = useRef(null);
  const url = item.media ? `/api/projects/${slug}/files/${item.media}` : null;
  const start = overlay ? item.start : sceneSpans(doc.scenes, total)[index].start;
  const end = overlay ? item.start + item.duration : sceneSpans(doc.scenes, total)[index].end;

  // How much of the frame the picture covers before scaling (for the align buttons)
  const boxFraction = () => {
    const nat = naturalSizes.get(item.media);
    if (!overlay || v.fit !== "fit" || !nat) return [v.scale_x, v.scale_y];
    const frameRatio = actions.frameRatio();
    const r = nat.w / nat.h;
    const [fw, fh] = r > frameRatio ? [1, frameRatio / r] : [r / frameRatio, 1];
    return [fw * v.scale_x, fh * v.scale_y];
  };

  return (
    <div>
      <div className="mb-3 flex items-center gap-3">
        <div className="h-12 w-20 shrink-0 overflow-hidden rounded-md bg-slate-800">
          {url && (video ? <video src={url} muted className="h-full w-full object-cover" /> : <img src={url} alt="" className="h-full w-full object-cover" />)}
        </div>
        <div className="min-w-0 flex-1">
          <div className="truncate text-sm font-semibold">{overlay ? `Overlay · layer ${item.layer + 1}` : `Scene ${index + 1}`}</div>
          <div className="text-xs text-slate-500">
            {formatTime(start)} – {formatTime(end)} · {(end - start).toFixed(1)}s
          </div>
        </div>
        <button type="button" onClick={() => fileInput.current.click()} title="Replace picture" className="rounded-lg border border-slate-700 px-2 py-1 text-xs hover:border-slate-500">
          Replace
        </button>
        <input ref={fileInput} type="file" accept="image/*,video/*" hidden onChange={(e) => (e.target.files[0] && actions.replacePicture(target, e.target.files[0]), (e.target.value = ""))} />
      </div>

      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          ["video", "Video"],
          ["adjust", "Adjust"],
          ["animation", "Animation"],
          ["ai", "AI"],
        ]}
      />
      <div className="mt-3">
        {tab === "video" && (
          <>
            <Tabs
              small
              value={sub}
              onChange={setSub}
              tabs={[
                ["basic", "Basic"],
                ["bg", "Remove BG"],
                ["mask", "Mask"],
                ["retouch", "Retouch"],
              ]}
            />
            {sub === "basic" && <BasicTab v={v} set={set} live={live} video={video} boxFraction={boxFraction} />}
            {sub === "bg" && <RemoveBgTab v={v} set={set} live={live} />}
            {sub === "mask" && (
              <ComingSoon title="Masks" items={["Split", "Filmstrip", "Circle", "Rectangle", "Heart", "Star", "Text", "Brush", "Pen"]} note="Show only part of a picture through a shape. Coming with Phase 10 (text & overlays)." />
            )}
            {sub === "retouch" && (
              <ComingSoon title="Retouch" items={["Face", "Body", "Hair", "Skin", "Face presets", "Body presets"]} note="Face and body retouching needs AI face detection. It's on the roadmap." />
            )}
          </>
        )}
        {tab === "adjust" && <AdjustTab v={v} set={set} live={live} />}
        {tab === "animation" &&
          (overlay ? (
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3 text-xs text-slate-400">
                <label>
                  Starts at (s)
                  <Stepper value={item.start} step={0.1} min={0} max={total} width="w-full" onCommit={(n) => actions.updateOverlay(item.id, { start: n })} />
                </label>
                <label>
                  Length (s)
                  <Stepper value={item.duration} step={0.1} min={0.1} max={total} width="w-full" onCommit={(n) => actions.updateOverlay(item.id, { duration: n })} />
                </label>
              </div>
              <div className="flex gap-2">
                <Button size="sm" className="flex-1" onClick={() => actions.updateOverlay(item.id, { layer: Math.min(19, item.layer + 1) })}>
                  ⬆ Bring forward
                </Button>
                <Button size="sm" className="flex-1" disabled={item.layer === 0} onClick={() => actions.updateOverlay(item.id, { layer: Math.max(0, item.layer - 1) })}>
                  ⬇ Send back
                </Button>
              </div>
              <ComingSoon title="In / out animations" items={["Fade", "Slide", "Zoom", "Pop", "Spin", "Bounce"]} note="Animations for overlays come with Phase 9 (effects & transitions)." />
            </div>
          ) : (
            <div className="space-y-4">
              {index > 0 && (
                <label className="block text-xs text-slate-400">
                  Transition into this scene
                  <select value={item.transition} onChange={(e) => actions.updateScene(index, { transition: e.target.value })} className={`${field} mt-1`}>
                    {options.transitions.map((t) => (
                      <option key={t} value={t}>
                        {nice(t)}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              <label className="block text-xs text-slate-400">
                Camera motion
                <select value={item.motion} onChange={(e) => actions.updateScene(index, { motion: e.target.value })} className={`${field} mt-1`}>
                  {options.motions.map((m) => (
                    <option key={m} value={m}>
                      {nice(m)}
                    </option>
                  ))}
                </select>
              </label>
              {item.text && <p className="rounded-lg bg-slate-950/60 p-2 text-xs text-slate-400">“{item.text}”</p>}
            </div>
          ))}
        {tab === "ai" && (
          <ComingSoon title="AI stylize" items={["Cartoon", "Anime", "Oil paint", "Sketch", "Cinematic", "3D"]} note="Restyling pictures with AI comes with the Image Studio (Phase 12)." />
        )}
      </div>

      <div className="mt-4 flex gap-2 border-t border-slate-800 pt-3">
        <Button size="sm" className="flex-1" onClick={actions.split}>
          ✂ Split at {formatTime(time)}
        </Button>
        <Button size="sm" variant="danger" onClick={actions.remove} disabled={!overlay && doc.scenes.length < 2}>
          Delete
        </Button>
      </div>
      {video && durations[item.media] && <p className="mt-2 text-[11px] text-slate-600">Clip length {durations[item.media].toFixed(1)}s</p>}
    </div>
  );
}

// ------------------------------------------------------------------ other items

function Shortcuts() {
  const keys = [
    ["Space", "Play / pause"],
    ["S", "Split at the playhead"],
    ["Delete", "Delete the selected item"],
    ["Ctrl + Z", "Undo"],
    ["Ctrl + Y", "Redo"],
    ["← →", "Step 1 frame (Shift: 1 second)"],
    ["Ctrl + wheel", "Zoom the timeline"],
  ];
  return (
    <div>
      <h3 className="font-semibold">Edit by hand</h3>
      <p className="mt-1 text-sm text-slate-400">
        Click anything on the timeline to change it. Drag to move, drag the edges to trim, drag a picture onto another scene to swap them. Drag pictures from Media onto the timeline.
      </p>
      <dl className="mt-4 space-y-1.5 text-xs">
        {keys.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-3">
            <dt>
              <kbd className="rounded border border-slate-700 bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300">{k}</kbd>
            </dt>
            <dd className="text-slate-400">{v}</dd>
          </div>
        ))}
      </dl>
      <p className="mt-4 text-xs text-slate-500">Changes save by themselves. Export to see the exact result.</p>
    </div>
  );
}

function NumberField({ value, onCommit, min = 0, max }) {
  return <Stepper value={value} step={0.1} min={min} max={max ?? Infinity} width="w-full" onCommit={onCommit} />;
}

function Volume({ value, onCommit, max = 1.5 }) {
  return <SliderRow label="Volume" value={value} min={0} max={max} step={0.01} scale={100} suffix="%" onCommit={onCommit} />;
}

export default function Inspector({ selection, doc, total, options, slug, durations, time, actions }) {
  const [lineDraft, setLineDraft] = useState("");
  const line = selection?.type === "line" ? doc.lines.find((l) => l.id === selection.id) : null;
  useEffect(() => setLineDraft(line ? lineText(line) : ""), [line?.id, line && lineText(line)]);

  if (!selection) return <Shortcuts />;

  if (selection.type === "scene" && doc.scenes[selection.index]) {
    return <PictureInspector key={`s${selection.index}`} kind="scene" item={doc.scenes[selection.index]} index={selection.index} doc={doc} total={total} options={options} slug={slug} time={time} actions={actions} durations={durations} />;
  }
  if (selection.type === "overlay") {
    const item = doc.overlays.find((o) => o.id === selection.id);
    if (item) return <PictureInspector key={item.id} kind="overlay" item={item} doc={doc} total={total} options={options} slug={slug} time={time} actions={actions} durations={durations} />;
  }

  if (selection.type === "clip") {
    const clip = doc.clips.find((c) => c.id === selection.id);
    if (!clip) return <Shortcuts />;
    const len = clipLength(clip, durations[clip.path], total);
    const set = (changes) => actions.updateClip(clip.id, changes);
    return (
      <div className="space-y-4">
        <div>
          <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase ${clip.kind === "music" ? "bg-sky-500/20 text-sky-300" : "bg-amber-500/20 text-amber-300"}`}>
            {clip.kind === "music" ? "Music" : "Sound effect"}
          </span>
          <h3 className="mt-1 truncate font-semibold">{clip.name || clip.path}</h3>
          <p className="text-xs text-slate-500">
            {formatTime(clip.start)} – {formatTime(clip.start + len)} · {len.toFixed(1)}s
          </p>
        </div>
        <div className="grid grid-cols-2 gap-3 text-xs text-slate-400">
          <label>
            Starts at (s)
            <NumberField value={clip.start} max={total} onCommit={(v) => set({ start: v })} />
          </label>
          <label>
            Length (s)
            <NumberField value={Number(len.toFixed(2))} min={0.1} onCommit={(v) => set({ duration: v })} />
          </label>
          <label>
            Fade in (s)
            <NumberField value={clip.fade_in} max={30} onCommit={(v) => set({ fade_in: v })} />
          </label>
          <label>
            Fade out (s)
            <NumberField value={clip.fade_out} max={30} onCommit={(v) => set({ fade_out: v })} />
          </label>
        </div>
        <Volume value={clip.volume} onCommit={(v) => set({ volume: v })} />
        <div className="space-y-2 text-sm text-slate-300">
          <label className="flex items-center justify-between">
            Repeat (loop) <Switch label="Loop" checked={clip.loop} onChange={(on) => set({ loop: on })} />
          </label>
          {clip.kind === "music" && (
            <label className="flex items-center justify-between">
              Quieter while the voice speaks <Switch label="Duck" checked={clip.duck} onChange={(on) => set({ duck: on })} />
            </label>
          )}
        </div>
        <div className="flex gap-2">
          <Button size="sm" className="flex-1" onClick={actions.split}>
            ✂ Split at {formatTime(time)}
          </Button>
          <Button size="sm" variant="danger" onClick={actions.remove}>
            Delete
          </Button>
        </div>
      </div>
    );
  }

  if (selection.type === "line" && line) {
    const applyText = () => lineDraft.trim() !== lineText(line) && actions.setLineText(line.id, lineDraft);
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold">Caption</h3>
          <span className="text-xs text-slate-500">
            {formatTime(lineStart(line))} – {formatTime(lineEnd(line))}
          </span>
        </div>
        <textarea
          value={lineDraft}
          rows={3}
          onChange={(e) => setLineDraft(e.target.value)}
          onBlur={applyText}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              e.currentTarget.blur();
            }
          }}
          className={field}
          style={{ cursor: "text" }}
        />
        <p className="text-xs text-slate-500">Press Enter to apply. Same number of words keeps each word's exact timing.</p>
        <div className="flex gap-2">
          <Button size="sm" className="flex-1" onClick={actions.split}>
            ✂ Split at {formatTime(time)}
          </Button>
          <Button size="sm" variant="danger" onClick={actions.remove}>
            Delete
          </Button>
        </div>
        <p className="text-xs text-slate-500">Caption style and colours are set in the Captions step.</p>
      </div>
    );
  }

  if (selection.type === "voice") {
    return (
      <div className="space-y-4">
        <h3 className="font-semibold">Voiceover</h3>
        <Volume value={doc.voiceVolume} max={2} onCommit={(v) => actions.setVoiceVolume(v)} />
        <p className="text-xs text-slate-500">The voiceover sets the video's length, so it can't be moved. Change it in the Script & voice step.</p>
      </div>
    );
  }
  return <Shortcuts />;
}
