import { useEffect, useState } from "react";

import { api, formatTime } from "../api.js";

export default function ScenesTable({ project, onChange }) {
  // The times as you type them, e.g. "0:06.5"; saved with the "Save times" button
  const [times, setTimes] = useState([]);
  const [paste, setPaste] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [options, setOptions] = useState({ transitions: [], motions: [] });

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

  // One time per line (or separated by commas/spaces) → fill the boxes in order
  function applyPaste() {
    const pasted = paste.split(/[\s,]+/).filter(Boolean);
    if (pasted.length !== project.scenes.length) {
      setError(`You pasted ${pasted.length} times but there are ${project.scenes.length} scenes.`);
      return;
    }
    setError("");
    setTimes(pasted);
  }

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

      <details className="mt-3 text-sm">
        <summary className="cursor-pointer text-slate-400">Paste all times at once</summary>
        <div className="mt-2 flex flex-wrap items-start gap-3">
          <textarea
            value={paste}
            onChange={(e) => setPaste(e.target.value)}
            rows={4}
            placeholder={"0:00\n0:06\n0:13\n1:13"}
            className={`${input} min-w-0 flex-1 font-mono`}
          />
          <button onClick={applyPaste} className="rounded-lg border border-slate-700 px-4 py-1.5 hover:border-slate-500">
            Fill the boxes
          </button>
        </div>
      </details>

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
                          {t}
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
