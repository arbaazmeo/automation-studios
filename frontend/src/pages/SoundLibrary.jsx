import { useEffect, useState } from "react";

import { api } from "../api.js";
import SoundBrowser from "../components/SoundBrowser.jsx";
import { Card, Notice, PageHeader, input, useTask } from "../components/ui.jsx";
import { href } from "../router.js";

export default function SoundLibrary() {
  const [kind, setKind] = useState("music");
  const [projects, setProjects] = useState([]);
  const [target, setTarget] = useState("");
  const [added, setAdded] = useState("");
  const { busy, error, run } = useTask();

  useEffect(() => {
    api("/projects")
      .then((list) => {
        const sorted = list.sort((a, b) => b.updated_at.localeCompare(a.updated_at));
        setProjects(sorted);
        setTarget(sorted[0]?.slug ?? "");
      })
      .catch(() => {});
  }, []);

  const add = (choice) =>
    run("Adding…", async () => {
      const base = `/projects/${target}`;
      if (choice.source === "builtin") {
        await api(`${base}/audio-clips/builtin`, { method: "POST", body: { id: choice.sound.id } });
      } else {
        const t = choice.track;
        await api(`${base}/audio-clips/library`, { method: "POST", body: { url: t.url, title: t.title, credit: t.credit, kind } });
      }
      setAdded(choice.source === "builtin" ? choice.sound.name : choice.track.title);
    });

  return (
    <div>
      <PageHeader eyebrow="Audio" title="Sound Library" subtitle="Background music and sound effects you can use in monetised videos." />
      <Card>
        <div className="mb-5 flex flex-wrap items-center gap-3 rounded-xl bg-slate-950/60 p-3 text-sm">
          <span className="text-slate-400">Add sounds to:</span>
          <select value={target} onChange={(e) => setTarget(e.target.value)} className={input}>
            {!projects.length && <option value="">No projects yet</option>}
            {projects.map((p) => (
              <option key={p.slug} value={p.slug}>
                {p.title}
              </option>
            ))}
          </select>
          {target && (
            <a href={href(`/projects/${target}/music`)} className="text-sky-400 hover:underline">
              Open its Music step →
            </a>
          )}
        </div>
        <SoundBrowser kind={kind} onKindChange={setKind} onAdd={target ? add : undefined} adding={!!busy} />
        <div className="mt-4 space-y-2">
          {busy && <p className="text-sm text-sky-300">{busy}</p>}
          {error && <Notice tone="error">{error}</Notice>}
          {added && <Notice tone="ok">✓ Added “{added}” to the project.</Notice>}
        </div>
      </Card>
    </div>
  );
}
