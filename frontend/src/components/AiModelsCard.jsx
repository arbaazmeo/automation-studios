// Settings → AI models: which Groq and Gemini models the Script Writer asks for, and a test
// that asks the provider itself what your key can use (providers retire models now and then).
import { useEffect, useState } from "react";

import { api } from "../api.js";
import { Badge, Button, Card, Notice, input, useTask } from "./ui.jsx";

const NAMES = { groq: "Groq", gemini: "Gemini" };

function Result({ result, onUse }) {
  if (result.problem && result.models.length === 0) return <Notice tone="warn">{result.problem}</Notice>;
  return (
    <div className="mt-3 grid gap-2 text-sm">
      {result.problem && <Notice tone="warn">{result.problem}</Notice>}
      {result.key_ok && <Notice tone="ok">The key is accepted.</Notice>}
      {result.models.map((m) => (
        <div key={m.model} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 px-3 py-2">
          <span className="font-mono text-xs text-slate-200">{m.model}</span>
          <Badge>{m.role === "main" ? "main" : "backup"}</Badge>
          {m.works === true && <Badge tone="green">works</Badge>}
          {m.works === false && <Badge tone="amber">not usable</Badge>}
          {m.listed === false && <span className="text-xs text-slate-500">not in your account's list</span>}
          {m.detail && <span className="text-xs text-slate-400">{m.detail}</span>}
        </div>
      ))}
      {result.available.length > 0 && (
        <div>
          <p className="text-xs text-slate-500">Text models your key lists right now (click one to use it as the main model):</p>
          <div className="mt-1 flex flex-wrap gap-1.5">
            {result.available.map((id) => (
              <button key={id} type="button" onClick={() => onUse(id)} className="rounded-md border border-slate-700 px-2 py-0.5 font-mono text-[11px] text-slate-300 hover:border-sky-500 hover:text-sky-300">
                {id}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function AiModelsCard() {
  const [models, setModels] = useState(null);
  const [results, setResults] = useState({});
  const [saved, setSaved] = useState(false);
  const { busy, error, run } = useTask();

  useEffect(() => {
    api("/settings/ai-models").then(setModels).catch(() => {});
  }, []);
  if (!models) return null;
  const set = (provider, change) => setModels((m) => ({ ...m, [provider]: { ...m[provider], ...change } }));

  const save = () =>
    run("Saving…", async () => {
      setModels(await api("/settings/ai-models", { method: "PUT", body: models }));
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    });
  const test = (provider) =>
    run(`Testing ${NAMES[provider]}…`, async () => {
      // (what is on screen is saved first, so the test checks exactly what you see)
      await api("/settings/ai-models", { method: "PUT", body: models });
      const res = await api("/settings/ai-models/test", { method: "POST", body: { provider } });
      setResults((r) => ({ ...r, [provider]: res }));
    });

  return (
    <Card
      title="AI models (Groq and Gemini)"
      subtitle="Providers retire models from time to time. “Test” asks Groq or Gemini itself which models your key can use, and sends each model a tiny request (a few words). Nothing is saved except the names you choose; your key is never shown."
    >
      <div className="grid gap-5">
        {Object.keys(NAMES).map((provider) => (
          <div key={provider}>
            <p className="text-sm font-medium text-slate-200">{NAMES[provider]}</p>
            <div className="mt-2 grid gap-3 sm:grid-cols-2">
              <label className="block text-xs text-slate-400">
                Main model
                <input value={models[provider].model} onChange={(e) => set(provider, { model: e.target.value })} className={`${input} mt-1 w-full font-mono`} />
              </label>
              <label className="block text-xs text-slate-400">
                Backup model (used if the main one can't answer; empty = none)
                <input value={models[provider].backup} onChange={(e) => set(provider, { backup: e.target.value })} className={`${input} mt-1 w-full font-mono`} />
              </label>
            </div>
            <div className="mt-2">
              <Button size="sm" onClick={() => test(provider)} disabled={!!busy}>Test {NAMES[provider]}</Button>
            </div>
            {results[provider] && <Result result={results[provider]} onUse={(id) => set(provider, { model: id })} />}
          </div>
        ))}
        {error && <Notice tone="error">{error}</Notice>}
        <div className="flex items-center gap-3">
          <Button variant="primary" onClick={save} disabled={!!busy}>{busy || "Save models"}</Button>
          {saved && <span className="text-xs text-emerald-300">Saved</span>}
        </div>
      </div>
    </Card>
  );
}
