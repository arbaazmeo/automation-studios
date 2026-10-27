import { useEffect, useState } from "react";

import { api, formatTime } from "../api.js";
import RenderPanel from "./RenderPanel.jsx";
import VoicePanel from "./VoicePanel.jsx";

export default function ProjectDetail({ slug, onBack }) {
  const [project, setProject] = useState(null);
  const [folder, setFolder] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api(`/projects/${slug}`).then(setProject).catch((err) => setError(err.message));
  }, [slug]);

  async function importMedia(event) {
    event.preventDefault();
    setError("");
    setMessage("Importing…");
    try {
      const result = await api(`/projects/${slug}/import-media`, {
        method: "POST",
        body: { folder },
      });
      setProject(result.project);
      const skipped = result.skipped.length ? ` Skipped: ${result.skipped.join(", ")}` : "";
      setMessage(`Imported. The project now has ${result.project.scenes.length} scenes.${skipped}`);
    } catch (err) {
      setMessage("");
      setError(err.message);
    }
  }

  return (
    <div>
      <button onClick={onBack} className="text-sm text-slate-400 hover:text-slate-200">
        ← Back to dashboard
      </button>
      {error && <p className="mt-4 text-sm text-red-400">{error}</p>}

      {project && (
        <>
          <h1 className="mt-4 text-3xl font-bold">{project.title}</h1>
          <p className="mt-1 text-sm text-slate-500">
            {project.formats.join(" · ")} · voice {project.voice} · folder projects/{project.slug}
          </p>

          <form onSubmit={importMedia} className="mt-8 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
            <h2 className="font-semibold">Import timestamped images</h2>
            <p className="mt-1 text-sm text-slate-400">
              Paste the folder that holds files like <code>0-00.png</code>, <code>0-06.png</code>,{" "}
              <code>1-13.png</code>. Each file becomes a scene starting at that time.
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              <input
                value={folder}
                onChange={(e) => setFolder(e.target.value)}
                placeholder="C:\Users\Arbaa\Downloads\Batch 7\images"
                className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-sky-500"
              />
              <button
                disabled={!folder.trim()}
                className="rounded-lg bg-sky-600 px-4 py-2 font-medium hover:bg-sky-500 disabled:opacity-40"
              >
                Import
              </button>
            </div>
            {message && <p className="mt-3 text-sm text-emerald-300">{message}</p>}
          </form>

          <VoicePanel key={project.slug} project={project} onChange={setProject} />

          <RenderPanel key={`render-${project.slug}`} project={project} onChange={setProject} />

          <h2 className="mt-10 font-semibold">Scenes ({project.scenes.length})</h2>
          {project.scenes.length === 0 ? (
            <p className="mt-2 text-sm text-slate-500">No scenes yet. Import images or write a script above.</p>
          ) : (
            <div className="mt-3 overflow-x-auto rounded-xl border border-slate-800">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-900 text-slate-400">
                  <tr>
                    <th className="px-4 py-2">#</th>
                    <th className="px-4 py-2">Starts at</th>
                    <th className="px-4 py-2">Media</th>
                    <th className="px-4 py-2">Narration</th>
                    <th className="px-4 py-2">Transition</th>
                  </tr>
                </thead>
                <tbody>
                  {project.scenes.map((scene, i) => (
                    <tr key={scene.start} className="border-t border-slate-800">
                      <td className="px-4 py-2 text-slate-500">{i + 1}</td>
                      <td className="px-4 py-2 font-mono">{formatTime(scene.start)}</td>
                      <td className="px-4 py-2">{scene.media ?? "—"}</td>
                      <td className="max-w-md truncate px-4 py-2 text-slate-300" title={scene.text}>
                        {scene.text || "—"}
                      </td>
                      <td className="px-4 py-2 text-slate-400">{scene.transition}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
