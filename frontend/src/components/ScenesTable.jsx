import { useEffect, useRef, useState } from "react";

import { api, formatTime } from "../api.js";
import SceneStyleDialog from "./SceneStyleDialog.jsx";
import { readTimestamps } from "./timestamps.js";

const TIME_FILES = ".txt,.srt,.vtt,.csv,.tsv,text/plain";

function count(scenes, key, none) {
  const used = {};
  for (const [i, s] of scenes.entries()) {
    if (key === "transition" && i === 0) continue;
    if (s[key] !== none) used[s[key]] = (used[s[key]] ?? 0) + 1;
  }
  const list = Object.entries(used).sort((a, b) => b[1] - a[1]);
  return list.length ? list.map(([name, n]) => `${name.replace(/-/g, " ")} ×${n}`).join(" · ") : "none (manual)";
}

export default function ScenesTable({ project, onChange }) {
  // The times as you type them, e.g. "0:06.5"; saved with the "Save times" button
  const [times, setTimes] = useState([]);
  const [paste, setPaste] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [options, setOptions] = useState({ transitions: [], motions: [] });
  const [styling, setStyling] = useState(null); // "transition" | "motion": the pop-up
  const [dragging, setDragging] = useState(false);
  const timesFile = useRef(null);

  useEffect(() => {
    api("/render-options").then(setOptions).catch(() => {});
  }, []);

  useEffect(() => {
    setTimes(project.scenes.map((s) => formatTime(s.start)));
  }, [project.scenes]);

  const changed = times.some((t, i) => project.scenes[i] && t !== formatTime(project.scenes[i].start));
  const base = `/projects/${project.slug}`;

  async function call(action, success) {
    setError("");
    setMessage("");
    try {
      onChange(await action());
      if (success) setMessage(success);
    } catch (err) {
      setError(err.message);
    }
  }

  const saveTimes = () =>
    call(() => api(`${base}/timings`, { method: "PUT", body: { times } }), "✓ Times saved");

  const styleScene = (index, change) =>
    call(() => api(`${base}/scenes/${index}`, { method: "PATCH", body: change }));

  const removeScene = (index) => call(() => api(`${base}/scenes/${index}`, { method: "DELETE" }));

  const clearAll = () => {
    if (window.confirm("Remove all scenes? Image files stay in the project folder.")) {
      call(() => api(`${base}/scenes`, { method: "DELETE" }), "All scenes removed");
    }
  };

  // Times from a file or pasted text → the boxes, in order. When they fit every scene
  // they're saved straight away; otherwise they fill what they can and you check them.
  function applyTimes(text, source) {
    setError("");
    setMessage("");
    const found = readTimestamps(text);
    const scenes = project.scenes.length;
    if (!found.length) {
      setError(`No times found in ${source}. Write one per line, like 0:06 or 1:13.5 (subtitle files work too).`);
      return;
    }
    const filled = project.scenes.map((s, i) => (i < found.length ? formatTime(found[i]) : formatTime(s.start)));
    setTimes(filled);
    if (found.length === scenes) {
      call(() => api(`${base}/timings`, { method: "PUT", body: { times: filled } }), `✓ ${scenes} times from ${source} saved`);
    } else {
      setError(
        found.length > scenes
          ? `${source} has ${found.length} times but there are ${scenes} scenes: the first ${scenes} are filled in. Check them, then press Save times.`
          : `${source} has ${found.length} times for ${scenes} scenes: scenes 1-${found.length} are filled in. Type the rest, then press Save times.`,
      );
    }
  }
  const applyPaste = () => applyTimes(paste, "the pasted text");
  const readFile = async (file) => file && applyTimes(await file.text(), `“${file.name}”`);

  const applyStyle = async (change) => {
    setError("");
    onChange(await api(`${base}/scenes`, { method: "PATCH", body: change }));
    const what = change.transition ?? change.motion;
    setMessage(`✓ ${what === "cut" || what === "none" ? "Removed from" : `“${what}” added to`} ${change.scenes.length} scenes`);
  };

  if (project.scenes.length === 0) {
    return (
      <section className="mt-10">
        <h2 className="font-semibold">Scenes (0)</h2>
        <p className="mt-2 text-sm text-slate-500">No scenes yet. Add images or write a script above.</p>
      </section>
    );
  }

  const input = "rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 outline-none focus:border-sky-500";

  return (
    <section className="mt-10">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">Scenes ({project.scenes.length})</h2>
        <div className="flex gap-2">
          <button
            onClick={saveTimes}
            disabled={!changed}
            className="rounded-lg bg-sky-600 px-4 py-1.5 text-sm font-medium hover:bg-sky-500 disabled:opacity-40"
          >
            Save times
          </button>
          <button onClick={clearAll} className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-400 hover:border-red-500 hover:text-red-300">
            Clear all
          </button>
        </div>
      </div>
      <p className="mt-1 text-xs text-slate-500">
        Type when each image appears (like <code>0:06</code> or <code>1:13.5</code>), then press Save times.
      </p>
      {error && <p className="mt-2 text-sm text-red-400">{error}</p>}
      {message && <p className="mt-2 text-sm text-emerald-300">{message}</p>}

      <div className="mt-3 grid gap-3 lg:grid-cols-2">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            readFile(e.dataTransfer.files[0]);
          }}
          className={`rounded-xl border-2 border-dashed p-4 text-sm ${dragging ? "border-sky-400 bg-sky-500/10" : "border-slate-700"}`}
        >
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold text-slate-200">⏱ Timestamps</span>
            <span className="text-slate-400">drop a file here (.txt, .srt, .csv) or</span>
            <button type="button" onClick={() => timesFile.current.click()} className="rounded-lg border border-slate-700 px-3 py-1 hover:border-slate-500">
              Browse…
            </button>
            <input ref={timesFile} type="file" accept={TIME_FILES} hidden onChange={(e) => { readFile(e.target.files[0]); e.target.value = ""; }} />
          </div>
          <p className="mt-1 text-xs text-slate-500">One time per scene, in order: <code>0:00</code>, <code>0:06</code>, <code>1:13.5</code>… Lines with words are fine (<code>Scene 2 - 0:06 - …</code>).</p>
          <details className="mt-2">
            <summary className="cursor-pointer text-slate-400">…or paste them</summary>
            <div className="mt-2 flex flex-wrap items-start gap-2">
              <textarea value={paste} onChange={(e) => setPaste(e.target.value)} rows={4} placeholder={"0:00\n0:06\n0:13\n1:13"} className={`${input} min-w-0 flex-1 font-mono`} />
              <button onClick={applyPaste} disabled={!paste.trim()} className="rounded-lg border border-slate-700 px-4 py-1.5 hover:border-slate-500 disabled:opacity-40">
                Use these times
              </button>
            </div>
          </details>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-sm">
          <div className="font-semibold text-slate-200">🎬 Transitions &amp; camera motion</div>
          <p className="mt-1 text-xs text-slate-500">Nothing is added on its own. Add one to all scenes or only the ones you pick; change single scenes in the table.</p>
          <div className="mt-3 grid gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" onClick={() => setStyling("transition")} disabled={project.scenes.length < 2} className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500 disabled:opacity-40">
                ＋ Transition…
              </button>
              <span className="text-xs capitalize text-slate-400">{count(project.scenes, "transition", "cut")}</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <button type="button" onClick={() => setStyling("motion")} className="rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500">
                ＋ Motion…
              </button>
              <span className="text-xs capitalize text-slate-400">{count(project.scenes, "motion", "none")}</span>
            </div>
          </div>
        </div>
      </div>
      {styling && (
        <SceneStyleDialog
          kind={styling}
          choices={styling === "transition" ? options.transitions : options.motions}
          project={project}
          onClose={() => setStyling(null)}
          onApply={applyStyle}
        />
      )}

      <div className="mt-3 overflow-x-auto rounded-xl border border-slate-800">
        <table className="w-full text-left text-sm">
          <thead className="bg-slate-900 text-slate-400">
            <tr>
              <th className="px-3 py-2">#</th>
              <th className="px-3 py-2">Image</th>
              <th className="px-3 py-2">Starts at</th>
              <th className="px-3 py-2">Narration</th>
              <th className="px-3 py-2">Transition in</th>
              <th className="px-3 py-2">Motion</th>
              <th className="px-3 py-2" />
            </tr>
          </thead>
          <tbody>
            {project.scenes.map((scene, i) => (
              <tr key={`${i}-${scene.start}`} className="border-t border-slate-800">
                <td className="px-3 py-2 text-slate-500">{i + 1}</td>
                <td className="px-3 py-2">
                  {scene.media && /\.(png|jpe?g|webp|bmp)$/i.test(scene.media) ? (
                    <img
                      src={`/api${base}/files/${scene.media}?v=${project.updated_at}`}
                      alt={scene.media}
                      title={scene.media}
                      loading="lazy"
                      className="h-12 w-20 rounded object-cover"
                    />
                  ) : (
                    <span className="text-slate-400">{scene.media ?? "—"}</span>
                  )}
                </td>
                <td className="px-3 py-2">
                  <input
                    value={times[i] ?? ""}
                    onChange={(e) => setTimes((t) => t.map((old, j) => (j === i ? e.target.value : old)))}
                    className={`${input} w-24 font-mono`}
                  />
                </td>
                <td className="max-w-md truncate px-3 py-2 text-slate-300" title={scene.text}>
                  {scene.text || "—"}
                </td>
                <td className="px-3 py-2">
                  {i === 0 ? (
                    <span className="text-slate-600">—</span>
                  ) : (
                    <select
                      value={scene.transition}
                      onChange={(e) => styleScene(i, { transition: e.target.value })}
                      className={`${input} max-w-36`}
                    >
                      {options.transitions.map((t) => (
                        <option key={t} value={t}>
                          {t === "cut" ? "none (cut)" : t}
                        </option>
                      ))}
                    </select>
                  )}
                </td>
                <td className="px-3 py-2">
                  <select
                    value={scene.motion}
                    onChange={(e) => styleScene(i, { motion: e.target.value })}
                    className={`${input} max-w-32`}
                  >
                    {options.motions.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </td>
                <td className="px-3 py-2 text-right">
                  <button onClick={() => removeScene(i)} title="Remove this scene" className="text-slate-500 hover:text-red-400">
                    ✕
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
