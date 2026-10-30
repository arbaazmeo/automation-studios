// The frame around every page: sidebar on the left (a menu button on phones),
// the page on the right.
import { useState } from "react";

import StorageAlert from "../components/StorageAlert.jsx";
import { href } from "../router.js";

export const NAV = [
  { section: "Create" },
  { id: "", label: "Dashboard", icon: "◧" },
  { id: "projects", label: "Projects", icon: "▤" },
  { id: "voice-lab", label: "Voice Lab", icon: "◉" },
  { id: "sounds", label: "Sound Library", icon: "♫" },
  { section: "AI tools" },
  { id: "soon/script-writer", label: "Script Writer", icon: "✎", soon: true },
  { id: "soon/image-studio", label: "Image Studio", icon: "▣", soon: true },
  { id: "soon/autopilot", label: "Batch & Autopilot", icon: "⟳", soon: true },
  { id: "soon/competitors", label: "Competitor Intel", icon: "◎", soon: true },
  { id: "soon/publishing", label: "Publishing", icon: "⇪", soon: true },
];

function NavLink({ item, active, onClick }) {
  return (
    <a
      href={href(`/${item.id}`)}
      onClick={onClick}
      className={`group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition ${
        active ? "bg-sky-500/15 font-medium text-white" : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-100"
      }`}
    >
      <span className={`w-5 text-center text-base ${active ? "text-sky-400" : "text-slate-500 group-hover:text-slate-300"}`}>
        {item.icon}
      </span>
      <span className="flex-1">{item.label}</span>
      {item.soon && <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-slate-500">Soon</span>}
    </a>
  );
}

function Logo() {
  return (
    <a href={href("/")} className="flex items-center gap-2.5 px-2">
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400 via-indigo-500 to-fuchsia-500 text-lg font-black text-white shadow-lg shadow-indigo-900/40">
        A
      </span>
      <span className="leading-tight">
        <span className="block text-sm font-bold">Automation</span>
        <span className="block text-xs font-semibold text-sky-400">Studios</span>
      </span>
    </a>
  );
}

export default function Shell({ route, health, offline, children }) {
  const [open, setOpen] = useState(false);
  const page = route.slice(0, route[0] === "soon" ? 2 : 1).join("/");
  const wide = route[0] === "projects" && route[2] === "timeline"; // the editor needs the room

  const sidebar = (
    <div className="flex h-full flex-col gap-1 p-4">
      <Logo />
      <nav className="mt-6 flex flex-1 flex-col gap-0.5 overflow-y-auto">
        {NAV.map((item) =>
          item.section ? (
            <div key={item.section} className="mb-1 mt-4 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-600 first:mt-0">
              {item.section}
            </div>
          ) : (
            <NavLink key={item.id} item={item} active={page === item.id} onClick={() => setOpen(false)} />
          ),
        )}
      </nav>
      <div className="border-t border-slate-800 pt-3">
        <NavLink item={{ id: "settings", label: "Settings", icon: "⚙" }} active={page === "settings"} onClick={() => setOpen(false)} />
        <div className="mt-3 flex items-center gap-2 px-3 text-xs text-slate-500">
          <span className={`h-2 w-2 rounded-full ${offline ? "bg-red-500" : health ? "bg-emerald-400" : "bg-slate-600"}`} />
          {offline ? "Server offline" : health ? `Running · v${health.version}` : "Connecting…"}
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      {/* phones: top bar with a menu button */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-slate-800 bg-slate-950/90 px-4 py-3 backdrop-blur lg:hidden">
        <Logo />
        <button onClick={() => setOpen(true)} className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm" aria-label="Menu">
          ☰
        </button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" onClick={() => setOpen(false)}>
          <div className="absolute inset-0 bg-black/60" />
          <aside className="absolute inset-y-0 left-0 w-64 border-r border-slate-800 bg-slate-950" onClick={(e) => e.stopPropagation()}>
            {sidebar}
          </aside>
        </div>
      )}

      <aside className="fixed inset-y-0 left-0 hidden w-60 border-r border-slate-800 bg-slate-950 lg:block">{sidebar}</aside>
      <main className="lg:pl-60">
        <div className={`mx-auto px-4 py-8 sm:px-8 ${wide ? "max-w-[1700px]" : "max-w-6xl"}`}>
          {offline && (
            <div className="mb-6 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-200">
              The app's server isn't running. Start it with <code>start.bat</code>, then reload this page.
            </div>
          )}
          {children}
        </div>
      </main>
      <StorageAlert />
    </div>
  );
}
