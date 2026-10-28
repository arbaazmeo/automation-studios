// Settings: add API keys here instead of editing the .env file by hand.
// Keys are saved on this computer only, and the page never shows a saved key again.
import { useEffect, useState } from "react";

import { api } from "../api.js";
import { Badge, Button, Card, Notice, PageHeader, input, useTask } from "../components/ui.jsx";

const KEYS = [
  { id: "anthropic", name: "Claude (Anthropic)", use: "AI script writer (main AI)", link: "https://console.anthropic.com/settings/keys" },
  { id: "gemini", name: "Google Gemini", use: "Image Studio and backup AI", link: "https://aistudio.google.com/apikey" },
  { id: "groq", name: "Groq", use: "Captions for imported voiceovers (free)", link: "https://console.groq.com/keys" },
  { id: "elevenlabs", name: "ElevenLabs", use: "Voice cloning and voice design", link: "https://elevenlabs.io/app/settings/api-keys" },
  { id: "youtube", name: "YouTube Data API", use: "Competitor research and publishing", link: "https://console.cloud.google.com/apis/library/youtube.googleapis.com" },
];

function KeyRow({ info, isSet, onSave }) {
  const [value, setValue] = useState("");
  const [show, setShow] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-3 border-b border-slate-800 py-4 last:border-0">
      <div className="w-full sm:w-56">
        <div className="flex items-center gap-2 font-medium">
          {info.name} {isSet ? <Badge tone="green">✓ Saved</Badge> : <Badge>Not set</Badge>}
        </div>
        <div className="text-xs text-slate-500">{info.use}</div>
        <a href={info.link} target="_blank" rel="noreferrer" className="text-xs text-sky-400 hover:underline">
          Get a key ↗
        </a>
      </div>
      <div className="flex min-w-0 flex-1 gap-2">
        <input
          type={show ? "text" : "password"}
          value={value}
          autoComplete="off"
          spellCheck={false}
          onChange={(e) => setValue(e.target.value)}
          placeholder={isSet ? "•••••••• (saved, type to replace)" : "Paste your key"}
          className={`${input} min-w-0 flex-1 font-mono`}
        />
        <Button size="sm" onClick={() => setShow((s) => !s)} title={show ? "Hide" : "Show"}>
          {show ? "🙈" : "👁"}
        </Button>
        <Button size="sm" variant="primary" disabled={!value.trim()} onClick={() => onSave(info.id, value.trim()).then((ok) => ok && setValue(""))}>
          Save
        </Button>
        {isSet && (
          <Button size="sm" variant="danger" onClick={() => window.confirm(`Remove the ${info.name} key?`) && onSave(info.id, "")}>
            Remove
          </Button>
        )}
      </div>
    </div>
  );
}

export default function Settings({ health }) {
  const [status, setStatus] = useState({});
  const [saved, setSaved] = useState("");
  const { error, run } = useTask();

  useEffect(() => {
    api("/settings/keys").then(setStatus).catch(() => {});
  }, []);

  const save = async (id, value) => {
    const result = await run("", () => api("/settings/keys", { method: "PUT", body: { [id]: value } }));
    if (result) {
      setStatus(result);
      setSaved(value ? "Key saved." : "Key removed.");
      setTimeout(() => setSaved(""), 3000);
    }
    return !!result;
  };

  return (
    <div>
      <PageHeader eyebrow="App" title="Settings" />
      <div className="space-y-6">
        <Card title="API keys" subtitle="Saved in the .env file on this computer only. Never share them or show them in screenshots.">
          {KEYS.map((k) => (
            <KeyRow key={k.id} info={k} isSet={!!status[k.id]} onSave={save} />
          ))}
          {saved && <Notice tone="ok">✓ {saved}</Notice>}
          {error && <Notice tone="error">{error}</Notice>}
        </Card>

        <Card title="This computer">
          <dl className="grid gap-3 text-sm sm:grid-cols-3">
            <div>
              <dt className="text-slate-500">Version</dt>
              <dd>{health?.version ?? "–"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">FFmpeg</dt>
              <dd>{health ? (health.ffmpeg ? "✓ Found" : "✗ Not found") : "–"}</dd>
            </div>
            <div>
              <dt className="text-slate-500">Video encoding</dt>
              <dd>{health?.encoder === "qsv" ? "Intel QSV (graphics card, fast)" : health?.encoder ? "CPU (x264)" : "–"}</dd>
            </div>
          </dl>
          {health?.warnings?.map((w) => (
            <div key={w} className="mt-3">
              <Notice tone="warn">⚠ {w}</Notice>
            </div>
          ))}
        </Card>
      </div>
    </div>
  );
}
