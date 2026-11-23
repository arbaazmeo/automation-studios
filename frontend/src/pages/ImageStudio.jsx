import { Copy } from "lucide-react";
// Image Studio (Whisk-style): pick characters, a setting and an art style from your
// library, then draw every scene in that one look. Pick the best candidate per scene.
import { useCallback, useEffect, useState } from "react";

import { api, formatTime, upload } from "../api.js";
import InstructionsBox from "../components/InstructionsBox.jsx";
import { Badge, Button, Card, Modal, Notice, PageHeader, input, useTask } from "../components/ui.jsx";
import { go, href } from "../router.js";
import { parsePromptCount, sortPictures } from "./pictureOrder.js";

const KINDS = {
  subject: { label: "Characters", one: "character", hint: "A person, animal or mascot that appears in many scenes", max: 3 },
  scene: { label: "Setting", one: "setting", hint: "The place most scenes happen in", max: 1 },
  style: { label: "Art style", one: "style", hint: "The look: oil painting, 3D cartoon, anime, photo…", max: 1 },
};
const fileUrl = (slug, path) => `/api/projects/${slug}/files/${path}`;
const refUrl = (ref) => `/api/library/files/${ref.file}`;

// Copy to the clipboard (with an old-style fallback when the browser refuses)
export async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const box = document.createElement("textarea");
    box.value = text;
    document.body.appendChild(box);
    box.select();
    const ok = document.execCommand?.("copy");
    box.remove();
    return Boolean(ok);
  }
}

function ImportDialog({ slug, files: picked, scenes, onClose, onDone }) {
  const [files, setFiles] = useState(() => sortPictures(picked));
  const [first, setFirst] = useState(() => Math.max(0, scenes.findIndex((s) => !s.media)));
  const [urls, setUrls] = useState([]);
  const { busy, error, run } = useTask();
  useEffect(() => {
    const made = files.map((f) => URL.createObjectURL(f));
    setUrls(made);
    return () => made.forEach((u) => URL.revokeObjectURL(u));
  }, [files]);
  const move = (i, by) =>
    setFiles((list) => {
      const next = [...list];
      [next[i], next[i + by]] = [next[i + by], next[i]];
      return next;
    });
  const room = scenes.length - first;
  const send = () =>
    run("Putting the pictures on the scenes…", async () => {
      await upload(`/projects/${slug}/image-studio/import`, files, { first });
      onDone();
    });
  return (
    <Modal title="Put pictures on the scenes" subtitle="In the order of the voiceover. Use the arrows to fix the order." onClose={onClose} wide>
      <label className="mb-3 block text-sm text-slate-300">
        Start at{" "}
        <select value={first} onChange={(e) => setFirst(Number(e.target.value))} className={`${input} ml-1`}>
          {scenes.map((s) => (
            <option key={s.index} value={s.index}>
              Scene {s.index + 1}
              {s.media ? "" : " (no picture yet)"}
            </option>
          ))}
        </select>
      </label>
      <div className="grid max-h-[55vh] grid-cols-2 gap-3 overflow-y-auto sm:grid-cols-4">
        {files.map((f, i) => {
          const scene = scenes[first + i];
          return (
            <div key={`${f.name}-${f.lastModified}-${i}`} className={`overflow-hidden rounded-xl border ${scene ? "border-slate-700" : "border-red-500/60"} bg-slate-900`}>
              <img src={urls[i]} alt={f.name} className="aspect-video w-full bg-black object-contain" />
              <div className="p-2 text-xs">
                <div className="font-semibold text-cyan-300">{scene ? `→ Scene ${scene.index + 1} · ${formatTime(scene.start)}` : "No scene left"}</div>
                {scene && <p className="mt-0.5 line-clamp-2 text-slate-400">“{scene.text}”</p>}
                <div className="mt-1 truncate text-slate-500" title={f.name}>{f.name}</div>
                <div className="mt-1 flex gap-1">
                  <Button size="sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Earlier">←</Button>
                  <Button size="sm" disabled={i === files.length - 1} onClick={() => move(i, 1)} aria-label="Later">→</Button>
                  <Button size="sm" className="ml-auto" onClick={() => setFiles((list) => list.filter((_, n) => n !== i))} aria-label="Leave out">✕</Button>
                </div>
              </div>
            </div>
          );
        })}
      </div>
      {files.length > room && <p className="mt-3 text-sm text-amber-300">{files.length} pictures but only {room} scenes from scene {first + 1} on: leave some out (✕) or start earlier.</p>}
      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
      <div className="mt-4 flex items-center justify-end gap-2">
        {busy && <span className="mr-auto text-sm text-slate-400">{busy}</span>}
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" disabled={!files.length || files.length > room || Boolean(busy)} onClick={send}>
          Put {files.length} picture{files.length === 1 ? "" : "s"} on scenes {first + 1}–{first + files.length}
        </Button>
      </div>
    </Modal>
  );
}

function RefPicker({ kind, refs, chosen, onPick, onClose, onUploaded }) {
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const { busy, error, run } = useTask();
  const mine = refs.filter((r) => r.kind === kind);
  const add = (file) =>
    run("Saving…", async () => {
      const ref = await upload("/library/refs", [file], { fieldName: "file", kind, name: name || file.name.replace(/\.[^.]+$/, ""), notes });
      onUploaded(ref);
      onPick(ref.id);
    });
  return (
    <Modal title={`Choose a ${KINDS[kind].one}`} subtitle={KINDS[kind].hint} onClose={onClose} wide>
      <div className="grid grid-cols-3 gap-3 sm:grid-cols-5">
        {mine.map((r) => (
          <button key={r.id} type="button" onClick={() => onPick(r.id)} className={`overflow-hidden rounded-xl text-left ring-2 ${chosen.includes(r.id) ? "ring-cyan-400" : "ring-transparent hover:ring-slate-500"}`}>
            <img src={refUrl(r)} alt={r.name} className="aspect-square w-full object-cover" />
            <div className="truncate bg-slate-900 px-2 py-1 text-xs">{r.name}</div>
          </button>
        ))}
        {mine.length === 0 && <p className="col-span-full text-sm text-slate-500">Nothing saved yet: add a picture below. It stays in your library for every project.</p>}
      </div>
      <div className="mt-5 rounded-xl border border-slate-800 bg-slate-950/50 p-4">
        <h3 className="text-sm font-semibold">Add a new {KINDS[kind].one}</h3>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder="Name (e.g. Marcus)" className={input} />
          <input value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="What matters (e.g. red cloak, grey beard)" className={input} />
        </div>
        <label className="mt-3 inline-flex cursor-pointer items-center gap-2 rounded-lg bg-sky-600 px-4 py-2 text-sm font-semibold text-white hover:bg-sky-500">
          ⬆ Upload a picture
          <input type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={(e) => e.target.files[0] && add(e.target.files[0])} />
        </label>
        {busy && <span className="ml-3 text-sm text-slate-400">{busy}</span>}
        {error && <p className="mt-2 text-sm text-red-400">{error}</p>}
      </div>
    </Modal>
  );
}

function LookCard({ look, refs, setRefs, onChange }) {
  const [picking, setPicking] = useState(null);
  const [styleText, setStyleText] = useState(look.style_text);
  const [told, setTold] = useState(look.instructions ?? "");
  useEffect(() => setStyleText(look.style_text), [look.style_text]);
  useEffect(() => setTold(look.instructions ?? ""), [look.instructions]);
  const byId = Object.fromEntries(refs.map((r) => [r.id, r]));
  const chosen = { subject: look.subjects, scene: look.scene ? [look.scene] : [], style: look.style ? [look.style] : [] };
  const pick = (kind, id) => {
    if (kind === "subject") {
      const has = look.subjects.includes(id);
      onChange({ ...look, subjects: has ? look.subjects.filter((x) => x !== id) : [...look.subjects, id].slice(-3) });
    } else onChange({ ...look, [kind]: look[kind] === id ? null : id });
    if (kind !== "subject") setPicking(null);
  };

  return (
    <Card title="The look" subtitle="Used for every picture of this video, so they all match.">
      {Object.entries(KINDS).map(([kind, k]) => (
        <div key={kind} className="mb-4">
          <div className="mb-1.5 flex items-center justify-between text-xs text-slate-400">
            <span className="font-semibold uppercase tracking-wider">{k.label}</span>
            <span>{k.max > 1 ? `up to ${k.max}` : ""}</span>
          </div>
          <div className="flex flex-wrap gap-2">
            {chosen[kind].map((id) =>
              byId[id] ? (
                <button key={id} type="button" title={`${byId[id].name}: click to remove`} onClick={() => pick(kind, id)} className="group relative h-16 w-16 overflow-hidden rounded-lg ring-1 ring-slate-600">
                  <img src={refUrl(byId[id])} alt={byId[id].name} className="h-full w-full object-cover" />
                  <span className="absolute inset-x-0 bottom-0 truncate bg-black/70 px-1 text-[10px]">{byId[id].name}</span>
                  <span className="absolute inset-0 hidden items-center justify-center bg-black/60 text-lg group-hover:flex">✕</span>
                </button>
              ) : null,
            )}
            {chosen[kind].length < k.max && (
              <button type="button" onClick={() => setPicking(kind)} className="flex h-16 w-16 flex-col items-center justify-center rounded-lg border border-dashed border-slate-600 text-[11px] text-slate-400 hover:border-cyan-400 hover:text-cyan-300">
                <span className="text-lg">＋</span>
                {k.one}
              </button>
            )}
          </div>
        </div>
      ))}
      <label className="block text-xs text-slate-400">
        Style in words
        <textarea value={styleText} rows={3} onChange={(e) => setStyleText(e.target.value)} onBlur={() => styleText !== look.style_text && onChange({ ...look, style_text: styleText })} placeholder="Warm oil painting, soft candle light, rich browns and golds" className={`${input} mt-1 w-full`} />
      </label>
      <label className="mt-4 block text-xs text-slate-400">
        <span className="font-semibold uppercase tracking-wider">Instructions for every picture</span>
        <textarea
          value={told}
          rows={5}
          maxLength={2000}
          onChange={(e) => setTold(e.target.value)}
          onBlur={() => told !== (look.instructions ?? "") && onChange({ ...look, instructions: told })}
          placeholder={"Keep it consistent, e.g.\n• The same boy (10, curly black hair, blue hoodie) in every picture\n• Story goes from morning to night\n• Close-ups for emotional lines, wide shots for places\n• No modern objects"}
          className={`${input} mt-1 w-full`}
        />
        <span className="text-[11px] text-slate-500">Added to every picture (and to the copied prompts). Saved when you click outside the box.</span>
      </label>
      <label className="mt-3 flex items-start gap-2 text-sm text-slate-300">
        <input type="checkbox" checked={look.follow_voice ?? true} onChange={(e) => onChange({ ...look, follow_voice: e.target.checked })} className="mt-1" />
        <span>
          Follow the voiceover
          <span className="block text-[11px] text-slate-500">Each picture is told what the narrator says before, during and after it, so the pictures tell the story in order.</span>
        </span>
      </label>
      {picking && <RefPicker kind={picking} refs={refs} chosen={chosen[picking]} onPick={(id) => pick(picking, id)} onClose={() => setPicking(null)} onUploaded={(ref) => setRefs((all) => [...all, ref])} />}
    </Card>
  );
}

// Prompts made in another chat (ChatGPT, Claude…): paste the list, it goes on the scenes in order
function PromptsBox({ slug, scenes, onApplied }) {
  const [text, setText] = useState("");
  const [first, setFirst] = useState(0);
  const [result, setResult] = useState(null);
  const { busy, error, run } = useTask();
  const count = parsePromptCount(text);
  const apply = () =>
    run("Putting the prompts on the scenes…", async () => {
      const done = await api(`/projects/${slug}/image-studio/prompts`, { method: "PUT", body: { text, first } });
      setResult(done);
      onApplied();
    });
  return (
    <details className="mb-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-3 text-sm" open={scenes.some((s) => !s.image_prompt)}>
      <summary className="cursor-pointer font-semibold">Paste image prompts from another chat (kept in order)</summary>
      <p className="mt-2 text-xs text-slate-400">
        Paste the list your chat AI wrote: <code>1. …</code>, <code>2. …</code> (or <code>Scene 3: …</code>, or one per paragraph). With numbers, prompt 5 goes on scene 5;
        without numbers they go on the scenes in order from the scene you choose.
      </p>
      <textarea value={text} onChange={(e) => { setText(e.target.value); setResult(null); }} rows={7} placeholder={"1. A Roman soldier with a grey beard and red cloak at a feast, warm candle light\n2. The same soldier carrying a clay jar through a dark kitchen\n3. …"} aria-label="Image prompts" className={`${input} mt-2 w-full`} />
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <label className="text-xs text-slate-400">
          First prompt goes on{" "}
          <select value={first} onChange={(e) => setFirst(Number(e.target.value))} className={`${input} ml-1`}>
            {scenes.map((sc) => <option key={sc.index} value={sc.index}>Scene {sc.index + 1}</option>)}
          </select>
          <span className="ml-1 text-slate-500">(when there are no numbers)</span>
        </label>
        <Button variant="primary" size="sm" disabled={!count || Boolean(busy)} onClick={apply}>
          ✓ Put {count || ""} prompt{count === 1 ? "" : "s"} on the scenes
        </Button>
        <span className="text-xs text-slate-500">{count} found · {scenes.length} scenes</span>
        {busy && <span className="text-xs text-slate-400">{busy}</span>}
      </div>
      {result && <p className="mt-2 text-xs text-emerald-300">✓ {result.applied.length} prompts placed (scenes {result.applied.map((i) => i + 1).join(", ")}).</p>}
      {result?.warnings.map((w) => <p key={w} className="mt-1 text-xs text-amber-300">⚠ {w}</p>)}
      {error && <p className="mt-2 text-xs text-red-400">{error}</p>}
    </details>
  );
}

function SceneCard({ slug, scene, aspect, busy, onGenerate, onApprove, onPrompt, onCopy }) {
  const [prompt, setPrompt] = useState(scene.image_prompt);
  const [count, setCount] = useState(1);
  useEffect(() => setPrompt(scene.image_prompt), [scene.image_prompt]);
  const picture = scene.media && /\.(png|jpe?g|webp)$/i.test(scene.media);
  const working = busy === scene.index;
  return (
    <div className="flex flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
      <div className="relative bg-black" style={{ aspectRatio: aspect.replace(":", "/") }}>
        {picture ? <img src={fileUrl(slug, scene.media)} alt="" className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center text-xs text-slate-600">{scene.media ? "video clip" : "No picture yet"}</div>}
        <span className="absolute left-2 top-2 rounded bg-black/60 px-1.5 text-[11px] font-semibold">
          Scene {scene.index + 1} · {formatTime(scene.start)}
        </span>
        {working && (
          <span className="absolute inset-0 flex items-center justify-center bg-black/60 text-sm">
            <span className="mr-2 h-4 w-4 animate-spin rounded-full border-2 border-white/30 border-t-white" /> Drawing…
          </span>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-2 p-3">
        <p className="line-clamp-2 text-xs text-slate-400" title={scene.text}>
          “{scene.text}”
        </p>
        <textarea value={prompt} rows={3} onChange={(e) => setPrompt(e.target.value)} onBlur={() => prompt !== scene.image_prompt && onPrompt(scene.index, prompt)} placeholder="Describe the picture (empty: drawn from the narration)" aria-label={`Scene ${scene.index + 1} picture prompt`} className={`${input} w-full text-xs`} />
        {scene.candidates.length > 0 && (
          <div className="flex gap-1.5 overflow-x-auto pb-1">
            {scene.candidates.map((c) => (
              <button key={c} type="button" title="Use this picture" onClick={() => onApprove(scene.index, c)} className={`shrink-0 overflow-hidden rounded-md ring-2 ${scene.media === c ? "ring-cyan-400" : "ring-transparent hover:ring-slate-400"}`}>
                <img src={fileUrl(slug, c)} alt="" loading="lazy" className="h-12 w-auto" />
              </button>
            ))}
          </div>
        )}
        <div className="mt-auto flex items-center gap-1.5">
          <Button size="sm" variant="primary" disabled={busy !== null} onClick={() => onGenerate(scene.index, count, false)}>
            {scene.candidates.length ? "More" : "Draw"}
          </Button>
          <select value={count} onChange={(e) => setCount(Number(e.target.value))} aria-label="How many" className="rounded-md border border-slate-700 bg-slate-950 px-1 py-1 text-xs">
            {[1, 2, 4].map((n) => (
              <option key={n} value={n}>
                ×{n}
              </option>
            ))}
          </select>
          {picture && (
            <Button size="sm" disabled={busy !== null} title="Redraw this picture in the look" onClick={() => onGenerate(scene.index, 1, true)}>
              Restyle
            </Button>
          )}
          <Button size="sm" className="ml-auto" title="Copy this scene's full prompt (with the look and instructions), e.g. for Google Whisk" onClick={() => onCopy(scene.index)}>
            <Copy className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>
    </div>
  );
}

export default function ImageStudio({ slug }) {
  const [status, setStatus] = useState(null);
  const [projects, setProjects] = useState([]);
  const [data, setData] = useState(null);
  const [refs, setRefs] = useState([]);
  const [busy, setBusy] = useState(null); // scene index being drawn
  const [bulk, setBulk] = useState(null);
  const [importing, setImporting] = useState(null); // files picked for "Import pictures"
  const [note, setNote] = useState("");
  const { error, setError, run, busy: working } = useTask();

  const load = useCallback(() => slug && api(`/projects/${slug}/image-studio`).then(setData).catch((err) => setError(err.message)), [slug, setError]);
  useEffect(() => {
    api("/image-studio/status").then(setStatus).catch(() => {});
    api("/projects").then(setProjects).catch(() => {});
    api("/library/refs").then(setRefs).catch(() => {});
    if (slug) api(`/projects/${slug}/image-studio/bulk`).then(setBulk).catch(() => {});
    load();
  }, [slug, load]);

  const running = bulk?.state === "running";
  useEffect(() => {
    if (!running) return undefined;
    const timer = setInterval(async () => {
      const next = await api(`/projects/${slug}/image-studio/bulk`).catch(() => null);
      if (!next) return;
      setBulk(next);
      load();
    }, 2000);
    return () => clearInterval(timer);
  }, [running, slug, load]);

  const setLook = (look) => run("", async () => setData((d) => ({ ...d, look })) || (await api(`/projects/${slug}/image-studio/look`, { method: "PUT", body: look })));
  const generate = async (index, count, restyle) => {
    setBusy(index);
    setError("");
    try {
      const res = await api(`/projects/${slug}/image-studio/generate`, { method: "POST", body: { index, count, restyle } });
      setData((d) => ({ ...d, scenes: d.scenes.map((s) => (s.index === index ? { ...s, candidates: res.candidates } : s)) }));
      if (!data.scenes[index].media || restyle) await approve(index, res.made[0]);
    } catch (err) {
      setError(`Scene ${index + 1}: ${err.message}`);
    } finally {
      setBusy(null);
    }
  };
  const approve = async (index, path) => {
    await api(`/projects/${slug}/image-studio/approve`, { method: "POST", body: { index, path } });
    setData((d) => ({ ...d, scenes: d.scenes.map((s) => (s.index === index ? { ...s, media: path } : s)) }));
  };
  const savePrompt = (index, prompt) => run("", async () => {
    await api(`/projects/${slug}/image-studio/prompt`, { method: "PUT", body: { index, prompt } });
    setData((d) => ({ ...d, scenes: d.scenes.map((s) => (s.index === index ? { ...s, image_prompt: prompt } : s)) }));
  });
  const flash = (text) => {
    setNote(text);
    setTimeout(() => setNote((now) => (now === text ? "" : now)), 4000);
  };
  const sheet = () => api(`/projects/${slug}/image-studio/prompts`);
  const copyAll = () => run("", async () => flash((await copyText((await sheet()).text)) ? "✓ All prompts copied, in voiceover order" : "Couldn't copy: use ⬇ .txt instead"));
  const copyOne = (index) => run("", async () => flash((await copyText((await sheet()).prompts[index])) ? `✓ Scene ${index + 1}'s prompt copied` : "Couldn't copy"));
  const downloadSheet = () =>
    run("", async () => {
      const blob = new Blob([(await sheet()).text], { type: "text/plain" });
      const link = Object.assign(document.createElement("a"), { href: URL.createObjectURL(blob), download: `${slug}-prompts.txt` });
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    });
  const matchPrompts = () =>
    window.confirm("Let the AI writer rewrite every scene's picture prompt so the pictures follow the voiceover in order and keep the same characters, places and style (your instructions included)?") &&
    run("Writing the picture prompts…", async () => {
      const res = await api(`/projects/${slug}/image-studio/match-prompts`, { method: "POST" });
      setData((d) => ({ ...d, scenes: d.scenes.map((s, i) => ({ ...s, image_prompt: res.prompts[i] ?? s.image_prompt })) }));
      flash(`✓ Prompts rewritten by ${res.provider}`);
    });
  const makeAll = (onlyMissing) => run("", async () => setBulk(await api(`/projects/${slug}/image-studio/bulk`, { method: "POST", body: { only_missing: onlyMissing } })));

  const missing = data ? data.scenes.filter((s) => !s.media).length : 0;
  return (
    <div>
      <PageHeader
        eyebrow="AI tools"
        title="Image Studio"
        subtitle="A picture for every scene, all in one look: your characters, your setting, your art style."
        actions={status && <>{status.free_only && <Badge tone="green">Free mode</Badge>}{status.services.map((s, i) => <Badge key={s} tone={i ? "sky" : "green"}>{i ? `${s} backup` : `${s} ✓`}</Badge>)}</>}
      />
      {status && status.services[0] === "Whisk" && (
        <div className="mb-6">
          <Notice tone="info">
            Pictures are made by <b>Google Whisk</b> through the browser extension, one at a time, in your own Whisk. Keep the Whisk tab open.{" "}
            <a href={href("/settings")} className="underline">Settings</a> shows if it's connected.
          </Notice>
        </div>
      )}
      {status && status.services[0] === "Pollinations" && (
        <div className="mb-6">
          <Notice tone="info">
            {status.seconds_per_picture ? (
              <>
                Drawing with <b>Pollinations</b> for free: it allows <b>one picture every {Math.round(status.seconds_per_picture)} seconds</b>, so the app waits
                its turn (13 scenes ≈ 10 minutes; leave it running). For faster free pictures add a free <b>Cloudflare</b> token, or a free{" "}
                <b>Pollinations key</b> (enter.pollinations.ai), on the{" "}
              </>
            ) : (
              <>Drawing with <b>Pollinations</b>. For faster free pictures add a free <b>Cloudflare</b> token on the </>
            )}
            <a href={href("/settings")} className="underline">
              Settings page
            </a>
            .
          </Notice>
        </div>
      )}
      <div className="mb-6 flex flex-wrap items-center gap-3">
        <label className="text-sm text-slate-400">
          Project{" "}
          <select value={slug ?? ""} onChange={(e) => go(e.target.value ? `/image-studio/${e.target.value}` : "/image-studio")} className={`${input} ml-2`}>
            <option value="">Choose a project…</option>
            {projects.map((p) => (
              <option key={p.slug} value={p.slug}>
                {p.title} ({p.scenes.length} scenes)
              </option>
            ))}
          </select>
        </label>
        {slug && (
          <a href={href(`/projects/${slug}/media`)} className="text-sm text-sky-400 hover:underline">
            Open the project →
          </a>
        )}
      </div>
      {!slug && <p className="text-slate-500">Pick a project. Scenes written by the AI Script Writer already have picture prompts.</p>}
      {error && (
        <div className="mb-4">
          <Notice tone="error">{error}</Notice>
        </div>
      )}
      {data && (
        <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
          <div className="space-y-6">
            <InstructionsBox slug={slug} compact />
            <LookCard look={data.look} refs={refs} setRefs={setRefs} onChange={setLook} />
          </div>
          <div className="min-w-0">
            <PromptsBox slug={slug} scenes={data.scenes} onApplied={load} />
            <div className="mb-4 flex flex-wrap items-center gap-2 rounded-2xl border border-slate-800 bg-slate-900/60 p-3">
              {running ? (
                <>
                  <div className="h-2 w-48 overflow-hidden rounded-full bg-slate-800">
                    <div className="h-full bg-cyan-500 transition-all" style={{ width: `${bulk.total ? (100 * bulk.done) / bulk.total : 0}%` }} />
                  </div>
                  <span className="text-sm text-slate-300">
                    Drawing {bulk.done} / {bulk.total}…
                  </span>
                  <Button size="sm" onClick={() => api(`/projects/${slug}/image-studio/bulk/cancel`, { method: "POST" }).then(setBulk)}>
                    ⏹ Stop
                  </Button>
                </>
              ) : (
                <>
                  <Button variant="primary" disabled={!status?.ready || missing === 0 || busy !== null} onClick={() => makeAll(true)}>
                    Draw all missing ({missing})
                  </Button>
                  <Button disabled={!status?.ready || busy !== null} onClick={() => window.confirm("Draw a new picture for every scene? (Old ones stay as candidates.)") && makeAll(false)}>
                    ↻ Redraw every scene
                  </Button>
                </>
              )}
              <a href={`/api/projects/${slug}/image-studio/zip`} className="ml-auto rounded-lg border border-slate-700 px-3 py-1.5 text-sm hover:border-slate-500">
                ⬇ Download ZIP
              </a>
              <div className="flex w-full flex-wrap items-center gap-2 border-t border-slate-800 pt-2">
                <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Make them elsewhere (Whisk…)</span>
                <Button size="sm" disabled={running || Boolean(working)} title="Rewrite every picture prompt to follow the voiceover, with the same characters and style" onClick={matchPrompts}>
                  Match prompts to the voice
                </Button>
                <Button size="sm" onClick={copyAll} title="Every scene's prompt, in voiceover order, with the look and instructions">
                  Copy all prompts
                </Button>
                <Button size="sm" onClick={downloadSheet}>⬇ .txt</Button>
                <label className="inline-flex cursor-pointer items-center rounded-lg bg-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-sky-500">
                  Import pictures
                  <input type="file" multiple accept="image/png,image/jpeg,image/webp" className="hidden" onChange={(e) => { if (e.target.files.length) setImporting([...e.target.files]); e.target.value = ""; }} />
                </label>
                {working && <span className="text-xs text-slate-400">{working}</span>}
                {note && <span className="text-xs text-emerald-300">{note}</span>}
              </div>
              <span className="w-full text-xs text-slate-500">
                Shape: {data.aspect} · click a small picture under a scene to use it instead.
                {bulk?.state === "done" && bulk.failed.length === 0 && " ✓ All drawn."}
                {bulk?.failed?.length > 0 && <span className="text-amber-300"> {bulk.failed.length} failed: {bulk.failed.join(" · ")}</span>}
              </span>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {data.scenes.map((s) => (
                <SceneCard key={s.index} slug={slug} scene={s} aspect={data.aspect} busy={busy} onGenerate={generate} onApprove={(i, p) => run("", () => approve(i, p))} onPrompt={savePrompt} onCopy={copyOne} />
              ))}
            </div>
          </div>
        </div>
      )}
      {importing && data && (
        <ImportDialog
          slug={slug}
          files={importing}
          scenes={data.scenes}
          onClose={() => setImporting(null)}
          onDone={() => {
            setImporting(null);
            load();
            flash("✓ Pictures put on the scenes");
          }}
        />
      )}
    </div>
  );
}
