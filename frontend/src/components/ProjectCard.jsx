import SpotlightCard from "../fx/SpotlightCard.jsx";
import Tilt from "../fx/Tilt.jsx";
import { href } from "../router.js";

// What's done in a project, shown as little steps
export function progress(project) {
  return [
    { label: "Voice", done: !!project.audio },
    { label: "Images", done: project.scenes.some((s) => s.media) },
    { label: "Captions", done: project.captions.enabled },
    { label: "Music", done: project.audio_clips.length > 0 },
  ];
}

const GRADIENTS = [
  "from-sky-500/30 to-indigo-600/30",
  "from-fuchsia-500/30 to-rose-600/30",
  "from-emerald-500/30 to-teal-600/30",
  "from-amber-500/30 to-orange-600/30",
  "from-violet-500/30 to-purple-700/30",
];

export default function ProjectCard({ project }) {
  const steps = progress(project);
  const done = steps.filter((s) => s.done).length;
  const thumb = project.scenes.find((s) => s.media && /\.(png|jpe?g|webp)$/i.test(s.media));
  const gradient = GRADIENTS[project.slug.length % GRADIENTS.length];
  return (
    <Tilt max={4} className="h-full">
    <SpotlightCard
      as="a"
      href={href(`/projects/${project.slug}`)}
      className="group block h-full overflow-hidden rounded-2xl border border-white/[0.08] bg-slate-900/55 transition-colors hover:border-sky-400/40"
    >
      <div className={`relative h-32 bg-gradient-to-br ${gradient}`}>
        {thumb && (
          <img
            src={`/api/projects/${project.slug}/files/${thumb.media}`}
            alt=""
            loading="lazy"
            className="h-full w-full object-cover opacity-80 transition duration-500 group-hover:scale-105 group-hover:opacity-100"
          />
        )}
        <div className="absolute bottom-2 left-2 flex gap-1">
          {project.formats.map((f) => (
            <span key={f} className="rounded bg-black/60 px-1.5 py-0.5 text-[10px] text-white">
              {f}
            </span>
          ))}
        </div>
      </div>
      <div className="p-4">
        <div className="truncate font-medium">{project.title}</div>
        <div className="mt-1 text-xs text-slate-500">
          {project.scenes.length} scenes · {new Date(project.updated_at).toLocaleDateString()}
        </div>
        <div className="mt-3 flex items-center gap-2">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-slate-800">
            <div className="h-full rounded-full bg-gradient-to-r from-sky-500 to-fuchsia-500" style={{ width: `${(done / steps.length) * 100}%` }} />
          </div>
          <span className="text-[11px] text-slate-500">
            {done}/{steps.length}
          </span>
        </div>
      </div>
    </SpotlightCard>
    </Tilt>
  );
}
