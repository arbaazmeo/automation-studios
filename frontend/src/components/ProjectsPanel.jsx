import { useEffect, useState } from "react";

import { api } from "../api.js";

const FORMATS = ["16:9", "9:16", "1:1"];

export default function ProjectsPanel({ onOpen }) {
  const [projects, setProjects] = useState([]);
  const [title, setTitle] = useState("");
  const [formats, setFormats] = useState(["16:9"]);
  const [error, setError] = useState("");

  useEffect(() => {
    api("/projects").then(setProjects).catch((err) => setError(err.message));
  }, []);

  function toggleFormat(format) {
    setFormats((current) =>
      current.includes(format) ? current.filter((f) => f !== format) : [...current, format],
    );
  }

  async function createProject(event) {
    event.preventDefault(); // stop the browser from reloading the page
    setError("");
    try {
      const project = await api("/projects", { method: "POST", body: { title, formats } });
      setTitle("");
      onOpen(project.slug);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <section className="mt-12">
      <h2 className="text-xl font-semibold">My Projects</h2>

      <form onSubmit={createProject} className="mt-4 flex flex-wrap items-center gap-3">
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="New video title…"
          className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 outline-none focus:border-sky-500"
        />
        <div className="flex gap-1">
          {FORMATS.map((format) => (
            <button
              key={format}
              type="button"
              onClick={() => toggleFormat(format)}
              className={`rounded-lg border px-3 py-2 text-sm ${
                formats.includes(format)
                  ? "border-sky-500 bg-sky-500/15 text-sky-300"
                  : "border-slate-700 text-slate-400"
              }`}
            >
              {format}
            </button>
          ))}
        </div>
        <button
          disabled={!title.trim() || formats.length === 0}
          className="rounded-lg bg-sky-600 px-4 py-2 font-medium hover:bg-sky-500 disabled:opacity-40"
        >
          + Create
        </button>
      </form>
      {error && <p className="mt-2 text-sm text-red-400">{error}</p>}

      <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {projects.length === 0 && <p className="text-sm text-slate-500">No projects yet. Create your first one above.</p>}
        {projects.map((project) => (
          <button
            key={project.slug}
            onClick={() => onOpen(project.slug)}
            className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 text-left hover:border-sky-600"
          >
            <div className="font-medium">{project.title}</div>
            <div className="mt-1 text-xs text-slate-500">
              {project.formats.join(" · ")} · {project.scenes.length} scenes · updated{" "}
              {new Date(project.updated_at).toLocaleString()}
            </div>
          </button>
        ))}
      </div>
    </section>
  );
}
