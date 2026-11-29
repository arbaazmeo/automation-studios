import { Trash2 } from "lucide-react";
// AI Script Writer: a topic (or an idea from "Topic ideas") becomes a script in timed
// scenes, with picture prompts, title, description, tags and a viral score. Edit it,
// rescore it, then turn it into a video project in one click.
import { useEffect, useState } from "react";

import { api } from "../api.js";
import BriefBanner from "../components/BriefBanner.jsx";
import { Badge, Button, Card, Chip, Notice, PageHeader, Tabs, input, useTask } from "../components/ui.jsx";
import { go, href } from "../router.js";

const SAVED = "studio.scriptWriter";
const TONES = ["Engaging", "Dramatic", "Mysterious", "Funny", "Calm", "Educational", "Inspiring", "Dark"];
const LANGUAGES = ["English", "Urdu", "Hindi", "Arabic", "Spanish", "Portuguese", "French", "German", "Turkish", "Indonesian", "Bengali", "Japanese"];
const LENGTHS = [[30, "30 s"], [60, "1 min"], [90, "1.5 min"], [180, "3 min"], [480, "8 min"], [900, "15 min"]];
const WPS = 2.5; // spoken words per second (same as the server)

const load = () => {
  try {
    return JSON.parse(localStorage.getItem(SAVED) || "{}");
  } catch {
    return {};
  }
};
const duration = (s) => (s < 60 ? `${Math.round(s)} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60) ? `${Math.round(s % 60)} s` : ""}`);
const scoreColor = (n) => (n >= 75 ? "text-emerald-300" : n >= 55 ? "text-amber-300" : "text-red-300");

function ScoreCard({ score, onRescore, busy }) {
  return (
    <Card title="Viral score" subtitle="From a fixed rubric: hook, curiosity, pacing, clarity, emotion and payoff." actions={<Button size="sm" onClick={onRescore} disabled={!!busy}>↻ Rescore my edits</Button>}>
      <div className="flex items-center gap-5">
        <div className={`flex h-20 w-20 shrink-0 flex-col items-center justify-center rounded-full border-4 border-current ${scoreColor(score.total)}`}>
          <span className="text-2xl font-bold">{score.total}</span>
          <span className="text-[9px] uppercase">/ 100</span>
        </div>
        <p className="text-sm text-slate-300">{score.verdict}</p>
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        {score.breakdown.map((item) => (
          <div key={item.name} title={item.note}>
            <div className="flex justify-between text-xs text-slate-400">
              <span>{item.name}</span>
              <span>{item.score}/10</span>
            </div>
            <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-slate-800">
              <div className={`h-full rounded-full ${item.score >= 8 ? "bg-emerald-400" : item.score >= 6 ? "bg-amber-400" : "bg-red-400"}`} style={{ width: `${item.score * 10}%` }} />
            </div>
            <p className="mt-0.5 text-[11px] text-slate-500">{item.note}</p>
          </div>
        ))}
      </div>
      {score.improvements.length > 0 && (
        <div className="mt-4">
          <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">To score higher</h4>
          <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-300">
            {score.improvements.map((tip) => (
              <li key={tip}>{tip}</li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}

function Draft({ draft, setDraft, format, target, projects, onRescore, busy, run }) {
  const [shapes, setShapes] = useState(format === "short" ? ["9:16"] : ["16:9"]);
  const [into, setInto] = useState(target ?? "");
  const words = draft.scenes.reduce((n, s) => n + s.narration.split(/\s+/).filter(Boolean).length, 0);
  const setScene = (i, changes) => setDraft({ ...draft, scenes: draft.scenes.map((s, j) => (j === i ? { ...s, ...changes } : s)) });

  const create = () =>
    run("Making the project…", async () => {
      const project = await api("/script/to-project", { method: "POST", body: { draft, formats: shapes, slug: into || null } });
      go(`/projects/${project.slug}/voice`);
    });
  const copy = () => navigator.clipboard?.writeText(draft.scenes.map((s) => s.narration).join("\n\n"));

  return (
    <div className="space-y-5">
      <ScoreCard score={draft.score} onRescore={onRescore} busy={busy} />
      <Card title="Script" subtitle={`${draft.scenes.length} scenes · ${words} words · about ${duration(words / WPS)} spoken`} actions={<Button size="sm" onClick={copy}>⧉ Copy text</Button>}>
        <label className="block text-xs text-slate-400">
          Title
          <input value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} className={`${input} mt-1 w-full text-base font-semibold`} />
        </label>
        <ol className="mt-4 space-y-3">
          {draft.scenes.map((s, i) => (
            <li key={i} className="rounded-xl border border-slate-800 bg-slate-950/50 p-3">
              <div className="mb-1.5 flex items-center justify-between text-xs text-slate-500">
                <span className="font-semibold text-slate-300">Scene {i + 1}</span>
                <span className="flex items-center gap-2">
                  <input type="number" min={1} max={60} step={0.5} value={s.seconds} onChange={(e) => setScene(i, { seconds: Number(e.target.value) })} aria-label={`Scene ${i + 1} seconds`} className="w-16 rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-right" />s
                  <button type="button" title="Remove this scene" onClick={() => setDraft({ ...draft, scenes: draft.scenes.filter((_, j) => j !== i) })} disabled={draft.scenes.length === 1} className="rounded px-1 hover:bg-red-500/20 disabled:opacity-30">
                    <Trash2 className="h-4 w-4" />
                  </button>
                </span>
              </div>
              <textarea value={s.narration} rows={2} onChange={(e) => setScene(i, { narration: e.target.value })} aria-label={`Scene ${i + 1} narration`} className={`${input} w-full`} />
              <label className="mt-1.5 block text-[11px] text-slate-500">
                Picture prompt
                <textarea value={s.image_prompt} rows={2} onChange={(e) => setScene(i, { image_prompt: e.target.value })} className={`${input} mt-0.5 w-full text-xs text-slate-300`} />
              </label>
            </li>
          ))}
        </ol>
        <Button size="sm" className="mt-3" onClick={() => setDraft({ ...draft, scenes: [...draft.scenes, { narration: "", image_prompt: "", seconds: 4 }] })}>
          + Add scene
        </Button>
      </Card>
      <Card title="For YouTube" subtitle="Saved with the project for publishing (Phase 15).">
        <label className="block text-xs text-slate-400">
          Description
          <textarea value={draft.description} rows={4} onChange={(e) => setDraft({ ...draft, description: e.target.value })} className={`${input} mt-1 w-full`} />
        </label>
        <label className="mt-3 block text-xs text-slate-400">
          Tags (comma separated)
          <input value={draft.tags.join(", ")} onChange={(e) => setDraft({ ...draft, tags: e.target.value.split(",").map((t) => t.trim()).filter(Boolean) })} className={`${input} mt-1 w-full`} />
        </label>
        <label className="mt-3 block text-xs text-slate-400">
          Thumbnail text (goes on the cover)
          <input value={draft.thumbnail_text} onChange={(e) => setDraft({ ...draft, thumbnail_text: e.target.value })} className={`${input} mt-1 w-full`} />
        </label>
      </Card>
      <Card title="Make the video">
        <div className="flex flex-wrap items-end gap-4">
          <div>
            <div className="text-xs text-slate-400">Shape</div>
            <div className="mt-1 flex gap-1.5">
              {["9:16", "16:9", "1:1"].map((f) => (
                <Chip key={f} active={shapes.includes(f)} onClick={() => setShapes((all) => (all.includes(f) ? (all.length > 1 ? all.filter((x) => x !== f) : all) : [...all, f]))}>
                  {f}
                </Chip>
              ))}
            </div>
          </div>
          <label className="text-xs text-slate-400">
            Into
            <select value={into} onChange={(e) => setInto(e.target.value)} className={`${input} mt-1 block`}>
              <option value="">A new project</option>
              {projects.map((p) => (
                <option key={p.slug} value={p.slug}>
                  {p.title} (replace its script)
                </option>
              ))}
            </select>
          </label>
          <Button variant="primary" onClick={create} disabled={!!busy || !draft.scenes.some((s) => s.narration.trim())} className="ml-auto">
            Create video project
          </Button>
        </div>
        <p className="mt-3 text-xs text-slate-500">Next you'll pick a voice and make the voiceover; each scene keeps its picture prompt for the Image Studio (Phase 12).</p>
      </Card>
    </div>
  );
}

export default function ScriptWriter({ target }) {
  const saved = load();
  const [tab, setTab] = useState("write");
  const [status, setStatus] = useState(null);
  const [form, setForm] = useState({ topic: "", format: "short", seconds: 60, language: "English", tone: "Engaging", audience: "", reference: "", notes: "", ...saved.form });
  const [draft, setDraft] = useState(saved.draft ?? null);
  const [provider, setProvider] = useState(saved.provider ?? "");
  const [ideaForm, setIdeaForm] = useState({ niche: "", count: 8, ...saved.ideaForm });
  const [ideas, setIdeas] = useState(saved.ideas ?? []);
  const [projects, setProjects] = useState([]);
  const { busy, error, run } = useTask();
  const set = (changes) => setForm((f) => ({ ...f, ...changes }));

  useEffect(() => {
    api("/script/status").then(setStatus).catch(() => setStatus({ providers: [] }));
    api("/projects").then(setProjects).catch(() => {});
  }, []);
  useEffect(() => {
    try {
      localStorage.setItem(SAVED, JSON.stringify({ form, draft, provider, ideaForm, ideas }));
    } catch {
      // private window: not remembered
    }
  }, [form, draft, provider, ideaForm, ideas]);

  const write = (topic = form.topic) =>
    run("Writing your script… (usually under a minute)", async () => {
      const res = await api("/script/write", { method: "POST", body: { ...form, topic, tone: form.tone.toLowerCase() } });
      setDraft(res.draft);
      setProvider(res.provider);
    });
  const rescore = () =>
    run("Scoring…", async () => {
      const res = await api("/script/score", { method: "POST", body: { title: draft.title, scenes: draft.scenes.filter((s) => s.narration.trim()), format: form.format } });
      setDraft((d) => ({ ...d, score: res.score }));
    });
  const findIdeas = () =>
    run("Finding ideas…", async () => {
      const res = await api("/script/ideas", { method: "POST", body: { ...ideaForm, language: form.language, format: form.format } });
      setIdeas(res.ideas.ideas);
    });

  const ready = status && status.providers.length > 0;
  return (
    <div>
      <PageHeader
        eyebrow="AI tools"
        title="AI Script Writer"
        subtitle="A topic in, a ready-to-voice script out: timed scenes with picture prompts, title, description, tags and a viral score."
        actions={status && (ready ? status.providers.map((p, i) => <Badge key={p} tone={i ? "sky" : "green"}>{i ? `${p} backup` : `${p} ✓`}</Badge>) : <Badge tone="amber">No AI key yet</Badge>)}
      />
      {status && !ready && (
        <div className="mb-6">
          <Notice tone="warn">
            Add a free <b>Groq</b> key (no card needed) — or Gemini (free tier) or Claude (paid) — on the{" "}
            <a href={href("/settings")} className="underline">
              Settings page
            </a>
            . Never show your keys in screenshots.
          </Notice>
        </div>
      )}
      <BriefBanner form={form} setForm={setForm} setTab={setTab} />
      <Tabs value={tab} onChange={setTab} tabs={[{ id: "write", label: "Write a script" }, { id: "ideas", label: "Topic ideas" }]} />

      {tab === "ideas" && (
        <div className="mt-6 grid gap-6 lg:grid-cols-[360px_1fr]">
          <Card title="Your niche" subtitle="What your channel is about.">
            <textarea value={ideaForm.niche} rows={3} onChange={(e) => setIdeaForm({ ...ideaForm, niche: e.target.value })} placeholder="Weird facts from ancient history" aria-label="Niche" className={`${input} w-full`} />
            <div className="mt-3 flex items-center gap-2 text-xs text-slate-400">
              <Chip active={form.format === "short"} onClick={() => set({ format: "short" })}>Shorts</Chip>
              <Chip active={form.format === "long"} onClick={() => set({ format: "long" })}>Long videos</Chip>
              <span className="ml-auto">{form.language}</span>
            </div>
            <Button variant="primary" className="mt-4 w-full" onClick={findIdeas} disabled={!!busy || !ready || ideaForm.niche.trim().length < 2}>
              Find ideas
            </Button>
          </Card>
          <div className="space-y-3">
            {busy && <Notice>{busy}</Notice>}
            {error && <Notice tone="error">{error}</Notice>}
            {ideas.length === 0 && !busy && <p className="text-sm text-slate-500">Ideas appear here, best first, each with a score out of 100.</p>}
            {ideas.map((idea) => (
              <div key={idea.title} className="flex gap-4 rounded-xl border border-slate-800 bg-slate-900/60 p-4">
                <div className={`w-12 shrink-0 text-center text-xl font-bold ${scoreColor(idea.score)}`}>{idea.score}</div>
                <div className="min-w-0 flex-1">
                  <h3 className="font-semibold">{idea.title}</h3>
                  <p className="mt-0.5 text-sm text-slate-400">{idea.angle}</p>
                  <p className="mt-1 text-sm italic text-slate-300">“{idea.hook}”</p>
                  <p className="mt-1 text-xs text-slate-500">{idea.why}</p>
                </div>
                <Button
                  size="sm"
                  className="self-center"
                  disabled={!!busy}
                  onClick={() => {
                    const topic = `${idea.title}. Angle: ${idea.angle} Hook idea: ${idea.hook}`;
                    set({ topic });
                    setTab("write");
                    write(topic);
                  }}
                >
                  Write this
                </Button>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "write" && (
        <div className="mt-6 grid gap-6 lg:grid-cols-[380px_1fr]">
          <Card title="What's the video about?">
            <textarea value={form.topic} rows={3} onChange={(e) => set({ topic: e.target.value })} placeholder="Why Romans ate dormice as a luxury snack" aria-label="Topic" className={`${input} w-full`} />
            <div className="mt-4 text-xs text-slate-400">Format</div>
            <div className="mt-1 flex gap-1.5">
              <Chip active={form.format === "short"} onClick={() => set({ format: "short", seconds: Math.min(form.seconds, 90) })}>Short / Reel</Chip>
              <Chip active={form.format === "long"} onClick={() => set({ format: "long", seconds: Math.max(form.seconds, 180) })}>Long video</Chip>
            </div>
            <div className="mt-4 flex justify-between text-xs text-slate-400">
              <span>Length</span>
              <span>
                {duration(form.seconds)} · ~{Math.round(form.seconds * WPS)} words
              </span>
            </div>
            <input type="range" min={15} max={900} step={15} value={form.seconds} onChange={(e) => set({ seconds: Number(e.target.value) })} aria-label="Length" className="mt-1 w-full accent-sky-500" />
            <div className="mt-1 flex flex-wrap gap-1">
              {LENGTHS.map(([s, label]) => (
                <Chip key={s} active={form.seconds === s} onClick={() => set({ seconds: s })}>
                  {label}
                </Chip>
              ))}
            </div>
            <label className="mt-4 block text-xs text-slate-400">
              Language
              <input list="script-languages" value={form.language} onChange={(e) => set({ language: e.target.value })} className={`${input} mt-1 w-full`} />
              <datalist id="script-languages">
                {LANGUAGES.map((l) => (
                  <option key={l} value={l} />
                ))}
              </datalist>
            </label>
            <div className="mt-4 text-xs text-slate-400">Tone</div>
            <div className="mt-1 flex flex-wrap gap-1">
              {TONES.map((t) => (
                <Chip key={t} active={form.tone === t} onClick={() => set({ tone: t })}>
                  {t}
                </Chip>
              ))}
            </div>
            <label className="mt-4 block text-xs text-slate-400">
              Audience (optional)
              <input value={form.audience} onChange={(e) => set({ audience: e.target.value })} placeholder="Teens who like history memes" className={`${input} mt-1 w-full`} />
            </label>
            <details className="mt-4" open={!!form.reference}>
              <summary className="cursor-pointer text-xs text-sky-400">Learn from a script or a competitor's transcript</summary>
              <textarea value={form.reference} rows={5} onChange={(e) => set({ reference: e.target.value })} placeholder="Paste a script or transcript you like: its structure and pacing are copied, never its sentences." className={`${input} mt-2 w-full text-xs`} />
            </details>
            <label className="mt-3 block text-xs text-slate-400">
              Anything else? (optional)
              <textarea value={form.notes} rows={2} onChange={(e) => set({ notes: e.target.value })} placeholder="End with a question for the comments" className={`${input} mt-1 w-full`} />
            </label>
            <Button variant="primary" className="mt-5 w-full" onClick={() => write()} disabled={!!busy || !ready || form.topic.trim().length < 3}>
              {draft ? "Write a new version" : "Write the script"}
            </Button>
            {target && <p className="mt-2 text-xs text-slate-500">This script will go into your project “{target}”.</p>}
          </Card>
          <div className="min-w-0 space-y-4">
            {busy && (
              <Notice>
                <span className="mr-2 inline-block h-3 w-3 animate-spin rounded-full border-2 border-sky-300/30 border-t-sky-300 align-middle" />
                {busy}
              </Notice>
            )}
            {error && <Notice tone="error">{error}</Notice>}
            {!draft && !busy && (
              <div className="rounded-2xl border border-dashed border-slate-700 p-10 text-center text-slate-500">
                Your script appears here: scenes with picture prompts, title, description, tags and a viral score.
                <br />
                No topic yet? Try <b>Topic ideas</b>.
              </div>
            )}
            {draft && (
              <>
                {provider && <p className="text-xs text-slate-500">Written by {provider}. Edit anything, then rescore or make the video.</p>}
                <Draft key={target ?? "new"} draft={draft} setDraft={setDraft} format={form.format} target={target} projects={projects} onRescore={rescore} busy={busy} run={run} />
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
