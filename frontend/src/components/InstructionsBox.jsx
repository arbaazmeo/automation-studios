// "Instructions for this video": rules the AI follows for the script, the picture prompts
// and the pictures (same hero in every picture, the era, what to avoid…). A new project
// starts with a copy of your house rules (Settings → House rules).
import { useEffect, useState } from "react";

import { api } from "../api.js";
import { href } from "../router.js";
import { input } from "./ui.jsx";

export default function InstructionsBox({ slug, project, onChange, compact = false }) {
  const [text, setText] = useState(project?.instructions ?? null);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    if (project) setText(project.instructions ?? "");
    else api(`/projects/${slug}`).then((p) => setText(p.instructions ?? "")).catch((err) => setError(err.message));
  }, [slug, project?.instructions]); // eslint-disable-line react-hooks/exhaustive-deps

  const save = async () => {
    if (text === (project?.instructions ?? text) && !saved && project) return;
    setError("");
    try {
      const next = await api(`/projects/${slug}`, { method: "PATCH", body: { instructions: text } });
      onChange?.(next);
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    } catch (err) {
      setError(err.message);
    }
  };

  if (text === null) return null;
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="font-semibold">📋 Instructions for this video</h2>
        {saved && <span className="text-xs text-emerald-300">✓ Saved</span>}
      </div>
      <p className="mt-1 text-sm text-slate-400">
        The AI follows these for the <b>script</b>, the <b>picture prompts</b> and the <b>pictures</b>. Safe-content rules (no nudity, gore or vulgar content) are always on.
      </p>
      <textarea
        value={text}
        rows={compact ? 4 : 6}
        maxLength={4000}
        onChange={(e) => setText(e.target.value)}
        onBlur={save}
        aria-label="Instructions for this video"
        placeholder={"e.g.\n• The hero is Marcus, a 40-year-old Roman soldier with a grey beard and a red cloak: describe him the same way in every picture\n• Ancient Rome, 60 AD, warm candle light, oil painting\n• Calm, serious narration; no jokes\n• Never show blood or weapons being used"}
        className={`${input} mt-3 w-full`}
      />
      <p className="mt-1 text-[11px] text-slate-500">
        Saved when you click outside the box. New videos start with your <a href={href("/settings")} className="underline">house rules</a>.
      </p>
      {error && <p className="mt-2 text-sm text-red-400">{error}</p>}
    </section>
  );
}
