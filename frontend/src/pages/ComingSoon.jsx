import { Construction } from "lucide-react";
import { PageHeader } from "../components/ui.jsx";
import { href } from "../router.js";

const TOOLS = {
  "script-writer": { title: "AI Script Writer", desc: "A topic or a competitor's video in, an original script split into timed scenes out (Claude, with Gemini as backup).", phase: 11 },
  "image-studio": { title: "Image Studio", desc: "Whisk-style image generation: pick a subject, a scene and a style, then make every scene image in one consistent look (official Gemini API).", phase: 12 },
  autopilot: { title: "Batch & Autopilot", desc: "Queue many topics or scripts and let the app make and render the videos overnight.", phase: 13 },
  competitors: { title: "Competitor Intelligence", desc: "Track channels, spot videos that do far better than usual, and turn them into topic ideas.", phase: 14 },
  publishing: { title: "Publishing", desc: "Titles, descriptions, tags and thumbnails, then upload and schedule on YouTube.", phase: 15 },
};

export default function ComingSoon({ tool }) {
  const info = TOOLS[tool] ?? { title: "Coming soon", desc: "", phase: null };
  return (
    <div>
      <PageHeader eyebrow="Coming soon" title={info.title} subtitle={info.desc} />
      <div className="rounded-3xl border border-dashed border-slate-700 bg-slate-900/40 p-10 text-center">
        <Construction strokeWidth={1.5} className="mx-auto h-12 w-12 text-slate-500" />
        <p className="mt-4 text-slate-300">This tool is on the roadmap{info.phase ? ` (Phase ${info.phase})` : ""}.</p>
        <a href={href("/")} className="mt-4 inline-block text-sm text-sky-400 hover:underline">
          ← Back to the dashboard
        </a>
      </div>
    </div>
  );
}
