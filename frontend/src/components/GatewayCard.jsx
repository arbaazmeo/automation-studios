// Settings → AI gateway: point the app at an OpenAI-compatible gateway such as OmniRoute
// (one local address that sits in front of many AI providers).
import { useEffect, useState } from "react";

import { api } from "../api.js";
import { Badge, Button, Card, Notice, input, useTask } from "./ui.jsx";

export default function GatewayCard({ keyIsSet, onSaveKey }) {
  const [form, setForm] = useState(null);
  const [key, setKey] = useState("");
  const [saved, setSaved] = useState(false);
  const [tested, setTested] = useState(null);
  const { busy, error, run } = useTask();

  useEffect(() => {
    api("/settings/gateway").then(setForm).catch(() => {});
  }, []);
  if (!form) return null;
  const set = (change) => setForm((f) => ({ ...f, ...change }));

  const save = () =>
    run("Saving…", async () => {
      if (key.trim()) {
        await onSaveKey("gateway", key.trim());
        setKey("");
      }
      setForm(await api("/settings/gateway", { method: "PUT", body: { url: form.url, model: form.model, images: form.images, image_model: form.image_model } }));
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    });
  const test = () =>
    run("Testing…", async () => {
      setTested(await api("/settings/gateway/test", { method: "POST" }));
    });

  return (
    <Card
      title="🔀 AI gateway (OmniRoute or any OpenAI-compatible address)"
      subtitle="One address that sits in front of many AI services. The Script Writer, picture prompts and Batch & Autopilot try it first; pictures can go through it too."
      actions={form.url ? <Badge tone="green">● In use</Badge> : <Badge>Off</Badge>}
    >
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="block text-xs text-slate-400 sm:col-span-2">
          Address (empty = not used)
          <input value={form.url} onChange={(e) => set({ url: e.target.value })} placeholder="http://localhost:20128/v1" className={`${input} mt-1 w-full font-mono`} />
        </label>
        <label className="block text-xs text-slate-400">
          Key (if the gateway asks for one) {keyIsSet && <span className="text-emerald-300">✓ saved</span>}
          <input type="password" value={key} onChange={(e) => setKey(e.target.value)} autoComplete="off" placeholder={keyIsSet ? "•••••••• (type to replace)" : "Paste the gateway's key"} className={`${input} mt-1 w-full font-mono`} />
        </label>
        <label className="block text-xs text-slate-400">
          Model for text
          <input value={form.model} onChange={(e) => set({ model: e.target.value })} placeholder="auto" className={`${input} mt-1 w-full font-mono`} />
        </label>
        <label className="flex items-center gap-2 text-sm text-slate-300 sm:col-span-2">
          <input type="checkbox" checked={form.images} onChange={(e) => set({ images: e.target.checked })} /> Make pictures through it too
        </label>
        {form.images && (
          <label className="block text-xs text-slate-400 sm:col-span-2">
            Model for pictures (a model the gateway offers for image generation)
            <input value={form.image_model} onChange={(e) => set({ image_model: e.target.value })} placeholder="e.g. the name shown in the gateway's model list" className={`${input} mt-1 w-full font-mono`} />
          </label>
        )}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button variant="primary" size="sm" onClick={save}>Save</Button>
        <Button size="sm" disabled={!form.url} onClick={test}>Test the connection</Button>
        {busy && <span className="text-sm text-slate-400">{busy}</span>}
        {saved && <span className="text-sm text-emerald-300">✓ Saved</span>}
        {tested && <span className="text-sm text-emerald-300">✓ Connected: {tested.models} models{tested.examples.length ? ` (${tested.examples.slice(0, 3).join(", ")}…)` : ""}</span>}
      </div>
      <details className="mt-4 text-sm text-slate-400">
        <summary className="cursor-pointer">How to run OmniRoute on this computer</summary>
        <ol className="mt-2 list-decimal space-y-1 pl-5">
          <li>Install Node.js, then in PowerShell: <code className="text-xs">npm install -g omniroute</code></li>
          <li>Start it with <code className="text-xs">omniroute</code> and open <code className="text-xs">http://localhost:20128</code>.</li>
          <li>In its dashboard connect the AI services you have an account with, and create an API key.</li>
          <li>Come back here: address <code className="text-xs">http://localhost:20128/v1</code>, paste the key, model <code className="text-xs">auto</code>, then Test.</li>
        </ol>
      </details>
      <div className="mt-3">
        <Notice tone="warn">Use only accounts and keys that are yours, and the services' official free tiers. Some gateway options borrow a consumer login or hide the connection: those can break a service's terms and get the account blocked.</Notice>
      </div>
      {error && <div className="mt-3"><Notice tone="error">{error}</Notice></div>}
    </Card>
  );
}
