import { Scissors, Trash2 } from "lucide-react";
// The panel next to the player: settings for whatever is selected on the timeline.
// Pictures (scenes and overlays) get CapCut-style tabs: Video · Adjust · Animation · AI.
import { useEffect, useRef, useState } from "react";

import { formatTime } from "../api.js";
import CaptionLookEditor, { effectiveLook } from "../components/CaptionLookEditor.jsx";
import { Section, SliderRow, Stepper, Switch, Tabs } from "../components/controls.jsx";
import { Button } from "../components/ui.jsx";
import { clipLength, isVideo, lineEnd, lineStart, lineText, sceneSpans } from "./model.js";
import { BLEND_MODES, DEFAULT_VISUAL, OVERLAY_VISUAL, naturalSizes, withDefaults } from "./visual.js";

const nice = (name) => name[0].toUpperCase() + name.slice(1).replaceAll("-", " ");
const field = "w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm outline-none focus:border-sky-500";

const MASKS = [
  ["none", "None", "○"],
  ["circle", "Circle", "●"],
  ["rectangle", "Rectangle", "▬"],
  ["heart", "Heart", "♥"],
  ["star", "Star", "★"],
  ["split", "Split", "◧"],
];

function MaskTab({ v, set, live }) {
  const m = v.mask ?? { shape: "none", size: 0.8, feather: 10, round: 0, invert: false };
  const setM = (changes) => set({ mask: changes });
  const liveM = (changes) => live({ mask: changes });
  return (
    <div className="space-y-3 py-3">
      <div className="grid grid-cols-3 gap-2">
        {MASKS.map(([id, label, glyph]) => (
          <button
            key={id}
            type="button"
            onClick={() => setM({ shape: id })}
            className={`flex flex-col items-center rounded-lg border py-2 text-xs ${m.shape === id ? "border-sky-500 bg-sky-500/15 text-sky-200" : "border-slate-700 text-slate-400 hover:border-slate-500"}`}
          >
            <span className="text-lg leading-none">{glyph}</span>
            {label}
          </button>
        ))}
      </div>
      {m.shape !== "none" && (
        <>
          <SliderRow label={m.shape === "split" ? "Where it splits" : "Size"} value={m.size} min={0.05} max={1.5} step={0.01} scale={100} suffix="%" onLive={(n) => liveM({ size: n })} onCommit={(n) => setM({ size: n })} />
          <SliderRow label="Feather (soft edge)" value={m.feather} onLive={(n) => liveM({ feather: n })} onCommit={(n) => setM({ feather: n })} />
          {m.shape === "rectangle" && <SliderRow label="Rounded corners" value={m.round} onLive={(n) => liveM({ round: n })} onCommit={(n) => setM({ round: n })} />}
          <div className="flex items-center justify-between text-sm text-slate-300">
            Invert (hide the shape instead)
            <Switch label="Invert" checked={m.invert} onChange={(on) => setM({ invert: on })} />
          </div>
        </>
      )}
      <p className="text-[11px] text-slate-500">The mask moves and scales with the picture. Combine it with Remove BG for cut-outs.</p>
    </div>
  );
}

const OVERLAY_ANIMS = [
  ["none", "None"],
  ["fade", "Fade"],
  ["slide-left", "Slide from the right"],
  ["slide-right", "Slide from the left"],
  ["slide-up", "Slide up"],
  ["slide-down", "Slide down"],
  ["zoom", "Zoom"],
  ["pop", "Pop"],
];

function OverlayAnimations({ item, onChange }) {
  const select = "mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm";
  return (
    <div className="space-y-3">
      {[
        ["anim_in", "anim_in_duration", "In (how it appears)"],
        ["anim_out", "anim_out_duration", "Out (how it leaves)"],
      ].map(([key, length, label]) => (
        <div key={key} className="grid grid-cols-[1fr_auto] items-end gap-2 text-xs text-slate-400">
          <label>
            {label}
            <select value={item[key] ?? "none"} onChange={(e) => onChange({ [key]: e.target.value })} className={select}>
              {OVERLAY_ANIMS.map(([id, name]) => (
                <option key={id} value={id}>
                  {key === "anim_out" ? name.replace("from the right", "to the left").replace("from the left", "to the right") : name}
                </option>
              ))}
            </select>
          </label>
          <Stepper value={item[length] ?? 0.5} step={0.1} min={0.1} max={5} suffix="s" onCommit={(n) => onChange({ [length]: n })} />
        </div>
      ))}
    </div>
  );
}

function SpeedRow({ value, onChange }) {
  return (
    <div className="space-y-2">
      <SliderRow label="Speed" value={value} min={0.25} max={4} step={0.05} suffix="×" onCommit={onChange} />
      <div className="flex gap-1">
        {[0.5, 1, 1.5, 2].map((s) => (
          <button key={s} type="button" onClick={() => onChange(s)} className={`flex-1 rounded-md border py-1 text-xs ${value === s ? "border-sky-500 text-sky-200" : "border-slate-700 text-slate-400 hover:border-slate-500"}`}>
            {s}×
          </button>
        ))}
      </div>
      <p className="text-[11px] text-slate-500">Below 1× is slow motion. Video clips only.</p>
    </div>
  );
}

function TextInspector({ clip, time, actions, captionKit }) {
  const { fonts, textStyles } = captionKit;
  const [tab, setTab] = useState("text");
  const [draft, setDraft] = useState(clip.text);
  useEffect(() => setDraft(clip.text), [clip.text]);
  const template = textStyles.find((s) => s.name === clip.template) ?? textStyles[0];
  if (!template) return null;
  const pick = (o) => Object.fromEntries(Object.entries(o ?? {}).filter(([, val]) => val !== null && val !== undefined));
  const value = { pos_x: 0.5, pos_y: 0.45, anim_in: "none", anim_out: "none", anim_loop: "none", ...template, ...pick(clip.look) };
  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h3 className="font-semibold">Text</h3>
          <span className="text-xs text-slate-500">
            {formatTime(clip.start)} – {formatTime(clip.start + clip.duration)}
          </span>
        </div>
        <div className="flex gap-1">
          <Button size="sm" onClick={actions.split} title={`Split at ${formatTime(time)}`}>
            <Scissors className="h-4 w-4" />
          </Button>
          <Button size="sm" variant="danger" onClick={actions.remove} title="Delete">
            <Trash2 className="h-4 w-4" />
          </Button>
        </div>
      </div>
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          ["text", "Text"],
          ["style", "Style"],
          ["animation", "Animation"],
          ["position", "Position"],
        ]}
      />
      {tab === "text" ? (
        <div className="space-y-2 pt-3">
          <textarea
            value={draft}
            rows={4}
            maxLength={500}
            onChange={(e) => setDraft(e.target.value)}
            onBlur={() => draft.trim() && draft !== clip.text && actions.updateText(clip.id, { text: draft })}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm outline-none focus:border-sky-500"
            style={{ cursor: "text" }}
          />
          <p className="text-[11px] text-slate-500">Saved when you click outside the box. New lines stay as new lines.</p>
        </div>
      ) : (
        <div className="pt-3">
          <CaptionLookEditor
            key={tab}
            tabs={[tab]}
            textMode
            value={value}
            fonts={fonts}
            styles={tab === "style" ? textStyles : null}
            template={clip.template}
            onTemplate={(name) => actions.updateText(clip.id, { template: name, look: { pos_x: clip.look?.pos_x, pos_y: clip.look?.pos_y } })}
            onReset={() => actions.updateText(clip.id, { look: {} })}
            onChange={(changes, live) => actions.textLook(clip.id, changes, live)}
          />
        </div>
      )}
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
              Pick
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
            {sub === "mask" && <MaskTab v={v} set={set} live={live} />}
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
                  Bring forward
                </Button>
                <Button size="sm" className="flex-1" disabled={item.layer === 0} onClick={() => actions.updateOverlay(item.id, { layer: Math.max(0, item.layer - 1) })}>
                  Send back
                </Button>
              </div>
              <OverlayAnimations item={item} onChange={(changes) => actions.updateOverlay(item.id, changes)} />
              {video && <SpeedRow value={item.speed ?? 1} onChange={(speed) => actions.updateOverlay(item.id, { speed })} />}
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
              {video && <SpeedRow value={item.speed ?? 1} onChange={(speed) => actions.updateScene(index, { speed })} />}
              {item.text && <p className="rounded-lg bg-slate-950/60 p-2 text-xs text-slate-400">“{item.text}”</p>}
            </div>
          ))}
        {tab === "ai" && (
          <ComingSoon title="AI stylize" items={["Cartoon", "Anime", "Oil paint", "Sketch", "Cinematic", "3D"]} note="Restyling pictures with AI comes with the Image Studio (Phase 12)." />
        )}
      </div>

      <div className="mt-4 flex gap-2 border-t border-slate-800 pt-3">
        <Button size="sm" className="flex-1" onClick={actions.split}>
          <Scissors className="mr-1 inline h-3.5 w-3.5" />Split at {formatTime(time)}
        </Button>
        <Button size="sm" variant="danger" onClick={actions.remove} disabled={!overlay && doc.scenes.length < 2}>
          Delete
        </Button>
      </div>
      {video && durations[item.media] && <p className="mt-2 text-[11px] text-slate-600">Clip length {durations[item.media].toFixed(1)}s</p>}
    </div>
  );
}

// ------------------------------------------------------------------ captions

function WordChips({ line, active, onPick }) {
  return (
    <div className="flex flex-wrap gap-1">
      {line.words.map((w, i) => (
        <button
          key={`${i}-${w.text}`}
          type="button"
          onClick={() => onPick(i === active ? null : i)}
          className={`rounded-md border px-2 py-0.5 text-sm ${i === active ? "border-sky-400 bg-sky-500/20 text-white" : "border-slate-700 text-slate-300 hover:border-slate-500"}`}
          style={{ color: w.word_look?.color, fontWeight: w.word_look?.bold || w.word_look?.emphasis ? 800 : undefined, fontStyle: w.word_look?.italic ? "italic" : undefined }}
        >
          {w.text}
          {w.word_look && <span className="ml-1 text-[9px] text-sky-300">●</span>}
        </button>
      ))}
    </div>
  );
}

function WordEditor({ word, onChange }) {
  const wl = word.word_look ?? {};
  return (
    <div className="space-y-3 rounded-lg border border-slate-800 bg-slate-950/60 p-3">
      <div className="flex items-center justify-between text-xs text-slate-400">
        Only “{word.text}”
        {word.word_look && (
          <button type="button" onClick={() => onChange(null)} className="text-sky-400 hover:underline">
            ↺ Reset word
          </button>
        )}
      </div>
      <button
        type="button"
        onClick={() => onChange({ emphasis: !wl.emphasis })}
        className={`w-full rounded-lg border py-1.5 text-sm font-semibold ${wl.emphasis ? "border-amber-400 bg-amber-500/15 text-amber-200" : "border-slate-700 text-slate-300 hover:border-slate-500"}`}
      >
        Emphasize (key colour, bigger, bold)
      </button>
      <div className="flex items-center gap-2 text-xs text-slate-400">
        Colour
        <input type="color" value={(wl.color ?? "#FFFFFF").slice(0, 7)} onChange={(e) => onChange({ color: e.target.value.toUpperCase() })} className="h-7 w-9 rounded border border-slate-700 bg-transparent" />
        <button type="button" onClick={() => onChange({ bold: !wl.bold })} className={`rounded border px-2 py-0.5 font-bold ${wl.bold ? "border-sky-500 text-sky-200" : "border-slate-700"}`}>
          B
        </button>
        <button type="button" onClick={() => onChange({ italic: !wl.italic })} className={`rounded border px-2 py-0.5 italic ${wl.italic ? "border-sky-500 text-sky-200" : "border-slate-700"}`}>
          I
        </button>
      </div>
      <SliderRow label="Size" value={wl.size ?? 1} min={0.4} max={2.5} step={0.05} scale={100} suffix="%" onCommit={(n) => onChange({ size: n })} />
    </div>
  );
}

function CaptionInspector({ line, doc, time, actions, captionKit }) {
  const { styles, fonts, scope, setScope } = captionKit;
  const [tab, setTab] = useState("text");
  const [draft, setDraft] = useState(lineText(line));
  const [wordIndex, setWordIndex] = useState(null);
  useEffect(() => setDraft(lineText(line)), [lineText(line)]);
  const captions = doc.captions;
  const style = styles.find((s) => s.name === captions.style) ?? styles[0];
  if (!style) return null;
  const own = line.words[0].look;
  const value = effectiveLook(style, captions.custom, scope === "this" ? own : null, captions);
  const applyText = () => draft.trim() !== lineText(line) && actions.setLineText(line.id, draft);

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <div>
          <h3 className="font-semibold">Caption</h3>
          <span className="text-xs text-slate-500">
            {formatTime(lineStart(line))} – {formatTime(lineEnd(line))}
            {own && " · own look"}
          </span>
        </div>
        <div className="flex gap-1">
          <Button size="sm" onClick={actions.split} title={`Split at ${formatTime(time)}`}>
            <Scissors className="h-4 w-4" />
          </Button>
          <Button size="sm" variant="danger" onClick={actions.remove} title="Delete this caption">
            <Trash2 className="h-4 w-4" />
          </Button>
        </div>
      </div>
      <Tabs
        value={tab}
        onChange={setTab}
        tabs={[
          ["text", "Text"],
          ["style", "Style"],
          ["animation", "Animation"],
          ["position", "Position"],
        ]}
      />
      {tab === "text" ? (
        <div className="space-y-3 pt-3">
          <textarea
            value={draft}
            rows={3}
            onChange={(e) => setDraft(e.target.value)}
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
          <p className="text-[11px] text-slate-500">Press Enter to apply. Same number of words keeps each word's exact timing.</p>
          <div className="text-xs font-medium text-slate-400">Style one word: click it</div>
          <WordChips line={line} active={wordIndex} onPick={setWordIndex} />
          {wordIndex !== null && line.words[wordIndex] && <WordEditor word={line.words[wordIndex]} onChange={(changes) => actions.wordLook(line.id, wordIndex, changes)} />}
        </div>
      ) : (
        <div className="pt-3">
          <div className="mb-2 grid grid-cols-2 gap-1 rounded-lg bg-slate-950/70 p-1 text-xs">
            {[
              ["all", "All captions"],
              ["this", "This caption only"],
            ].map(([id, label]) => (
              <button key={id} type="button" onClick={() => setScope(id)} className={`rounded-md py-1 font-medium ${scope === id ? "bg-slate-700 text-white" : "text-slate-400 hover:text-white"}`}>
                {label}
              </button>
            ))}
          </div>
          {scope === "this" && own && (
            <button type="button" onClick={() => actions.resetCaption(line.id)} className="mb-2 text-xs text-sky-400 hover:underline">
              ↺ Make this caption look like the others again
            </button>
          )}
          <CaptionLookEditor
            key={`${tab}-${scope}`}
            tabs={[tab]}
            single={scope === "this"}
            value={value}
            fonts={fonts}
            styles={tab === "style" ? styles : null}
            template={scope === "all" ? captions.style : "__mixed"}
            onTemplate={(name) => actions.captionTemplate(name, line.id)}
            onReset={() => (scope === "all" ? actions.captionLook({}, false, "reset") : actions.resetCaption(line.id))}
            onChange={(changes, live) => actions.captionLook(changes, live, line.id)}
          />
          {!captions.enabled && <p className="mt-2 text-xs text-amber-300">Captions are switched off for this video. Switch them on in the Captions step.</p>}
        </div>
      )}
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

function EffectInspector({ fx, total, time, actions, catalog }) {
  const info = catalog.find((e) => e.id === fx.kind);
  const categories = [...new Set(catalog.map((e) => e.category))];
  return (
    <div className="space-y-4">
      <div>
        <span className="rounded bg-pink-500/20 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-pink-300">Effect · {info?.category}</span>
        <h3 className="mt-1 font-semibold">{info?.name ?? fx.kind}</h3>
        <p className="text-xs text-slate-500">{info?.description}</p>
      </div>
      <label className="block text-xs text-slate-400">
        Effect
        <select value={fx.kind} onChange={(e) => actions.updateEffect(fx.id, { kind: e.target.value })} className={`${field} mt-1`}>
          {categories.map((c) => (
            <optgroup key={c} label={c}>
              {catalog
                .filter((e) => e.category === c)
                .map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.name}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
      </label>
      <SliderRow label="Intensity" value={fx.intensity} onLive={(n) => actions.updateEffect(fx.id, { intensity: n }, true)} onCommit={(n) => actions.updateEffect(fx.id, { intensity: Math.round(n) })} />
      <div className="grid grid-cols-2 gap-3 text-xs text-slate-400">
        <label>
          Starts at (s)
          <Stepper value={fx.start} step={0.1} min={0} max={total} width="w-full" onCommit={(n) => actions.updateEffect(fx.id, { start: n })} />
        </label>
        <label>
          Length (s)
          <Stepper value={fx.duration} step={0.1} min={0.1} max={total} width="w-full" onCommit={(n) => actions.updateEffect(fx.id, { duration: n })} />
        </label>
      </div>
      <div className="flex gap-2">
        <Button size="sm" className="flex-1" onClick={actions.split}>
          <Scissors className="mr-1 inline h-3.5 w-3.5" />Split at {formatTime(time)}
        </Button>
        <Button size="sm" variant="danger" onClick={actions.remove}>
          Delete
        </Button>
      </div>
      <p className="text-[11px] text-slate-500">The player shows a quick version; the exported video shows the exact effect. Point at effects in the Effects tab to see the real thing.</p>
    </div>
  );
}

export default function Inspector({ selection, doc, total, options, slug, durations, time, actions, captionKit, effectCatalog = [] }) {
  const line = selection?.type === "line" ? doc.lines.find((l) => l.id === selection.id) : null;

  if (!selection) return <Shortcuts />;

  if (selection.type === "scene" && doc.scenes[selection.index]) {
    return <PictureInspector key={`s${selection.index}`} kind="scene" item={doc.scenes[selection.index]} index={selection.index} doc={doc} total={total} options={options} slug={slug} time={time} actions={actions} durations={durations} />;
  }
  if (selection.type === "overlay") {
    const item = doc.overlays.find((o) => o.id === selection.id);
    if (item) return <PictureInspector key={item.id} kind="overlay" item={item} doc={doc} total={total} options={options} slug={slug} time={time} actions={actions} durations={durations} />;
  }

  if (selection.type === "text") {
    const clip = doc.texts.find((t) => t.id === selection.id);
    if (clip) return <TextInspector key={clip.id} clip={clip} time={time} actions={actions} captionKit={captionKit} />;
  }

  if (selection.type === "effect") {
    const fx = doc.effects.find((e) => e.id === selection.id);
    if (fx) return <EffectInspector fx={fx} total={total} time={time} actions={actions} catalog={effectCatalog} />;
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
            <Scissors className="mr-1 inline h-3.5 w-3.5" />Split at {formatTime(time)}
          </Button>
          <Button size="sm" variant="danger" onClick={actions.remove}>
            Delete
          </Button>
        </div>
      </div>
    );
  }

  if (selection.type === "line" && line) {
    return <CaptionInspector key={line.id} line={line} doc={doc} time={time} actions={actions} captionKit={captionKit} />;
  }

  if (selection.type === "voice") {
    return (
      <div className="space-y-4">
        <h3 className="font-semibold">Voiceover</h3>
        <Volume value={doc.voiceVolume} max={2} onCommit={(v) => actions.setVoiceVolume(v)} />
        <label className="block text-xs text-slate-400">
          Starts at (s)
          <Stepper value={doc.voiceStart ?? 0} step={0.1} min={0} max={3600} width="w-full" onCommit={(v) => actions.setVoiceStart(v)} />
        </label>
        <p className="text-xs text-slate-500">
          Drag the voiceover on the timeline to move it; its captions move with it. The video lasts until the voiceover ends. Change the voice itself in the Script & voice step.
        </p>
      </div>
    );
  }
  return <Shortcuts />;
}
