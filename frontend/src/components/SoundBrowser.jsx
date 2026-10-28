// Browse sounds: the built-in library (works offline, no credit needed) and
// free online libraries (Openverse / Internet Archive). Listen, then add.
import { useEffect, useState } from "react";

import { api, formatTime } from "../api.js";
import { Badge, Button, Chip, Notice, PlayButton, Tabs, input, usePlayer, useTask } from "./ui.jsx";

const LICENSES = { cc0: "CC0 · no credit needed", pdm: "Public domain", by: "CC BY · credit needed", "by-sa": "CC BY-SA · credit needed" };
const IDEAS = {
  music: ["calm", "cinematic", "epic", "piano", "happy", "dark ambient", "lofi", "documentary", "suspense", "acoustic"],
  sfx: ["whoosh", "swoosh", "boom", "click", "pop", "camera", "applause", "door", "footsteps", "thunder"],
};

let builtinCache = null;
const loadBuiltin = () => (builtinCache ??= api("/sounds").catch((err) => ((builtinCache = null), Promise.reject(err))));

function Row({ id, title, meta, url, onAdd, adding, badge }) {
  const { playing, toggle } = usePlayer();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  async function listen() {
    setError("");
    setLoading(true);
    try {
      await toggle(id, url);
    } catch {
      setError("Couldn't play this one");
    } finally {
      setLoading(false);
    }
  }
  return (
    <div className="flex items-center gap-3 rounded-xl border border-slate-800 p-3 transition hover:border-slate-700">
      <PlayButton playing={playing === id} loading={loading} onClick={listen} />
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate font-medium">{title}</span>
          {badge}
        </div>
        <div className="truncate text-xs text-slate-500">{meta}</div>
        {error && <div className="text-xs text-red-400">{error}</div>}
      </div>
      {onAdd && (
        <Button size="sm" variant="success" disabled={adding} onClick={onAdd}>
          + Add
        </Button>
      )}
    </div>
  );
}

function Builtin({ kind, onAdd, adding }) {
  const [sounds, setSounds] = useState([]);
  const [category, setCategory] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    loadBuiltin().then(setSounds).catch((err) => setError(err.message));
  }, []);
  const mine = sounds.filter((s) => s.kind === kind);
  const categories = [...new Set(mine.map((s) => s.category))];
  const shown = mine.filter((s) => !category || s.category === category);
  return (
    <div>
      <p className="mb-3 text-xs text-slate-500">Made by the app itself: no internet, no licence, no credit needed. The first play can take a few seconds.</p>
      <div className="mb-3 flex flex-wrap gap-2">
        <Chip active={!category} onClick={() => setCategory("")}>
          All
        </Chip>
        {categories.map((c) => (
          <Chip key={c} active={category === c} onClick={() => setCategory(c)}>
            {c}
          </Chip>
        ))}
      </div>
      {error && <Notice tone="error">{error}</Notice>}
      <div className="grid gap-2 md:grid-cols-2">
        {shown.map((s) => (
          <Row
            key={s.id}
            id={`builtin-${s.id}`}
            title={s.name}
            meta={`${s.category} · ${s.description} · ${formatTime(s.duration)}${s.kind === "music" ? " loop" : ""}`}
            url={`/api/sounds/${s.id}/audio`}
            onAdd={onAdd && (() => onAdd({ source: "builtin", sound: s }))}
            adding={adding}
          />
        ))}
      </div>
    </div>
  );
}

function Online({ kind, onAdd, adding }) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState(null);
  const { busy, error, run } = useTask();
  const search = (q) =>
    run("Searching the free libraries… (up to a minute)", async () => {
      setQuery(q);
      setResults(await api(`/music/search?q=${encodeURIComponent(q)}&kind=${kind}`));
    });
  return (
    <div>
      <p className="mb-3 text-xs text-slate-500">Real recordings from Openverse and the Internet Archive. Only licences that allow monetised videos are shown.</p>
      <form onSubmit={(e) => (e.preventDefault(), search(query))} className="flex gap-2">
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder={kind === "music" ? "calm, epic, piano…" : "whoosh, click, boom…"} className={`${input} min-w-0 flex-1`} />
        <Button type="submit" variant="primary" disabled={!!busy}>
          Search
        </Button>
      </form>
      <div className="mt-3 flex flex-wrap gap-2">
        {IDEAS[kind].map((idea) => (
          <Chip key={idea} active={query === idea} onClick={() => search(idea)}>
            {idea}
          </Chip>
        ))}
      </div>
      {busy && <p className="mt-3 text-sm text-sky-300">{busy}</p>}
      {error && (
        <div className="mt-3">
          <Notice tone="error">{error}</Notice>
          <p className="mt-2 text-xs text-slate-500">Tip: the Built-in tab always works, even offline.</p>
        </div>
      )}
      {results && !results.length && <p className="mt-3 text-sm text-slate-500">Nothing found. Try another word.</p>}
      <div className="mt-3 space-y-2">
        {results?.map((t) => (
          <Row
            key={t.id}
            id={`online-${t.id}`}
            title={t.title}
            meta={`${t.creator} · ${t.duration ? formatTime(t.duration) : "?"}`}
            badge={<Badge tone={t.credit ? "amber" : "green"}>{LICENSES[t.license] ?? t.license}</Badge>}
            url={t.url}
            onAdd={onAdd && (() => onAdd({ source: "online", track: t }))}
            adding={adding}
          />
        ))}
      </div>
    </div>
  );
}

export default function SoundBrowser({ kind, onKindChange, onAdd, adding = false }) {
  const [tab, setTab] = useState("builtin");
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        {onKindChange ? (
          <Tabs tabs={[{ id: "music", label: "♪ Music" }, { id: "sfx", label: "✦ Sound effects" }]} value={kind} onChange={onKindChange} />
        ) : (
          <span />
        )}
        <Tabs tabs={[{ id: "builtin", label: "Built-in" }, { id: "online", label: "Search online" }]} value={tab} onChange={setTab} />
      </div>
      <div className="mt-4">
        {tab === "builtin" ? <Builtin kind={kind} onAdd={onAdd} adding={adding} /> : <Online key={kind} kind={kind} onAdd={onAdd} adding={adding} />}
      </div>
    </div>
  );
}
