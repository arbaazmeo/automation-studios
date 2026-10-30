import { useRef, useState } from "react";

import { api, upload } from "../api.js";
import { href } from "../router.js";

const TIMINGS = {
  auto: "Automatic",
  filename: "Times are in the file names (0-06.png)",
  order: "In name order (1.png, 2.png…), spread evenly",
};

export default function MediaPanel({ project, onChange }) {
  const filesInput = useRef(null);
  const folderInput = useRef(null);
  const [timing, setTiming] = useState("auto");
  const [folder, setFolder] = useState("");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function run(label, action) {
    setBusy(label);
    setError("");
    setMessage("");
    try {
      const result = await action();
      onChange(result.project);
      const skipped = result.skipped.length ? ` Skipped: ${result.skipped.join(", ")}` : "";
      setMessage(`Done. The project now has ${result.project.scenes.length} scenes.${skipped}`);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  function sendFiles(fileList) {
    const files = [...fileList];
    if (!files.length) return;
    run(`Uploading ${files.length} files…`, () => upload(`/projects/${project.slug}/upload-media`, files, { timing }));
  }

  const importFolder = (event) => {
    event.preventDefault();
    run("Importing…", () =>
      api(`/projects/${project.slug}/import-media`, { method: "POST", body: { folder, timing } }),
    );
  };

  const button = "rounded-lg border border-slate-700 px-4 py-2 text-sm font-medium hover:border-slate-500 disabled:opacity-40";

  return (
    <section className="mt-8 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">Images</h2>
        <a href={href(`/image-studio/${project.slug}`)} className="rounded-lg bg-gradient-to-r from-fuchsia-600 to-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:brightness-110">
          ✨ Draw them with AI (Image Studio)
        </a>
      </div>
      <p className="mt-1 text-sm text-slate-400">
        Add the pictures (or short video clips) for your scenes. Any names work. Fix the exact times in the scenes table
        below.
      </p>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          sendFiles(e.dataTransfer.files);
        }}
        className={`mt-4 rounded-xl border-2 border-dashed p-6 text-center ${
          dragging ? "border-sky-400 bg-sky-500/10" : "border-slate-700"
        }`}
      >
        <p className="text-slate-300">Drag & drop images here</p>
        <div className="mt-3 flex flex-wrap justify-center gap-3">
          <button type="button" disabled={!!busy} onClick={() => filesInput.current.click()} className={button}>
            📁 Browse images…
          </button>
          <button type="button" disabled={!!busy} onClick={() => folderInput.current.click()} className={button}>
            🗂 Browse folder…
          </button>
        </div>
        {/* Hidden file pickers, opened by the buttons above */}
        <input
          ref={filesInput}
          type="file"
          multiple
          accept="image/*,video/*"
          hidden
          onChange={(e) => {
            sendFiles(e.target.files);
            e.target.value = "";
          }}
        />
        <input
          ref={folderInput}
          type="file"
          webkitdirectory=""
          hidden
          onChange={(e) => {
            sendFiles(e.target.files);
            e.target.value = "";
          }}
        />
      </div>

      <label className="mt-4 flex flex-wrap items-center gap-2 text-sm text-slate-400">
        Timing:
        <select
          value={timing}
          onChange={(e) => setTiming(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 outline-none focus:border-sky-500"
        >
          {Object.entries(TIMINGS).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>

      {busy && <p className="mt-3 text-sm text-sky-300">{busy}</p>}
      {message && <p className="mt-3 text-sm text-emerald-300">{message}</p>}
      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}

      <details className="mt-4 text-sm">
        <summary className="cursor-pointer text-slate-400">Or type a folder path</summary>
        <form onSubmit={importFolder} className="mt-3 flex flex-wrap gap-3">
          <input
            value={folder}
            onChange={(e) => setFolder(e.target.value)}
            placeholder="C:\Users\Arbaa\Downloads\Batch 7\images"
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-sky-500"
          />
          <button disabled={!folder.trim() || !!busy} className="rounded-lg bg-sky-600 px-4 py-2 font-medium hover:bg-sky-500 disabled:opacity-40">
            Import
          </button>
        </form>
      </details>
    </section>
  );
}
