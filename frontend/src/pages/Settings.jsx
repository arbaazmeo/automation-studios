import { Eye, EyeOff } from "lucide-react";
// Settings: add API keys here instead of editing the .env file by hand.
// Keys are saved on this computer only, and the page never shows a saved key again.
import { useEffect, useState } from "react";

import { api } from "../api.js";
import { Badge, Button, Card, Notice, PageHeader, input, useTask } from "../components/ui.jsx";
import VoiceCheckCard from "../components/VoiceCheckCard.jsx";
import AiModelsCard from "../components/AiModelsCard.jsx";
import HouseRulesCard from "../components/HouseRulesCard.jsx";
import GatewayCard from "../components/GatewayCard.jsx";
import { LogCard, StorageCard, UpdateCard } from "../components/MaintenanceCards.jsx";
import WhiskCard from "../components/WhiskCard.jsx";

const KEYS = [
  { id: "groq", name: "Groq", use: "FREE: script writer + captions for imported voiceovers", link: "https://console.groq.com/keys", free: true },
  { id: "gemini", name: "Google Gemini", use: "FREE tier: script writer backup. Pictures need billing turned on in AI Studio (the Gemini app's Pro plan doesn't cover the API)", link: "https://aistudio.google.com/apikey", free: true },
  { id: "cloudflare", name: "Cloudflare API token", use: "FREE daily AI pictures (Workers AI). Create a token with “Workers AI” permission", link: "https://dash.cloudflare.com/profile/api-tokens", free: true },
  { id: "cloudflare_account", name: "Cloudflare account ID", use: "Shown on your Cloudflare dashboard's right side (Account ID)", link: "https://dash.cloudflare.com/", free: true },
  { id: "pollinations", name: "Pollinations key (optional)", use: "FREE pictures work without it; a free key gives higher limits", link: "https://enter.pollinations.ai", free: true },
  { id: "anthropic", name: "Claude (Anthropic)", use: "Paid: the best script writer (off in free mode)", link: "https://console.anthropic.com/settings/keys" },
  { id: "elevenlabs", name: "ElevenLabs", use: "Voice cloning and voice design", link: "https://elevenlabs.io/app/settings/api-keys" },
  { id: "youtube", name: "YouTube Data API", use: "Competitor research and publishing", link: "https://console.cloud.google.com/apis/library/youtube.googleapis.com" },
];

function KeyRow({ info, isSet, onSave }) {
  const [value, setValue] = useState("");
  const [show, setShow] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-3 border-b border-slate-800 py-4 last:border-0">
      <div className="w-full sm:w-56">
        <div className="flex flex-wrap items-center gap-2 font-medium">
          {info.name} {isSet ? <Badge tone="green">✓ Saved</Badge> : <Badge>Not set</Badge>}
          {info.free && <Badge tone="sky">Free</Badge>}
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
          {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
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
  const [free, setFree] = useState(null);
  const { error, run } = useTask();

  useEffect(() => {
    api("/settings/keys").then(setStatus).catch(() => {});
    api("/settings/free-mode").then((f) => setFree(f.free_only)).catch(() => {});
  }, []);
  const toggleFree = async (on) => {
    const result = await run("", () => api("/settings/free-mode", { method: "PUT", body: { free_only: on } }));
    if (result) setFree(result.free_only);
  };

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
        <Card
          title="Free mode"
          subtitle="Only ever use free services, so nothing is charged. The paid ones (Claude, Gemini's picture model) are switched off."
          actions={
            free !== null && (
              <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
                <input type="checkbox" role="switch" checked={free} onChange={(e) => toggleFree(e.target.checked)} aria-label="Free mode" className="h-5 w-5 accent-emerald-500" />
                {free ? <span className="text-emerald-300">On</span> : <span className="text-slate-400">Off</span>}
              </label>
            )
          }
        >
          <ul className="grid gap-2 text-sm sm:grid-cols-2">
            <li className="rounded-lg border border-slate-800 p-3">
              <b>Script Writer</b> → <span className="text-emerald-300">Groq</span>, then <span className="text-emerald-300">Gemini</span>{" "}
              <span className="text-slate-500">(free accounts, no card; daily limits)</span>
            </li>
            <li className="rounded-lg border border-slate-800 p-3">
              <b>Image Studio</b> → <span className="text-emerald-300">Cloudflare FLUX</span>, then <span className="text-emerald-300">Pollinations</span>{" "}
              <span className="text-slate-500">(Pollinations needs no account at all)</span>
            </li>
            <li className="rounded-lg border border-slate-800 p-3">
              <b>Voices</b> → Microsoft Edge voices, 100+ languages <span className="text-slate-500">(always free, no key)</span>
            </li>
            <li className="rounded-lg border border-slate-800 p-3">
              <b>Editing, captions, effects, export</b> → on your computer <span className="text-slate-500">(always free)</span>
            </li>
          </ul>
          <p className="mt-3 text-xs text-slate-500">
            In free mode, Image Studio draws from words only (free services can't take reference pictures), so describe your characters in the
            references' notes and the style text. “Restyle” needs Gemini's paid model. When one free service is busy or used up for the day, the next is
            tried automatically.
          </p>
        </Card>

        <AiModelsCard />
        <VoiceCheckCard />
        <HouseRulesCard />
        <WhiskCard />
        <GatewayCard keyIsSet={!!status.gateway} onSaveKey={save} />
        <StorageCard />
        <UpdateCard />
        <LogCard />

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
              <dd>{health ? (health.ffmpeg ? "Found" : "Not found") : "–"}</dd>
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
