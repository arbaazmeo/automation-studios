// Batch & Autopilot: line up many videos (topics for the AI, or scripts you wrote) and
// let the app make them one after another: script → voice → pictures → captions →
// music → render. Optionally it pauses for your OK after the script or the pictures.
import { useCallback, useEffect, useRef, useState } from "react";

import { api } from "../api.js";
import FolderPicker from "../components/FolderPicker.jsx";
import { Badge, Button, Card, Notice, PageHeader, Tabs, input, useTask } from "../components/ui.jsx";
import { href } from "../router.js";
import { parseScripts, parseTopics, researchNote, titleFromFile } from "./autopilotText.js";

const SAVED = "studio.autopilot.2";
const LANGUAGES = { English: "en", Urdu: "ur", Hindi: "hi", Arabic: "ar", Spanish: "es", Portuguese: "pt", French: "fr", German: "de", Turkish: "tr", Indonesian: "id", Bengali: "bn", Japanese: "ja" };
const TONES = ["Engaging", "Dramatic", "Mysterious", "Funny", "Calm", "Educational", "Inspiring", "Dark"];
const LENGTHS = [[30, "30 s"], [60, "1 min"], [90, "1.5 min"], [180, "3 min"], [480, "8 min"], [900, "15 min"]];
const SHAPES = {
  short: { label: "Short · 9:16 (phone)", formats: ["9:16"], kind: "short" },
  long: { label: "Long · 16:9 (YouTube)", formats: ["16:9"], kind: "long" },
  both: { label: "Both shapes", formats: ["9:16", "16:9"], kind: "long" },
};
const DEFAULTS = { shape: "short", seconds: 60, language: "English", tone: "Engaging", voice: "", template: null, image_style: "", captions: true, music: "", reviewScript: false, reviewPictures: true, export_folder: "", notes: "" };

const loadSaved = () => {
  try {
    return { ...DEFAULTS, ...JSON.parse(localStorage.getItem(SAVED) || "{}") };
  } catch {
    return DEFAULTS;
  }
};

const STATE = {
  queued: ["slate", "Waiting its turn"],
  running: ["sky", "Making it…"],
  waiting: ["amber", "Needs your OK"],
  done: ["green", "Done"],
  error: ["red", "Stopped: problem"],
  cancelled: ["slate", "Stopped"],
};
const STEP_STYLE = {
  done: "bg-emerald-500/15 text-emerald-300",
  running: "bg-sky-500/20 text-sky-200 animate-pulse",
  waiting: "bg-amber-500/20 text-amber-200",
  error: "bg-red-500/20 text-red-300",
  stopped: "bg-slate-700 text-slate-300",
  todo: "bg-slate-800 text-slate-500",
};

function Field({ label, children, hint }) {
  return (
    <label className="block text-xs text-slate-400">
      {label}
      <div className="mt-1 text-sm text-slate-200">{children}</div>
      {hint && <span className="mt-0.5 block text-[11px] text-slate-500">{hint}</span>}
    </label>
  );
}

function NewBatch({ options, setOptions, templates, voices, writers, onQueued }) {
  const [tab, setTab] = useState("Topics");
  const [topics, setTopics] = useState("");
  const [pasted, setPasted] = useState("");
  const [files, setFiles] = useState([]); // [{ title, script }]
  const [picking, setPicking] = useState(false);
  const [instructions, setInstructions] = useState(null); // null: not loaded yet
  const [whisk, setWhisk] = useState(null);
  const { busy, error, run } = useTask();
  useEffect(() => {
    api("/rules").then((r) => setInstructions(r.house.instructions)).catch(() => setInstructions(""));
    api("/whisk/status").then(setWhisk).catch(() => {});
  }, []);
  const fileInput = useRef(null);
  const set = (change) => setOptions((o) => ({ ...o, ...change }));

  const items = tab === "Topics" ? parseTopics(topics) : [...files, ...parseScripts(pasted)];
  const shape = SHAPES[options.shape];
  const code = LANGUAGES[options.language];
  const myVoices = voices.filter((v) => v.locale.split("-")[0] === code);

  const readFiles = async (list) => {
    const read = await Promise.all([...list].map(async (f) => ({ title: titleFromFile(f.name), script: (await f.text()).trim() })));
    setFiles((old) => [...old, ...read.filter((r) => r.script)]);
  };

  const queue = () =>
    run("Adding to the queue…", async () => {
      const review = [options.reviewScript && "script", options.reviewPictures && "pictures"].filter(Boolean);
      await api("/queue/batch", {
        method: "POST",
        body: {
          items,
          options: {
            kind: shape.kind, formats: shape.formats, seconds: Number(options.seconds), language: options.language,
            tone: options.tone.toLowerCase(), notes: options.notes, voice: options.voice || null, template: options.template || null,
            image_style: options.image_style, captions: options.captions, music: options.music.trim(), review,
            export_folder: options.export_folder || null, instructions: instructions ?? "",
          },
        },
      });
      if (tab === "Topics") setTopics("");
      else {
        setPasted("");
        setFiles([]);
      }
      onQueued();
    });

  return (
    <Card title="New batch" subtitle="Everything below is used for every video in this batch. The app makes them one after another, even overnight.">
      <Tabs tabs={["Topics", "My scripts"]} value={tab} onChange={setTab} />
      {tab === "Topics" ? (
        <div className="mt-4">
          <textarea value={topics} onChange={(e) => setTopics(e.target.value)} rows={6} placeholder={"One topic per line, e.g.\nWhy Romans ate mice\nThe last lighthouse keeper\nHow salt built empires"} aria-label="Topics" className={`${input} w-full`} />
          <p className="mt-1 text-xs text-slate-500">
            The AI writes each script.{" "}
            {writers.length === 0 && <span className="text-amber-300">Add a free Groq or Gemini key on the <a href={href("/settings")} className="underline">Settings page</a> first.</span>}
          </p>
        </div>
      ) : (
        <div className="mt-4">
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" onClick={() => fileInput.current.click()}>Add script files (.txt)…</Button>
            <input ref={fileInput} type="file" multiple accept=".txt,.md,text/plain" hidden onChange={(e) => { readFiles(e.target.files); e.target.value = ""; }} />
            <span className="text-xs text-slate-500">Each file is one video; the file name is its title.</span>
          </div>
          {files.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {files.map((f, i) => (
                <span key={`${f.title}-${i}`} className="inline-flex items-center gap-1 rounded-full bg-slate-800 px-2.5 py-1 text-xs">
                  {f.title || "script"}
                  <button type="button" aria-label="Remove" onClick={() => setFiles((all) => all.filter((_, n) => n !== i))} className="text-slate-500 hover:text-red-400">✕</button>
                </span>
              ))}
            </div>
          )}
          <textarea value={pasted} onChange={(e) => setPasted(e.target.value)} rows={6} placeholder={"…or paste scripts here. Paragraphs become scenes; put a line with --- between videos."} aria-label="Scripts" className={`${input} mt-3 w-full`} />
        </div>
      )}

      <div className="mt-5 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Field label="Shape">
          <select value={options.shape} onChange={(e) => set({ shape: e.target.value })} className={`${input} w-full`}>
            {Object.entries(SHAPES).map(([id, s]) => <option key={id} value={id}>{s.label}</option>)}
          </select>
        </Field>
        <Field label="Length" hint={tab === "Topics" ? "About how long the AI writes it" : "(scripts keep their own length)"}>
          <select value={options.seconds} disabled={tab !== "Topics"} onChange={(e) => set({ seconds: e.target.value })} className={`${input} w-full disabled:opacity-40`}>
            {LENGTHS.map(([s, label]) => <option key={s} value={s}>{label}</option>)}
          </select>
        </Field>
        <Field label="Language">
          <select value={options.language} onChange={(e) => set({ language: e.target.value, voice: "" })} className={`${input} w-full`}>
            {Object.keys(LANGUAGES).map((l) => <option key={l}>{l}</option>)}
          </select>
        </Field>
        <Field label="Tone">
          <select value={options.tone} onChange={(e) => set({ tone: e.target.value })} className={`${input} w-full`}>
            {TONES.map((t) => <option key={t}>{t}</option>)}
          </select>
        </Field>
        <Field label="Voice">
          <select value={options.voice} onChange={(e) => set({ voice: e.target.value })} className={`${input} w-full`}>
            <option value="">Auto (best for the language)</option>
            {myVoices.map((v) => <option key={v.id} value={v.id}>{v.name} · {v.gender} · {v.locale}</option>)}
          </select>
        </Field>
        <Field label="Theme (transitions, motion, colour, captions)">
          <select value={options.template ?? ""} onChange={(e) => set({ template: e.target.value })} className={`${input} w-full`}>
            <option value="">No theme (plain cuts)</option>
            {templates.map((t) => <option key={t.name} value={t.name}>{t.name}</option>)}
          </select>
        </Field>
        <Field label="Art style for the pictures" hint="Same look in every video">
          <input value={options.image_style} onChange={(e) => set({ image_style: e.target.value })} placeholder="Warm oil painting, candle light" className={`${input} w-full`} />
        </Field>
        <Field label="Background music" hint="Search words; empty = no music">
          <input value={options.music} onChange={(e) => set({ music: e.target.value })} placeholder="calm piano" className={`${input} w-full`} />
        </Field>
      </div>

      <label className="mt-4 block text-xs text-slate-400">
        Instructions for every video in this batch
        <textarea value={instructions ?? ""} onChange={(e) => setInstructions(e.target.value)} rows={4} maxLength={4000} aria-label="Instructions for every video" placeholder={"The AI follows these for the script, the picture prompts and the pictures, e.g.\nSame hero (40, grey beard, red cloak) in every picture. Ancient Rome, oil painting. Calm, serious narration. Never show blood."} className={`${input} mt-1 w-full`} />
        <span className="mt-0.5 block text-[11px] text-slate-500">Starts as your <a href={href("/settings")} className="underline">house rules</a>. Safe-content rules (no nudity, gore or vulgar content) are always on.</span>
      </label>

      <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-2 text-sm text-slate-300">
        <label className="flex items-center gap-2"><input type="checkbox" checked={options.captions} onChange={(e) => set({ captions: e.target.checked })} /> Captions</label>
        <span className="text-xs uppercase tracking-wider text-slate-500">Pause for my OK after:</span>
        <label className="flex items-center gap-2"><input type="checkbox" checked={options.reviewScript} onChange={(e) => set({ reviewScript: e.target.checked })} /> the script</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={options.reviewPictures} onChange={(e) => set({ reviewPictures: e.target.checked })} /> the pictures</label>
      </div>

      {whisk?.enabled && (
        <div className="mt-4">
          <Notice tone={whisk.connected ? "info" : "warn"}>
            Pictures will be made by <b>Google Whisk</b> through the extension, one at a time.{" "}
            {whisk.connected ? "It's connected." : <>It is <b>not connected</b> right now: open the Whisk tab (see <a href={href("/settings")} className="underline">Settings</a>).</>}
          </Notice>
        </div>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-2 text-sm">
        <Button size="sm" onClick={() => setPicking(true)}>Save videos in…</Button>
        <span className="text-slate-400">{options.export_folder || "each project's own renders folder"}</span>
        {options.export_folder && <button type="button" onClick={() => set({ export_folder: "" })} className="text-xs text-slate-500 hover:text-red-400">✕ reset</button>}
      </div>
      {picking && <FolderPicker start={options.export_folder} onClose={() => setPicking(false)} onPick={(path) => { set({ export_folder: path }); setPicking(false); }} />}

      {error && <div className="mt-4"><Notice tone="error">{error}</Notice></div>}
      <div className="mt-5 flex items-center gap-3">
        <Button variant="primary" disabled={!items.length || !!busy} onClick={queue}>
          ＋ Add {items.length || ""} video{items.length === 1 ? "" : "s"} to the queue
        </Button>
        {busy && <span className="text-sm text-slate-400">{busy}</span>}
      </div>
    </Card>
  );
}

function JobRow({ job, onAction }) {
  const [tone, label] = STATE[job.state] ?? STATE.queued;
  const outputs = job.outputs ?? [];
  const research = researchNote(job);
  const open = job.step === "pictures" && job.state === "waiting" ? `/image-studio/${job.slug}` : `/projects/${job.slug}/voice`;
  return (
    <div className="rounded-xl border border-slate-800 bg-slate-950/40 p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="truncate font-semibold" title={job.title}>{job.title}</div>
          <div className="mt-0.5 text-xs text-slate-500">
            {job.kind === "script" ? "Your script" : "AI script"} · {job.options.formats.join(" + ")}
            {job.options.review.length > 0 && ` · asks after ${job.options.review.join(" & ")}`}
          </div>
        </div>
        <Badge tone={tone}>{label}</Badge>
      </div>

      <p className="mt-2 text-xs text-slate-500" data-testid="research-note">
        Research brief sent: <span className={research.sent ? "text-emerald-300" : "text-slate-400"}>{research.sent ? "Yes" : "No"}</span>
        {research.sent && <> · Brief ID <span className="font-mono">{research.id}</span> · {research.characters.toLocaleString()} characters</>}
      </p>

      <div className="mt-3 flex flex-wrap gap-1.5">
        {job.steps.map((s) => (
          <span key={s.id} className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${STEP_STYLE[s.status]}`}>
            {s.status === "done" ? "✓ " : ""}{s.label}
          </span>
        ))}
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-slate-800" role="progressbar" aria-valuenow={Math.round(job.progress * 100)}>
        <div className={`h-full rounded-full ${job.state === "error" ? "bg-red-500" : job.state === "done" ? "bg-emerald-500" : "bg-sky-500"} transition-all`} style={{ width: `${Math.round(job.progress * 100)}%` }} />
      </div>
      {job.detail && <p className="mt-1.5 text-xs text-sky-300">{job.detail}</p>}
      {job.error && job.state !== "cancelled" && <p className="mt-2 text-sm text-red-300">{job.error}</p>}
      {job.warnings.map((w) => <p key={w} className="mt-1 text-xs text-amber-300">⚠ {w}</p>)}
      {job.state === "done" && outputs.length > 0 && (
        <p className="mt-2 break-all text-xs text-emerald-300">✓ Saved: {outputs.join(" · ")}</p>
      )}

      <div className="mt-3 flex flex-wrap gap-2">
        {job.state === "waiting" && (
          <>
            <a href={href(open)} className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs hover:border-slate-500">
              {job.step === "pictures" ? "▣ Look at the pictures" : "Read & edit the script"}
            </a>
            <Button size="sm" variant="primary" onClick={() => onAction(job, "approve")}>✓ Looks good, continue</Button>
          </>
        )}
        {(job.state === "running" || job.state === "queued" || job.state === "waiting") && <Button size="sm" onClick={() => onAction(job, "cancel")}>⏹ Stop</Button>}
        {(job.state === "error" || job.state === "cancelled") && <Button size="sm" variant="primary" onClick={() => onAction(job, "retry")}>↻ Try again from here</Button>}
        {job.slug && job.state !== "waiting" && <a href={href(`/projects/${job.slug}/voice`)} className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs hover:border-slate-500">Open the project</a>}
        {job.state === "done" && job.slug && <a href={href(`/publishing/${job.slug}`)} className="rounded-lg border border-white/10 px-3 py-1.5 text-xs hover:border-white/20">Publish</a>}
        {job.state === "done" && outputs[0] && job.slug && <Button size="sm" onClick={() => onAction(job, "reveal")}>Show the video</Button>}
        {job.state !== "running" && <Button size="sm" className="ml-auto" onClick={() => onAction(job, "remove")}>Remove</Button>}
      </div>
    </div>
  );
}

export default function Autopilot() {
  const [options, setOptions] = useState(loadSaved);
  const [queue, setQueue] = useState({ jobs: [], writers: [] });
  const [templates, setTemplates] = useState([]);
  const [voices, setVoices] = useState([]);
  const [error, setError] = useState("");

  useEffect(() => localStorage.setItem(SAVED, JSON.stringify(options)), [options]);
  useEffect(() => {
    api("/render-options")
      .then((o) => {
        setTemplates(o.templates);
        // a theme makes the videos lively: the first one until you pick another (or none)
        setOptions((now) => (now.template === null && o.templates[0] ? { ...now, template: o.templates[0].name } : now));
      })
      .catch(() => {});
    api("/voices").then(setVoices).catch(() => {});
  }, []);

  const refresh = useCallback(() => api("/queue").then((q) => { setQueue(q); setError(""); }).catch((err) => setError(err.message)), []);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 2000);
    return () => clearInterval(timer);
  }, [refresh]);

  const act = async (job, what) => {
    setError("");
    try {
      if (what === "remove") setQueue(await api(`/queue/${job.id}`, { method: "DELETE" }));
      else if (what === "reveal") await api(`/projects/${job.slug}/reveal`, { method: "POST", body: { path: job.outputs[0] } });
      else await api(`/queue/${job.id}/${what}`, { method: "POST" });
      if (what !== "remove" && what !== "reveal") refresh();
    } catch (err) {
      setError(err.message);
    }
  };

  const { jobs } = queue;
  const count = (state) => jobs.filter((j) => j.state === state).length;
  const finished = count("done") + count("cancelled");
  return (
    <div>
      <PageHeader eyebrow="AI tools" title="Batch & Autopilot" subtitle="Line up many videos and let the app make them: script, voice, pictures, captions, music and the finished video. Leave it running overnight." />
      <div className="grid gap-6">
        <NewBatch options={options} setOptions={setOptions} templates={templates} voices={voices} writers={queue.writers} onQueued={refresh} />
        <Card
          title={`The queue (${jobs.length})`}
          subtitle={jobs.length ? `${count("running")} running · ${count("queued")} waiting · ${count("waiting")} need your OK · ${count("done")} done${count("error") ? ` · ${count("error")} with a problem` : ""}` : "Nothing queued yet."}
          actions={finished > 0 && <Button size="sm" onClick={async () => setQueue(await api("/queue/clear-finished", { method: "POST" }))}>Clear finished ({finished})</Button>}
        >
          {error && <div className="mb-3"><Notice tone="error">{error}</Notice></div>}
          <div className="grid gap-3">
            {jobs.map((job) => <JobRow key={job.id} job={job} onAction={act} />)}
          </div>
          {jobs.length > 0 && <p className="mt-3 text-xs text-slate-500">Keep the app (the black start.bat window) open while videos are being made. If it closes, start it again: unfinished videos carry on where they stopped. Free picture services are slow (about 45 seconds a picture), so a long video can take a while.</p>}
        </Card>
      </div>
    </div>
  );
}
