import { useEffect, useState } from "react";

import { api } from "../api.js";
import AudioPanel from "./AudioPanel.jsx";
import CaptionsPanel from "./CaptionsPanel.jsx";
import MediaPanel from "./MediaPanel.jsx";
import RenderPanel from "./RenderPanel.jsx";
import ScenesTable from "./ScenesTable.jsx";
import VoicePanel from "./VoicePanel.jsx";

export default function ProjectDetail({ slug, onBack }) {
  const [project, setProject] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api(`/projects/${slug}`).then(setProject).catch((err) => setError(err.message));
  }, [slug]);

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

          {/* The page follows the order you work in: voice → images → times → render */}
          <VoicePanel key={project.slug} project={project} onChange={setProject} />
          <MediaPanel project={project} onChange={setProject} />
          <ScenesTable project={project} onChange={setProject} />
          <CaptionsPanel project={project} onChange={setProject} />
          <AudioPanel key={`audio-${project.slug}`} project={project} onChange={setProject} />
          <RenderPanel key={`render-${project.slug}`} project={project} onChange={setProject} />
        </>
      )}
    </div>
  );
}
