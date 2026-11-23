// The frame around every page: sidebar on the left (a menu button on phones),
// the page on the right.
import { AudioLines, Clapperboard, LayoutDashboard, Music2, PenLine, Radar, Rocket, Settings as SettingsIcon, Sparkles, Workflow } from "lucide-react";
import { motion } from "motion/react";
import { useState } from "react";

import AuroraBackground from "../fx/AuroraBackground.jsx";
import PageTransition from "../fx/PageTransition.jsx";
import ScrollProgress from "../fx/ScrollProgress.jsx";
import StorageAlert from "../components/StorageAlert.jsx";
import { href } from "../router.js";

export const NAV = [
  { section: "Create" },
  { id: "", label: "Dashboard", icon: LayoutDashboard },
  { id: "projects", label: "Projects", icon: Clapperboard },
  { id: "voice-lab", label: "Voice Lab", icon: AudioLines },
  { id: "sounds", label: "Sound Library", icon: Music2 },
  { section: "AI tools" },
  { id: "script-writer", label: "Script Writer", icon: PenLine },
  { id: "image-studio", label: "Image Studio", icon: Sparkles },
  { id: "autopilot", label: "Batch & Autopilot", icon: Workflow },
  { id: "soon/competitors", label: "Competitor Intel", icon: Radar, soon: true },
  { id: "soon/publishing", label: "Publishing", icon: Rocket, soon: true },
];

function NavLink({ item, active, onClick, pill = "nav" }) {
  return (
    <a
      href={href(`/${item.id}`)}
      onClick={onClick}
      className={`group relative flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
        active ? "font-medium text-white" : "text-slate-400 hover:bg-white/[0.04] hover:text-slate-100"
      }`}
    >
      {active && (
        <motion.span layoutId={pill} className="absolute inset-0 rounded-lg bg-gradient-to-r from-sky-500/20 to-indigo-500/10 ring-1 ring-sky-400/25" transition={{ type: "spring", stiffness: 420, damping: 34 }}>
          <span className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-sky-400 shadow-[0_0_10px_2px_rgba(56,189,248,0.7)]" />
        </motion.span>
      )}
      <item.icon strokeWidth={1.75} className={`relative h-[18px] w-[18px] shrink-0 transition-colors ${active ? "text-sky-300" : "text-slate-500 group-hover:text-slate-300"}`} />
      <span className="relative flex-1">{item.label}</span>
      {item.soon && <span className="relative rounded bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase tracking-wide text-slate-500">Soon</span>}
    </a>
  );
}

function Logo() {
  return (
    <a href={href("/")} className="flex items-center gap-2.5 px-2">
      <motion.span whileHover={{ rotate: -8, scale: 1.08 }} transition={{ type: "spring", stiffness: 400, damping: 12 }} className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-sky-400 via-indigo-500 to-fuchsia-500 text-lg font-black text-white shadow-lg shadow-indigo-500/40">
        A
      </motion.span>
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

  const sidebarFor = (pill) => (
    <div className="flex h-full flex-col gap-1 p-4">
      <Logo />
      <nav className="mt-6 flex flex-1 flex-col gap-0.5 overflow-y-auto">
        {NAV.map((item) =>
          item.section ? (
            <div key={item.section} className="mb-1 mt-4 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-600 first:mt-0">
              {item.section}
            </div>
          ) : (
            <NavLink key={item.id} item={item} pill={pill} active={page === item.id} onClick={() => setOpen(false)} />
          ),
        )}
      </nav>
      <div className="border-t border-slate-800 pt-3">
        <NavLink item={{ id: "settings", label: "Settings", icon: SettingsIcon }} pill={pill} active={page === "settings"} onClick={() => setOpen(false)} />
        <div className="mt-3 flex items-center gap-2 px-3 text-xs text-slate-500">
          <span className={`h-2 w-2 rounded-full ${offline ? "bg-red-500" : health ? "bg-emerald-400" : "bg-slate-600"}`} />
          {offline ? "Server offline" : health ? `Running · v${health.version}` : "Connecting…"}
        </div>
      </div>
    </div>
  );

  const sidebar = sidebarFor("pill-desktop");
  const drawer = sidebarFor("pill-drawer");
  return (
    <div className="relative min-h-screen text-slate-100">
      <AuroraBackground still={wide} />
      <ScrollProgress />
      {/* phones: top bar with a menu button */}
      <header className="sticky top-0 z-30 flex items-center justify-between border-b border-white/[0.06] bg-slate-950/70 px-4 py-3 backdrop-blur-xl lg:hidden">
        <Logo />
        <button onClick={() => setOpen(true)} className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm" aria-label="Menu">
          ☰
        </button>
      </header>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden" onClick={() => setOpen(false)}>
          <div className="absolute inset-0 bg-black/60" />
          <aside className="absolute inset-y-0 left-0 w-64 border-r border-white/[0.06] bg-slate-950/95 backdrop-blur-xl" onClick={(e) => e.stopPropagation()}>
            {drawer}
          </aside>
        </div>
      )}

      <aside className="fixed inset-y-0 left-0 z-20 hidden w-60 border-r border-white/[0.06] bg-slate-950/60 backdrop-blur-xl lg:block">{sidebar}</aside>
      <main className="relative lg:pl-60">
        <div className={`mx-auto px-4 py-8 sm:px-8 ${wide ? "max-w-[1700px]" : "max-w-6xl"}`}>
          {offline && (
            <div className="mb-6 rounded-lg border border-red-500/40 bg-red-500/10 px-4 py-2 text-sm text-red-200">
              The app's server isn't running. Start it with <code>start.bat</code>, then reload this page.
            </div>
          )}
          <PageTransition pageKey={page} still={wide}>
            {children}
          </PageTransition>
        </div>
      </main>
      <StorageAlert />
    </div>
  );
}
