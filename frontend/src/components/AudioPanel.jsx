import { useRef, useState } from "react";

import { api, upload } from "../api.js";
import SoundBrowser from "./SoundBrowser.jsx";
import { Modal } from "./ui.jsx";

function Slider({ label, value, onCommit, max = 1.5, step = 0.05 }) {
  const [current, setCurrent] = useState(value);
  return (
    <label className="flex items-center gap-2 text-xs text-slate-400">
      {label}
      <input
        type="range"
        min={0}
        max={max}
        step={step}
        value={current}
        onChange={(e) => setCurrent(Number(e.target.value))}
        onMouseUp={() => onCommit(current)}
        onKeyUp={() => onCommit(current)}
        onTouchEnd={() => onCommit(current)}
        className="w-28 accent-sky-500"
      />
      <span className="w-10 text-slate-300">{Math.round(current * 100)}%</span>
    </label>
  );
}

function NumberBox({ label, value, onCommit, placeholder }) {
  const [text, setText] = useState(value ?? "");
  return (
    <label className="flex items-center gap-1 text-xs text-slate-400">
      {label}
      <input
        value={text}
        placeholder={placeholder}
        onChange={(e) => setText(e.target.value)}
        onBlur={() => onCommit(text === "" ? 0 : Number(text))}
        className="w-16 rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-slate-200 outline-none focus:border-sky-500"
      />
    </label>
  );
}

export default function AudioPanel({ project, onChange }) {
  const [kind, setKind] = useState("music");
  const [picking, setPicking] = useState(false);
  const [added, setAdded] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [copied, setCopied] = useState(false);
  const fileInput = useRef(null);
  const base = `/projects/${project.slug}`;

  async function run(label, action) {
    setBusy(label);
    setError("");
    try {
      const result = await action();
      if (result?.slug) onChange(result);
      return result;
    } catch (err) {
      setError(err.message);
      return null;
    } finally {
      setBusy("");
    }
  }

  const addSound = async (choice) => {
    const name = choice.source === "builtin" ? choice.sound.name : choice.track.title;
    const result = await run(`Adding "${name}"…`, () =>
      choice.source === "builtin"
        ? api(`${base}/audio-clips/builtin`, { method: "POST", body: { id: choice.sound.id } })
        : api(`${base}/audio-clips/library`, {
            method: "POST",
            body: { url: choice.track.url, title: choice.track.title, credit: choice.track.credit, kind },
          }),
    );
    if (result) {
      setPicking(false);
      setAdded(name);
      setTimeout(() => setAdded(""), 4000);
    }
  };

  const openPicker = (k) => {
    setKind(k);
    setPicking(true);
  };

  const uploadOwn = (file) =>
    run("Uploading…", () => upload(`${base}/audio-clips/upload`, [file], { fieldName: "file", kind }));

  const change = (clip, values) =>
    run("", () => api(`${base}/audio-clips/${clip.id}`, { method: "PATCH", body: values }));

  const remove = (clip) => run("", () => api(`${base}/audio-clips/${clip.id}`, { method: "DELETE" }));

  const credits = [...new Set(project.audio_clips.map((c) => c.credit).filter(Boolean))];
  const creditsText = credits.length ? `Music & sounds:\n${credits.map((c) => `• ${c}`).join("\n")}` : "";

  return (
    <section className="mt-8 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <h2 className="font-semibold">Music & sounds</h2>
      <p className="mt-1 text-sm text-slate-400">
        Background music gets quieter by itself while the voice speaks. Built-in sounds and the free tracks offered are safe for monetised videos.
      </p>

      <div className="mt-4">
        <Slider
          label="Voice volume"
          value={project.voice_volume}
          max={2}
          onCommit={(v) => run("", () => api(`${base}/mix`, { method: "PATCH", body: { voice_volume: v } }))}
        />
      </div>

      {/* your sounds */}
      {project.audio_clips.length > 0 && (
        <div className="mt-4 space-y-2">
          {project.audio_clips.map((clip) => (
            <div key={clip.id} className="rounded-xl border border-slate-800 bg-slate-950/60 p-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="text-sm">
                  <span className={`mr-2 rounded px-1.5 py-0.5 text-xs ${clip.kind === "music" ? "bg-sky-500/15 text-sky-300" : "bg-amber-500/15 text-amber-300"}`}>
                    {clip.kind === "music" ? "♪ music" : "✦ sound FX"}
                  </span>
                  {clip.name || clip.path}
                </div>
                <div className="flex items-center gap-3">
                  <audio controls preload="none" src={`/api${base}/files/${clip.path}`} className="h-8 w-56" />
                  <button onClick={() => remove(clip)} title="Remove" className="text-slate-500 hover:text-red-400">
                    ✕
                  </button>
                </div>
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-4">
                <NumberBox label="Starts at (s)" value={clip.start} onCommit={(v) => change(clip, { start: v })} />
                <NumberBox label="Length (s)" value={clip.duration ?? ""} placeholder="to end" onCommit={(v) => change(clip, { duration: v })} />
                <Slider label="Volume" value={clip.volume} onCommit={(v) => change(clip, { volume: v })} />
                <NumberBox label="Fade in" value={clip.fade_in} onCommit={(v) => change(clip, { fade_in: v })} />
                <NumberBox label="Fade out" value={clip.fade_out} onCommit={(v) => change(clip, { fade_out: v })} />
                <label className="flex items-center gap-1 text-xs text-slate-400">
                  <input type="checkbox" checked={clip.loop} onChange={(e) => change(clip, { loop: e.target.checked })} className="accent-sky-500" />
                  Loop
                </label>
                {clip.kind === "music" && (
                  <label className="flex items-center gap-1 text-xs text-slate-400">
                    <input type="checkbox" checked={clip.duck} onChange={(e) => change(clip, { duck: e.target.checked })} className="accent-sky-500" />
                    Quieter under voice
                  </label>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* add sounds */}
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <button onClick={() => openPicker("music")} disabled={!!busy} className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium hover:bg-sky-500 disabled:opacity-40">
          ♪ Add music…
        </button>
        <button onClick={() => openPicker("sfx")} disabled={!!busy} className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-medium hover:bg-amber-500 disabled:opacity-40">
          ✦ Add sound effect…
        </button>
        <button onClick={() => fileInput.current.click()} disabled={!!busy} className="ml-auto rounded-lg border border-slate-700 px-3 py-2 text-sm hover:border-slate-500 disabled:opacity-40">
          📁 Upload my own…
        </button>
        <select value={kind} onChange={(e) => setKind(e.target.value)} title="Upload as" className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-2 text-sm">
          <option value="music">as music</option>
          <option value="sfx">as sound effect</option>
        </select>
        <input
          ref={fileInput}
          type="file"
          accept="audio/*,.mp3,.wav,.m4a,.ogg,.flac"
          hidden
          onChange={(e) => {
            if (e.target.files[0]) uploadOwn(e.target.files[0]);
            e.target.value = "";
          }}
        />
      </div>

      {busy && !picking && <p className="mt-3 text-sm text-sky-300">{busy}</p>}
      {error && !picking && <p className="mt-3 text-sm text-red-400">{error}</p>}
      {added && <p className="mt-3 text-sm text-emerald-300">✓ Added “{added}”. Set when it starts above.</p>}

      {picking && (
        <Modal
          title={kind === "music" ? "Add music" : "Add a sound effect"}
          subtitle="Press ▶ to listen, + Add to put it in your video."
          onClose={() => setPicking(false)}
          wide
        >
          <SoundBrowser kind={kind} onKindChange={setKind} onAdd={addSound} adding={!!busy} />
          {busy && <p className="mt-3 text-sm text-sky-300">{busy}</p>}
          {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
        </Modal>
      )}

      {creditsText && (
        <div className="mt-5">
          <p className="text-xs text-slate-400">Paste this into your video description (required by the music licence):</p>
          <pre className="mt-1 whitespace-pre-wrap rounded-lg border border-slate-800 bg-slate-950 p-3 text-xs text-slate-300">{creditsText}</pre>
          <button
            onClick={() => {
              navigator.clipboard?.writeText(creditsText);
              setCopied(true);
              setTimeout(() => setCopied(false), 1500);
            }}
            className="mt-2 rounded-lg border border-slate-700 px-3 py-1 text-xs hover:border-slate-500"
          >
            {copied ? "✓ Copied" : "Copy credits"}
          </button>
        </div>
      )}
    </section>
  );
}
