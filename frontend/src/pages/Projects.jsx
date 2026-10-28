import { useEffect, useState } from "react";

import { api } from "../api.js";
import NewProjectForm from "../components/NewProjectForm.jsx";
import ProjectCard from "../components/ProjectCard.jsx";
import { Card, PageHeader, input } from "../components/ui.jsx";

export default function Projects() {
  const [projects, setProjects] = useState(null);
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api("/projects").then(setProjects).catch((err) => setError(err.message));
  }, []);

  const shown = (projects ?? [])
    .filter((p) => p.title.toLowerCase().includes(search.toLowerCase()))
    .sort((a, b) => b.updated_at.localeCompare(a.updated_at));

  return (
    <div>
      <PageHeader eyebrow="Workspace" title="Projects" subtitle="Every video you're working on. Click one to continue." />
      <Card title="New video">
        <NewProjectForm />
      </Card>

      <div className="mb-4 mt-8 flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">All projects {projects && <span className="text-slate-500">({projects.length})</span>}</h2>
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search projects…" className={`${input} w-64`} />
      </div>
      {error && <p className="text-sm text-red-400">{error}</p>}
      {projects && !shown.length && <p className="text-sm text-slate-500">No projects found.</p>}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {shown.map((p) => (
          <ProjectCard key={p.slug} project={p} />
        ))}
      </div>
    </div>
  );
}
