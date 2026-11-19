// Settings → House rules: the instructions every new project starts with, and a block
// list of words that must never reach a picture prompt.
import { useEffect, useState } from "react";

import { api } from "../api.js";
import { Button, Card, Notice, input, useTask } from "./ui.jsx";

export default function HouseRulesCard() {
  const [rules, setRules] = useState(null);
  const [blocked, setBlocked] = useState("");
  const [saved, setSaved] = useState(false);
  const { error, run } = useTask();

  useEffect(() => {
    api("/rules").then((r) => {
      setRules(r);
      setBlocked(r.house.blocked.join(", "));
    }).catch(() => {});
  }, []);

  if (!rules) return null;
  const save = () =>
    run("", async () => {
      const next = await api("/rules", {
        method: "PUT",
        body: { instructions: rules.house.instructions, blocked: blocked.split(/[,\n]/).map((w) => w.trim()).filter(Boolean) },
      });
      setRules(next);
      setBlocked(next.house.blocked.join(", "));
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    });

  return (
    <Card title="📋 House rules" subtitle="Your standing instructions: every new project (and every automatic video) starts with a copy of them. You can change them per video.">
      <label className="block text-xs text-slate-400">
        Instructions for every new video
        <textarea value={rules.house.instructions} rows={5} maxLength={4000} onChange={(e) => setRules({ ...rules, house: { ...rules.house, instructions: e.target.value } })} placeholder={"e.g. Calm, serious tone. Same hero in every picture. Dark oil-painting look. Nothing modern."} className={`${input} mt-1 w-full`} />
      </label>
      <label className="mt-3 block text-xs text-slate-400">
        Block list: words that must never appear in a picture prompt (separate with commas)
        <textarea value={blocked} rows={2} onChange={(e) => setBlocked(e.target.value)} placeholder="nude, naked, blood, gore" className={`${input} mt-1 w-full`} />
      </label>
      <details className="mt-3 text-xs text-slate-500">
        <summary className="cursor-pointer">Always on (you can't switch it off)</summary>
        <p className="mt-1">{rules.safe_rules}</p>
      </details>
      <div className="mt-4 flex items-center gap-3">
        <Button variant="primary" size="sm" onClick={save}>Save house rules</Button>
        {saved && <span className="text-sm text-emerald-300">✓ Saved</span>}
      </div>
      {error && <div className="mt-3"><Notice tone="error">{error}</Notice></div>}
    </Card>
  );
}
