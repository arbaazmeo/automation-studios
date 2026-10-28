// Browse every voice: search, filter by language and gender, listen, choose.
import { useMemo, useState } from "react";

import { api } from "../api.js";
import { Badge, Button, Chip, PlayButton, input, usePlayer } from "./ui.jsx";

// The voice list is big, so it's fetched once and shared by every page
let cached = null;
export function loadVoices(refresh = false) {
  if (!cached || refresh) {
    cached = api(`/voices${refresh ? "?refresh=true" : ""}`).catch((err) => {
      cached = null;
      throw err;
    });
  }
  return cached;
}

export function previewUrl(voice, text) {
  if (voice.provider === "elevenlabs" && !text) return voice.preview_url;
  const q = text ? `?text=${encodeURIComponent(text)}` : "";
  return `/api/voices/${encodeURIComponent(voice.id)}/preview${q}`;
}

export function VoiceRow({ voice, selected, onSelect, extra }) {
  const { playing, toggle } = usePlayer();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const url = previewUrl(voice);

  async function listen() {
    setError("");
    setLoading(true);
    try {
      await toggle(voice.id, url);
    } catch {
      setError("Couldn't play the sample (is the internet on?)");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className={`flex items-center gap-3 rounded-xl border p-3 transition ${selected ? "border-sky-500 bg-sky-500/10" : "border-slate-800 hover:border-slate-700"}`}>
      {url ? <PlayButton playing={playing === voice.id} loading={loading} onClick={listen} /> : <span className="w-9" />}
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium">{voice.name}</span>
          {voice.provider === "elevenlabs" && <Badge tone="pink">ElevenLabs</Badge>}
          {voice.multilingual && voice.provider === "edge" && <Badge tone="sky">Multilingual</Badge>}
        </div>
        <div className="truncate text-xs text-slate-500">
          {voice.language} · {voice.gender}
          {voice.traits.length > 0 && ` · ${voice.traits.slice(0, 3).join(", ")}`}
        </div>
        {error && <div className="text-xs text-red-400">{error}</div>}
      </div>
      {extra}
      {onSelect && (
        <Button size="sm" variant={selected ? "success" : "ghost"} onClick={() => onSelect(voice)}>
          {selected ? "✓ Chosen" : "Use"}
        </Button>
      )}
    </div>
  );
}

export default function VoiceBrowser({ voices, selectedId, onSelect, initialLanguage = "" }) {
  const [search, setSearch] = useState("");
  const [language, setLanguage] = useState(initialLanguage);
  const [gender, setGender] = useState("");
  const [kind, setKind] = useState("all");
  const [limit, setLimit] = useState(60);

  // "English (United States)" → group "English"
  const languages = useMemo(() => {
    const counts = {};
    for (const v of voices) {
      const base = v.language.split(" (")[0];
      counts[base] = (counts[base] ?? 0) + 1;
    }
    return Object.entries(counts).sort(([a], [b]) => a.localeCompare(b));
  }, [voices]);

  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = voices.filter((v) => {
    if (language && v.language.split(" (")[0] !== language) return false;
    if (gender && v.gender !== gender) return false;
    if (kind === "multi" && !v.multilingual) return false;
    if (kind === "mine" && v.provider !== "elevenlabs") return false;
    const text = `${v.name} ${v.language} ${v.locale} ${v.traits.join(" ")} ${v.id}`.toLowerCase();
    return words.every((w) => text.includes(w));
  });

  return (
    <div>
      <div className="flex flex-wrap gap-2">
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search: name, language, warm, news…" className={`${input} min-w-0 flex-1`} />
        <select value={language} onChange={(e) => setLanguage(e.target.value)} className={input}>
          <option value="">All languages ({languages.length})</option>
          {languages.map(([name, count]) => (
            <option key={name} value={name}>
              {name} ({count})
            </option>
          ))}
        </select>
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        {[["", "Any gender"], ["Female", "Female"], ["Male", "Male"]].map(([value, label]) => (
          <Chip key={label} active={gender === value} onClick={() => setGender(value)}>
            {label}
          </Chip>
        ))}
        <span className="mx-1 w-px bg-slate-800" />
        {[["all", "All voices"], ["multi", "Multilingual"], ["mine", "My ElevenLabs voices"]].map(([value, label]) => (
          <Chip key={value} active={kind === value} onClick={() => setKind(value)}>
            {label}
          </Chip>
        ))}
      </div>
      <p className="mt-3 text-xs text-slate-500">
        {shown.length} of {voices.length} voices
      </p>
      <div className="mt-2 space-y-2">
        {shown.slice(0, limit).map((v) => (
          <VoiceRow key={v.id} voice={v} selected={v.id === selectedId} onSelect={onSelect} />
        ))}
      </div>
      {shown.length > limit && (
        <Button className="mt-3 w-full" onClick={() => setLimit((n) => n + 60)}>
          Show more ({shown.length - limit} left)
        </Button>
      )}
    </div>
  );
}
