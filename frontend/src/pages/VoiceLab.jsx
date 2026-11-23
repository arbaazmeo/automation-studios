import { Mic } from "lucide-react";
// Voice Lab: every voice, auto voice (finds the language), try your own text,
// voice design (describe a voice) and voice cloning (copy a voice, with permission).
import { useEffect, useRef, useState } from "react";

import { api, upload } from "../api.js";
import VoiceBrowser, { VoiceRow, loadVoices, previewUrl } from "../components/VoiceBrowser.jsx";
import { Badge, Button, Card, Chip, Notice, PageHeader, PlayButton, Tabs, input, usePlayer, useTask } from "../components/ui.jsx";
import { go, href } from "../router.js";

const TABS = [
  { id: "library", label: "Voice library" },
  { id: "auto", label: "Auto voice" },
  { id: "design", label: "Voice design" },
  { id: "clone", label: "Voice cloning" },
];

function NeedsElevenLabs() {
  return (
    <Notice tone="info">
      This uses <b>ElevenLabs</b>. Add your ElevenLabs API key on the{" "}
      <a href={href("/settings")} className="underline">
        Settings page
      </a>{" "}
      first. Voice design works on the free ElevenLabs plan; cloning needs the Starter plan or higher.
    </Notice>
  );
}

function Library({ voices, onRefresh }) {
  const [chosen, setChosen] = useState(null);
  const [text, setText] = useState("");
  const { playing, toggle } = usePlayer();
  const { busy, error, run } = useTask();

  const speak = () =>
    run("Making the sample…", async () => {
      // download first so errors are shown, then play
      const url = previewUrl(chosen, text.trim());
      const res = await fetch(url);
      if (!res.ok) throw new Error((await res.json().catch(() => null))?.detail ?? "Sample failed");
      await toggle(`try-${chosen.id}`, URL.createObjectURL(await res.blob()));
    });

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_320px]">
      <Card
        title="All voices"
        subtitle="Listen to any voice, then pick it in a project's Script & voice step."
        actions={
          <Button size="sm" onClick={onRefresh}>
            ↻ Update list
          </Button>
        }
      >
        <VoiceBrowser voices={voices} selectedId={chosen?.id} onSelect={setChosen} />
      </Card>
      <div className="lg:sticky lg:top-6 lg:self-start">
        <Card title="Try your own text">
          {chosen ? (
            <>
              <p className="text-sm text-slate-400">
                Voice: <span className="text-slate-100">{chosen.name}</span> · {chosen.language}
              </p>
              <textarea value={text} onChange={(e) => setText(e.target.value)} rows={5} maxLength={400} placeholder="Type a sentence from your script…" className={`${input} mt-3 w-full`} />
              <Button variant="primary" className="mt-3 w-full" disabled={!text.trim() || !!busy} onClick={speak}>
                {playing === `try-${chosen.id}` ? "■ Stop" : "▶ Speak"}
              </Button>
              {busy && <p className="mt-2 text-xs text-sky-300">{busy}</p>}
              {error && <p className="mt-2 text-xs text-red-400">{error}</p>}
            </>
          ) : (
            <p className="text-sm text-slate-500">Press “Use” on a voice to try it with your own words.</p>
          )}
        </Card>
      </div>
    </div>
  );
}

function AutoVoice() {
  const [text, setText] = useState("");
  const [gender, setGender] = useState("");
  const [result, setResult] = useState(null);
  const { busy, error, run } = useTask();

  const detect = () =>
    run("Reading your script…", async () =>
      setResult(await api("/voices/auto", { method: "POST", body: { text, gender: gender || null } })),
    );

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card title="Paste your script" subtitle="The app finds the language and suggests the voices that speak it best.">
        <textarea value={text} onChange={(e) => setText(e.target.value)} rows={9} placeholder="Paste a paragraph or the whole script, in any language…" className={`${input} w-full`} />
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {[["", "Any"], ["Female", "Female"], ["Male", "Male"]].map(([value, label]) => (
            <Chip key={label} active={gender === value} onClick={() => setGender(value)}>
              {label}
            </Chip>
          ))}
          <Button variant="primary" className="ml-auto" disabled={!text.trim() || !!busy} onClick={detect}>
            Find the best voice
          </Button>
        </div>
        {error && <p className="mt-2 text-sm text-red-400">{error}</p>}
      </Card>
      <Card title="Suggested voices">
        {!result && <p className="text-sm text-slate-500">Suggestions appear here.</p>}
        {result && !result.language && <Notice tone="warn">Couldn't tell the language. Paste a longer piece of the script.</Notice>}
        {result?.language && (
          <>
            <p className="mb-3 text-sm text-slate-300">
              Language: <Badge tone="green">{result.language_name ?? result.language}</Badge>
            </p>
            {!result.voices.length && <Notice tone="warn">No voices found for this language.</Notice>}
            <div className="space-y-2">
              {result.voices.map((v, i) => (
                <VoiceRow key={v.id} voice={v} extra={i === 0 && <Badge tone="amber">Best match</Badge>} />
              ))}
            </div>
            <p className="mt-3 text-xs text-slate-500">
              In a project, the <b>Auto</b> button in the Script & voice step does this for you.
            </p>
          </>
        )}
      </Card>
    </div>
  );
}

const DESIGN_IDEAS = [
  "A deep, calm male narrator in his 50s with a warm British accent, perfect for history documentaries",
  "A young, energetic female voice with an American accent, fast and excited, for YouTube Shorts",
  "An old, raspy storyteller whispering slowly, mysterious and slightly scary, for horror stories",
  "A friendly Pakistani male voice speaking clearly and warmly, like a teacher explaining science",
];

function Design({ hasKey, onSaved }) {
  const [description, setDescription] = useState("");
  const [sample, setSample] = useState("");
  const [previews, setPreviews] = useState([]);
  const [pick, setPick] = useState(null);
  const [name, setName] = useState("");
  const [saved, setSaved] = useState(null);
  const { playing, toggle } = usePlayer();
  const { busy, error, run } = useTask();

  const create = () =>
    run("Designing 3 voices… (about 20 seconds)", async () => {
      setSaved(null);
      const res = await api("/voices/design", { method: "POST", body: { description, text: sample.trim() || null } });
      setPreviews(res.previews);
      setPick(res.previews[0]?.id ?? null);
    });
  const save = () =>
    run("Saving…", async () => {
      const voice = await api("/voices/design/save", { method: "POST", body: { name, description, generated_id: pick } });
      setSaved(voice);
      onSaved();
    });

  return (
    <div className="space-y-6">
      {!hasKey && <NeedsElevenLabs />}
      <Card title="1. Describe the voice" subtitle="Age, gender, accent, tone, speed and what it's for. The more detail, the better.">
        <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={3} maxLength={1000} placeholder={DESIGN_IDEAS[0]} className={`${input} w-full`} />
        <div className="mt-2 flex flex-wrap gap-2">
          {DESIGN_IDEAS.map((idea) => (
            <button key={idea} onClick={() => setDescription(idea)} className="rounded-full border border-slate-700 px-3 py-1 text-left text-xs text-slate-400 hover:border-slate-500 hover:text-slate-200">
              {idea.slice(0, 48)}…
            </button>
          ))}
        </div>
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer text-slate-400">What should the samples say? (optional)</summary>
          <textarea value={sample} onChange={(e) => setSample(e.target.value)} rows={3} maxLength={1000} placeholder="At least 100 letters, or leave empty for an automatic sentence" className={`${input} mt-2 w-full`} />
        </details>
        <Button variant="primary" className="mt-4" disabled={!hasKey || description.trim().length < 20 || !!busy} onClick={create}>
          Design voices
        </Button>
        {description && description.trim().length < 20 && <p className="mt-2 text-xs text-slate-500">Write at least 20 letters.</p>}
      </Card>

      {previews.length > 0 && (
        <Card title="2. Pick your favourite" subtitle="Listen to each one, choose, then give it a name.">
          <div className="grid gap-3 sm:grid-cols-3">
            {previews.map((p, i) => (
              <button
                key={p.id}
                onClick={() => setPick(p.id)}
                className={`flex items-center gap-3 rounded-xl border p-3 text-left ${pick === p.id ? "border-sky-500 bg-sky-500/10" : "border-slate-800"}`}
              >
                <PlayButton playing={playing === p.id} onClick={(e) => (e.stopPropagation(), toggle(p.id, p.url))} />
                <span className="font-medium">Voice {i + 1}</span>
                {pick === p.id && <span className="ml-auto text-sky-400">✓</span>}
              </button>
            ))}
          </div>
          <div className="mt-4 flex flex-wrap gap-3">
            <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Name, e.g. History Narrator" className={`${input} min-w-0 flex-1`} />
            <Button variant="success" disabled={!name.trim() || !pick || !!busy} onClick={save}>
              Save to my voices
            </Button>
          </div>
        </Card>
      )}
      {busy && <p className="text-sm text-sky-300">{busy}</p>}
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="ok">✓ “{saved.name}” is saved. Pick it in any project under Script & voice → My ElevenLabs voices.</Notice>}
    </div>
  );
}

function Clone({ hasKey, onSaved }) {
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [files, setFiles] = useState([]);
  const [removeNoise, setRemoveNoise] = useState(true);
  const [consent, setConsent] = useState(false);
  const [saved, setSaved] = useState(null);
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef(null);
  const { busy, error, run } = useTask();

  const addFiles = (list) => setFiles((now) => [...now, ...[...list].filter((f) => f.type.startsWith("audio") || /\.(mp3|wav|m4a|ogg|flac|aac|webm)$/i.test(f.name))].slice(0, 25));
  const create = () =>
    run("Cloning the voice… (up to a minute)", async () => {
      const voice = await upload("/voices/clone", files, { name, description, consent, remove_noise: removeNoise });
      setSaved(voice);
      setFiles([]);
      onSaved();
    });

  const totalMb = files.reduce((n, f) => n + f.size, 0) / 1e6;
  return (
    <div className="space-y-6">
      {!hasKey && <NeedsElevenLabs />}
      <Card title="Make a copy of a voice" subtitle="Upload 1–3 minutes of clear speech: one speaker, no music, little background noise.">
        <div
          onDragOver={(e) => (e.preventDefault(), setDragging(true))}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => (e.preventDefault(), setDragging(false), addFiles(e.dataTransfer.files))}
          onClick={() => fileInput.current.click()}
          className={`cursor-pointer rounded-xl border-2 border-dashed p-8 text-center transition ${dragging ? "border-sky-500 bg-sky-500/10" : "border-slate-700 hover:border-slate-500"}`}
        >
          <Mic strokeWidth={1.5} className="mx-auto h-9 w-9 text-slate-500" />
          <p className="mt-2 text-sm text-slate-300">Drop recordings here, or click to browse</p>
          <p className="text-xs text-slate-500">MP3, WAV, M4A… up to 25 files</p>
        </div>
        <input ref={fileInput} type="file" multiple accept="audio/*" hidden onChange={(e) => (addFiles(e.target.files), (e.target.value = ""))} />
        {files.length > 0 && (
          <ul className="mt-3 space-y-1 text-sm">
            {files.map((f, i) => (
              <li key={`${f.name}-${i}`} className="flex items-center justify-between rounded-lg bg-slate-950/60 px-3 py-1.5">
                <span className="truncate">{f.name}</span>
                <button onClick={() => setFiles((all) => all.filter((_, j) => j !== i))} className="text-slate-500 hover:text-red-400">
                  ✕
                </button>
              </li>
            ))}
            <li className="text-xs text-slate-500">{totalMb.toFixed(1)} MB</li>
          </ul>
        )}
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Voice name, e.g. My voice" className={input} />
          <input value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Description (optional)" className={input} />
        </div>
        <label className="mt-3 flex items-center gap-2 text-sm text-slate-300">
          <input type="checkbox" checked={removeNoise} onChange={(e) => setRemoveNoise(e.target.checked)} className="h-4 w-4 accent-sky-500" />
          Clean up background noise
        </label>
        <label className="mt-3 flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/5 p-3 text-sm text-amber-100">
          <input type="checkbox" checked={consent} onChange={(e) => setConsent(e.target.checked)} className="mt-0.5 h-4 w-4 accent-amber-500" />
          <span>
            This is <b>my own voice</b>, or I have the speaker's <b>permission</b> to clone it. I won't use it to pretend
            to be someone or to mislead people.
          </span>
        </label>
        <Button variant="primary" className="mt-4" disabled={!hasKey || !files.length || !name.trim() || !consent || !!busy} onClick={create}>
          Clone voice
        </Button>
      </Card>
      {busy && <p className="text-sm text-sky-300">{busy}</p>}
      {error && <Notice tone="error">{error}</Notice>}
      {saved && <Notice tone="ok">✓ “{saved.name}” is ready. Pick it in any project under Script & voice → My ElevenLabs voices.</Notice>}
    </div>
  );
}

function MyVoices({ voices, onChanged }) {
  const mine = voices.filter((v) => v.provider === "elevenlabs" && v.traits.some((t) => ["Cloned", "Generated", "Designed", "Professional"].includes(t)));
  const { error, run } = useTask();
  const remove = (v) =>
    window.confirm(`Delete “${v.name}” from your ElevenLabs account?`) &&
    run("", async () => {
      await api(`/voices/${encodeURIComponent(v.id)}`, { method: "DELETE" });
      onChanged();
    });
  if (!mine.length) return null;
  return (
    <Card title="My voices" subtitle="Voices you cloned or designed.">
      <div className="space-y-2">
        {mine.map((v) => (
          <VoiceRow key={v.id} voice={v} extra={<Button size="sm" variant="danger" onClick={() => remove(v)}>Delete</Button>} />
        ))}
      </div>
      {error && <p className="mt-2 text-sm text-red-400">{error}</p>}
    </Card>
  );
}

export default function VoiceLab({ tab = "library", health }) {
  const [voices, setVoices] = useState([]);
  const [error, setError] = useState("");
  const hasKey = !!health?.keys?.elevenlabs;

  const load = (refresh = false) =>
    loadVoices(refresh)
      .then(setVoices)
      .catch((err) => setError(err.message));
  useEffect(() => {
    load();
  }, []);

  const languages = new Set(voices.map((v) => v.language.split(" (")[0])).size;
  const accents = new Set(voices.map((v) => v.locale).filter(Boolean)).size;
  return (
    <div>
      <PageHeader
        eyebrow="Voice"
        title="Voice Lab"
        subtitle={
          voices.length > 50
            ? `${voices.length} voices · ${languages} languages · ${accents} accents, plus voice design and cloning.`
            : "Hundreds of voices in many languages, plus voice design and cloning."
        }
      />
      <Tabs tabs={TABS} value={tab} onChange={(id) => go(`/voice-lab/${id}`)} />
      <div className="mt-6">
        {error && <Notice tone="error">{error}</Notice>}
        {tab === "library" && <Library voices={voices} onRefresh={() => load(true)} />}
        {tab === "auto" && <AutoVoice />}
        {tab === "design" && <Design hasKey={hasKey} onSaved={() => load(true)} />}
        {tab === "clone" && <Clone hasKey={hasKey} onSaved={() => load(true)} />}
        {(tab === "design" || tab === "clone") && (
          <div className="mt-6">
            <MyVoices voices={voices} onChanged={() => load(true)} />
          </div>
        )}
      </div>
    </div>
  );
}
