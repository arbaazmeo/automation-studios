// Image Studio (Whisk-style): pick characters, a setting and an art style from your
// library, then draw every scene in that one look. Pick the best candidate per scene.
import { useCallback, useEffect, useState } from "react";

import { api, formatTime, upload } from "../api.js";
import { Badge, Button, Card, Modal, Notice, PageHeader, input, useTask } from "../components/ui.jsx";
import { go, href } from "../router.js";

const KINDS = {
  subject: { label: "Characters", one: "character", hint: "A person, animal or mascot that appears in many scenes", max: 3 },
  scene: { label: "Setting", one: "setting", hint: "The place most scenes happen in", max: 1 },
  style: { label: "Art style", one: "style", hint: "The look: oil painting, 3D cartoon, anime, photo…", max: 1 },
};
const fileUrl = (slug, path) => `/api/projects/${slug}/files/${path}`;
const refUrl = (ref) => `/api/library/files/${ref.file}`;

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
  useEffect(() => setStyleText(look.style_text), [look.style_text]);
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
      {picking && <RefPicker kind={picking} refs={refs} chosen={chosen[picking]} onPick={(id) => pick(picking, id)} onClose={() => setPicking(null)} onUploaded={(ref) => setRefs((all) => [...all, ref])} />}
    </Card>
  );
}

function SceneCard({ slug, scene, aspect, busy, onGenerate, onApprove, onPrompt }) {
  const [prompt, setPrompt] = useState(scene.image_prompt);
  const [count, setCount] = useState(1);
  useEffect(() => setPrompt(scene.image_prompt), [scene.image_prompt]);
  const picture = scene.media && /\.(png|jpe?g|webp)$/i.test(scene.media);
  const working = busy === scene.index;
  return (
    <div className="flex flex-col overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
      <div className="relative bg-black" style={{ aspectRatio: aspect.replace(":", "/") }}>
        {picture ? <img src={fileUrl(slug, scene.media)} alt="" className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center text-xs text-slate-600">{scene.media ? "🎞 video clip" : "No picture yet"}</div>}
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
            ✨ {scene.candidates.length ? "More" : "Draw"}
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
              🎨 Restyle
            </Button>
          )}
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
  const { error, setError, run } = useTask();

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
  const makeAll = (onlyMissing) => run("", async () => setBulk(await api(`/projects/${slug}/image-studio/bulk`, { method: "POST", body: { only_missing: onlyMissing } })));

  const missing = data ? data.scenes.filter((s) => !s.media).length : 0;
  return (
    <div>
      <PageHeader
        eyebrow="AI tools"
        title="▣ Image Studio"
        subtitle="A picture for every scene, all in one look: your characters, your setting, your art style."
        actions={status && <>{status.free_only && <Badge tone="green">💸 Free mode</Badge>}{status.services.map((s, i) => <Badge key={s} tone={i ? "sky" : "green"}>{i ? `${s} backup` : `${s} ✓`}</Badge>)}</>}
      />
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
          <div>
            <LookCard look={data.look} refs={refs} setRefs={setRefs} onChange={setLook} />
          </div>
          <div className="min-w-0">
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
                    ✨ Draw all missing ({missing})
                  </Button>
                  <Button disabled={!status?.ready || busy !== null} onClick={() => window.confirm("Draw a new picture for every scene? (Old ones stay as candidates.)") && makeAll(false)}>
                    ↻ Redraw every scene
                  </Button>
                </>
              )}
              <a href={`/api/projects/${slug}/image-studio/zip`} className="ml-auto rounded-lg border border-slate-700 px-3 py-1.5 text-sm hover:border-slate-500">
                ⬇ Download ZIP
              </a>
              <span className="w-full text-xs text-slate-500">
                Shape: {data.aspect} · click a small picture under a scene to use it instead.
                {bulk?.state === "done" && bulk.failed.length === 0 && " ✓ All drawn."}
                {bulk?.failed?.length > 0 && <span className="text-amber-300"> {bulk.failed.length} failed: {bulk.failed.join(" · ")}</span>}
              </span>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {data.scenes.map((s) => (
                <SceneCard key={s.index} slug={slug} scene={s} aspect={data.aspect} busy={busy} onGenerate={generate} onApprove={(i, p) => run("", () => approve(i, p))} onPrompt={savePrompt} />
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
