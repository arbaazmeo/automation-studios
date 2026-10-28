// The panel next to the player: settings for whatever is selected on the timeline.
import { useEffect, useRef, useState } from "react";

import { formatTime } from "../api.js";
import { Button } from "../components/ui.jsx";
import { clipLength, lineEnd, lineStart, lineText, sceneSpans } from "./model.js";

const nice = (name) => name[0].toUpperCase() + name.slice(1).replaceAll("-", " ");
const field = "w-full rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-sm outline-none focus:border-sky-500";
const VIDEO = /\.(mp4|mov|mkv|webm|m4v)$/i;

function Row({ label, children }) {
  return (
    <label className="block">
      <span className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-slate-500">{label}</span>
      {children}
    </label>
  );
}

// A number box that saves when you leave it or press Enter
function NumberField({ value, onCommit, step = 0.1, min = 0, max }) {
  const [text, setText] = useState(String(value ?? ""));
  useEffect(() => setText(String(value ?? "")), [value]);
  const commit = () => {
    const n = Number(text);
    if (text === "" || Number.isNaN(n)) return setText(String(value ?? ""));
    onCommit(Math.max(min, max === undefined ? n : Math.min(max, n)));
  };
  return (
    <input
      type="number"
      step={step}
      value={text}
      onChange={(e) => setText(e.target.value)}
      onBlur={commit}
      onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
      className={field}
    />
  );
}

function Slider({ value, onCommit, max = 1.5 }) {
  const [v, setV] = useState(value);
  useEffect(() => setV(value), [value]);
  return (
    <div className="flex items-center gap-2">
      <input type="range" min={0} max={max} step={0.05} value={v} onChange={(e) => setV(Number(e.target.value))} onPointerUp={() => onCommit(v)} onKeyUp={() => onCommit(v)} className="flex-1 accent-sky-500" />
      <span className="w-10 text-right text-xs text-slate-300">{Math.round(v * 100)}%</span>
    </div>
  );
}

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
        Click anything on the timeline to change it. Drag to move, drag the edges to trim, drag a picture onto another scene to swap them.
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
      <p className="mt-4 text-xs text-slate-500">Changes save by themselves. Render in the next step to see the exact result.</p>
    </div>
  );
}

export default function Inspector({ selection, doc, total, options, slug, durations, time, actions }) {
  const fileInput = useRef(null);
  const [lineDraft, setLineDraft] = useState("");
  const line = selection?.type === "line" ? doc.lines.find((l) => l.id === selection.id) : null;
  useEffect(() => setLineDraft(line ? lineText(line) : ""), [line?.id, line && lineText(line)]);

  if (!selection) return <Shortcuts />;

  if (selection.type === "scene") {
    const scene = doc.scenes[selection.index];
    if (!scene) return <Shortcuts />;
    const span = sceneSpans(doc.scenes, total)[selection.index];
    const url = scene.media ? `/api/projects/${slug}/files/${scene.media}` : null;
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold">Scene {selection.index + 1}</h3>
          <span className="text-xs text-slate-500">
            {formatTime(span.start)} – {formatTime(span.end)} · {(span.end - span.start).toFixed(1)}s
          </span>
        </div>
        <div className="aspect-video overflow-hidden rounded-lg bg-slate-800">
          {url && (VIDEO.test(scene.media) ? <video src={url} muted className="h-full w-full object-cover" /> : <img src={url} alt="" className="h-full w-full object-cover" />)}
          {!url && <div className="flex h-full items-center justify-center text-sm text-slate-500">No picture</div>}
        </div>
        <Button size="sm" className="w-full" onClick={() => fileInput.current.click()}>
          🖼 Replace picture…
        </Button>
        <input
          ref={fileInput}
          type="file"
          accept="image/*,video/*"
          hidden
          onChange={(e) => {
            if (e.target.files[0]) actions.replacePicture(selection.index, e.target.files[0]);
            e.target.value = "";
          }}
        />
        {selection.index > 0 && (
          <Row label="Transition into this scene">
            <select value={scene.transition} onChange={(e) => actions.updateScene(selection.index, { transition: e.target.value })} className={field}>
              {options.transitions.map((t) => (
                <option key={t} value={t}>
                  {nice(t)}
                </option>
              ))}
            </select>
          </Row>
        )}
        <Row label="Camera motion">
          <select value={scene.motion} onChange={(e) => actions.updateScene(selection.index, { motion: e.target.value })} className={field}>
            {options.motions.map((m) => (
              <option key={m} value={m}>
                {nice(m)}
              </option>
            ))}
          </select>
        </Row>
        {scene.text && (
          <Row label="Narration">
            <p className="rounded-lg bg-slate-950/60 p-2 text-xs text-slate-400">{scene.text}</p>
          </Row>
        )}
        <div className="flex gap-2">
          <Button size="sm" className="flex-1" onClick={actions.split}>
            ✂ Split at {formatTime(time)}
          </Button>
          <Button size="sm" variant="danger" onClick={actions.remove} disabled={doc.scenes.length < 2}>
            Delete
          </Button>
        </div>
      </div>
    );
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
        <div className="grid grid-cols-2 gap-3">
          <Row label="Starts at (s)">
            <NumberField value={clip.start} max={total} onCommit={(v) => set({ start: v })} />
          </Row>
          <Row label="Length (s)">
            <NumberField value={Number(len.toFixed(2))} min={0.1} onCommit={(v) => set({ duration: v })} />
          </Row>
          <Row label="Fade in (s)">
            <NumberField value={clip.fade_in} max={30} onCommit={(v) => set({ fade_in: v })} />
          </Row>
          <Row label="Fade out (s)">
            <NumberField value={clip.fade_out} max={30} onCommit={(v) => set({ fade_out: v })} />
          </Row>
        </div>
        <Row label="Volume">
          <Slider value={clip.volume} onCommit={(v) => set({ volume: v })} />
        </Row>
        <div className="space-y-2 text-sm text-slate-300">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={clip.loop} onChange={(e) => set({ loop: e.target.checked })} className="accent-sky-500" /> Repeat (loop)
          </label>
          {clip.kind === "music" && (
            <label className="flex items-center gap-2">
              <input type="checkbox" checked={clip.duck} onChange={(e) => set({ duck: e.target.checked })} className="accent-sky-500" /> Quieter while the voice speaks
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
        <Row label="Text">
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
          />
        </Row>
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
        <Row label="Voice volume">
          <Slider value={doc.voiceVolume} max={2} onCommit={(v) => actions.setVoiceVolume(v)} />
        </Row>
        <p className="text-xs text-slate-500">The voiceover sets the video's length, so it can't be moved. Change it in the Script & voice step.</p>
      </div>
    );
  }
  return <Shortcuts />;
}
