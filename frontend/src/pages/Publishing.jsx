// Publishing: connect your YouTube channel once, then check the title, description and tags
// and upload a finished video (now, or on a schedule). Everything runs from this computer.
import { Check, ClipboardCopy, ExternalLink, Unplug, Upload } from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { api, formatTime, niceSize } from "../api.js";
import { Badge, Button, Card, Notice, PageHeader, input, useTask } from "../components/ui.jsx";
import { go, href } from "../router.js";

const LANGUAGES = [["", "Not set"], ["en", "English"], ["ur", "Urdu"], ["hi", "Hindi"], ["ar", "Arabic"], ["es", "Spanish"], ["pt", "Portuguese"], ["fr", "French"], ["de", "German"], ["tr", "Turkish"], ["id", "Indonesian"], ["bn", "Bengali"], ["ja", "Japanese"]];
const bytes = (text) => new TextEncoder().encode(text).length;
const asTags = (text) => text.split(/[,\n]/).map((t) => t.trim().replace(/^#/, "")).filter(Boolean);
const toUtc = (local) => (local ? new Date(local).toISOString().replace(/\.\d{3}Z$/, "Z") : null);

function Field({ label, hint, children, right }) {
  return (
    <label className="block text-xs text-slate-400">
      <span className="flex items-center justify-between">
        {label}
        {right && <span className="text-slate-500">{right}</span>}
      </span>
      <div className="mt-1 text-sm text-slate-200">{children}</div>
      {hint && <span className="mt-1 block text-[11px] text-slate-500">{hint}</span>}
    </label>
  );
}

function Connection({ status, refresh }) {
  const [id, setId] = useState("");
  const [secret, setSecret] = useState("");
  const [waiting, setWaiting] = useState(false);
  const timer = useRef(null);
  const { busy, error, run } = useTask();
  useEffect(() => () => clearInterval(timer.current), []);
  useEffect(() => {
    if (waiting && status.connected) {
      setWaiting(false);
      clearInterval(timer.current);
    }
  }, [waiting, status.connected]);
  const save = () =>
    run("Saving…", async () => {
      await api("/settings/keys", { method: "PUT", body: { youtube_client_id: id.trim(), youtube_client_secret: secret.trim() } });
      setSecret("");
      await refresh();
    });
  const connect = () =>
    run("", async () => {
      const { url } = await api("/publish/connect", { method: "POST" });
      window.open(url, "_blank", "noopener");
      setWaiting(true);
      timer.current = setInterval(refresh, 2000);
    });
  const disconnect = () => run("", async () => { await api("/publish/disconnect", { method: "POST" }); await refresh(); });

  return (
    <Card
      title="YouTube connection"
      subtitle="The app uploads straight to your own channel. You make a free Google 'OAuth client' once; nothing goes through anyone else."
      actions={status.connected ? <Badge tone="green">● Connected{status.channel ? `: ${status.channel}` : ""}</Badge> : <Badge>Not connected</Badge>}
    >
      {status.problem && <div className="mb-3"><Notice tone="warn">{status.problem}</Notice></div>}
      {status.connected ? (
        <Button size="sm" variant="danger" onClick={disconnect}><Unplug className="h-4 w-4" /> Disconnect</Button>
      ) : status.configured ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="primary" onClick={connect} disabled={waiting}><ExternalLink className="h-4 w-4" /> Connect YouTube</Button>
          {waiting && <span className="text-sm text-slate-400">Finish in the Google tab that opened, then come back here…</span>}
        </div>
      ) : (
        <p className="text-sm text-slate-400">Do the steps below once, then paste the two values here.</p>
      )}
      <details className="mt-4 text-sm text-slate-300" open={!status.configured}>
        <summary className="cursor-pointer text-slate-400">How to get the Google client ID and secret (once, about 10 minutes)</summary>
        <ol className="mt-3 list-decimal space-y-1.5 pl-5">
          <li>Open <a className="text-sky-400 underline" href="https://console.cloud.google.com/projectcreate" target="_blank" rel="noreferrer">console.cloud.google.com</a> and create a project (any name).</li>
          <li>Search “<b>YouTube Data API v3</b>” and press <b>Enable</b>.</li>
          <li>Open <b>APIs &amp; Services → OAuth consent screen</b> (or “Google Auth Platform”), choose <b>External</b>, fill in the app name and your email, and add <b>your own Google email as a Test user</b>.</li>
          <li>Open <b>Credentials → Create credentials → OAuth client ID</b>, type <b>Desktop app</b>, and press Create.</li>
          <li>Copy the <b>Client ID</b> and <b>Client secret</b> into the boxes below.</li>
          <li>Press <b>Connect YouTube</b>. Google warns the app is unverified: choose Advanced → continue (it is your own app).</li>
        </ol>
        <div className="mt-3 rounded-lg border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
          <b>Google says “Access blocked … has not completed the Google verification process” (Error 403: access_denied)?</b> Your Google email isn't on the test list yet. In the Google Cloud page open
          <b> Google Auth Platform → Audience</b> (older layout: <b>OAuth consent screen</b> → Test users), press <b>Add users</b>, type the exact email you sign in with (the one that owns the YouTube channel), Save, then press Connect again.
        </div>
        <p className="mt-3 text-xs text-slate-500">
          While the Google project is in “Testing” the connection lasts 7 days, then press Connect again (or set the project to “In production”, which needs no review for personal use).
          A free Google project allows about <b>6 uploads a day</b>. The return address Google uses is <code>{status.redirect_uri}</code>: Desktop-app clients accept it without any setting.
        </p>
      </details>
      {!status.connected && (
        <div className="mt-4 grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
          <input value={id} onChange={(e) => setId(e.target.value)} placeholder={status.configured ? "Client ID (saved: type to replace)" : "Client ID"} aria-label="Client ID" className={`${input} font-mono`} />
          <input type="password" value={secret} onChange={(e) => setSecret(e.target.value)} placeholder={status.configured ? "Client secret (saved)" : "Client secret"} aria-label="Client secret" autoComplete="off" className={`${input} font-mono`} />
          <Button variant="primary" disabled={!id.trim() || !secret.trim() || Boolean(busy)} onClick={save}>Save</Button>
        </div>
      )}
      {(busy || error) && <p className={`mt-3 text-sm ${error ? "text-red-400" : "text-slate-400"}`}>{error || busy}</p>}
    </Card>
  );
}

function CopyButton({ text, label }) {
  const [done, setDone] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setDone(true);
      setTimeout(() => setDone(false), 1800);
    } catch {
      /* selectable anyway */
    }
  };
  return (
    <Button size="sm" onClick={copy}>
      {done ? <Check className="h-3.5 w-3.5" /> : <ClipboardCopy className="h-3.5 w-3.5" />} {done ? "Copied" : label}
    </Button>
  );
}

export default function Publishing({ slug }) {
  const [status, setStatus] = useState(null);
  const [projects, setProjects] = useState([]);
  const [meta, setMeta] = useState(null);
  const [tags, setTags] = useState("");
  const [local, setLocal] = useState("");
  const [renders, setRenders] = useState([]);
  const [video, setVideo] = useState("");
  const [categories, setCategories] = useState({});
  const [history, setHistory] = useState([]);
  const [checked, setChecked] = useState(null);
  const [upload, setUpload] = useState(null);
  const [visibility, setVisibility] = useState("private");
  const timer = useRef(null);
  const { busy, error, setError, run } = useTask();

  const refresh = useCallback(() => api("/publish/status").then(setStatus).catch(() => {}), []);
  useEffect(() => {
    refresh();
    api("/projects").then(setProjects).catch(() => {});
    return () => clearInterval(timer.current);
  }, [refresh]);

  useEffect(() => {
    if (!slug) return;
    setMeta(null);
    api(`/publish/${slug}`).then((p) => {
      setMeta(p.meta);
      setTags(p.meta.tags.join(", "));
      setCategories(p.categories);
      setHistory(p.history);
      setVisibility(p.meta.privacy);
    }).catch((err) => setError(err.message));
    api(`/projects/${slug}/renders`).then((list) => {
      setRenders(list);
      setVideo(list[0]?.full_path && list[0].external ? list[0].full_path : list[0]?.path ?? "");
    }).catch(() => {});
  }, [slug, setError]);

  const payload = useMemo(
    () => meta && { ...meta, tags: asTags(tags), privacy: visibility === "schedule" ? "private" : visibility, publish_at: visibility === "schedule" ? toUtc(local) : null },
    [meta, tags, visibility, local],
  );

  useEffect(() => {
    if (!payload || !slug) return undefined;
    const wait = setTimeout(() => {
      api(`/publish/${slug}/check`, { method: "POST", body: { meta: payload, video } }).then(setChecked).catch(() => {});
    }, 450);
    return () => clearTimeout(wait);
  }, [payload, slug, video]);

  const set = (change) => setMeta((m) => ({ ...m, ...change }));
  const problems = [...(checked?.problems ?? []), ...(visibility === "schedule" && !local ? ["Pick the date and time to publish."] : [])];
  const running = upload?.state === "running";

  const save = () => run("Saving…", async () => { await api(`/publish/${slug}`, { method: "PUT", body: payload }); });
  const send = () =>
    run("", async () => {
      setUpload(await api(`/publish/${slug}/upload`, { method: "POST", body: { meta: payload, video } }));
      timer.current = setInterval(async () => {
        const now = await api(`/publish/${slug}/upload`).catch(() => null);
        if (!now) return;
        setUpload(now);
        if (now.state !== "running") {
          clearInterval(timer.current);
          api(`/publish/${slug}`).then((p) => setHistory(p.history)).catch(() => {});
        }
      }, 1500);
    });

  const seconds = checked?.video?.seconds;
  return (
    <div>
      <PageHeader eyebrow="Publish" title="Publishing" subtitle="Check your title, description and tags, then upload to YouTube now or on a schedule." />
      <div className="grid gap-6">
        {status && <Connection status={status} refresh={refresh} />}

        <Card title="The video">
          <div className="flex flex-wrap items-center gap-3">
            <label className="text-sm text-slate-400">
              Project{" "}
              <select value={slug ?? ""} onChange={(e) => go(e.target.value ? `/publishing/${e.target.value}` : "/publishing")} className={`${input} ml-2`}>
                <option value="">Choose a project…</option>
                {projects.map((p) => <option key={p.slug} value={p.slug}>{p.title}</option>)}
              </select>
            </label>
            {slug && renders.length > 0 && (
              <label className="text-sm text-slate-400">
                Video{" "}
                <select value={video} onChange={(e) => setVideo(e.target.value)} className={`${input} ml-2`}>
                  {renders.map((r) => <option key={r.path} value={r.external ? r.full_path : r.path}>{r.path.split(/[\\/]/).pop()} · {r.size_mb} MB</option>)}
                </select>
              </label>
            )}
            {seconds > 0 && <Badge tone="slate">{formatTime(seconds)}{checked.video.short ? " · a Short" : checked.video.vertical ? " · vertical" : ""}</Badge>}
          </div>
          {slug && renders.length === 0 && <div className="mt-3"><Notice tone="warn">This project has no finished video yet: make one in its “Style &amp; export” step first. You can still prepare the text below.</Notice></div>}
          {!slug && <p className="mt-3 text-sm text-slate-500">Pick a project. Videos made by Batch &amp; Autopilot are already there.</p>}
        </Card>

        {meta && (
          <Card title="Title, description and tags" subtitle="Pre-filled by the Script Writer when it wrote the script.">
            <div className="grid gap-4">
              <Field label="Title" right={`${meta.title.length}/100`}>
                <input value={meta.title} maxLength={200} onChange={(e) => set({ title: e.target.value })} className={`${input} w-full`} />
              </Field>
              <Field label="Description" right={`${bytes(checked?.description ?? meta.description)}/5000 bytes`} hint="The music credits (and #Shorts for short vertical videos) are added for you below.">
                <textarea value={meta.description} rows={7} onChange={(e) => set({ description: e.target.value })} className={`${input} w-full`} />
              </Field>
              <div className="flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-300">
                <label className="flex items-center gap-2"><input type="checkbox" checked={meta.append_credits} onChange={(e) => set({ append_credits: e.target.checked })} /> Add the music credits</label>
                {checked?.video?.short && <label className="flex items-center gap-2"><input type="checkbox" checked={meta.shorts} onChange={(e) => set({ shorts: e.target.checked })} /> Add #Shorts</label>}
              </div>
              {checked && checked.description !== meta.description && (
                <details className="text-sm text-slate-400">
                  <summary className="cursor-pointer">What will really be sent as the description</summary>
                  <pre className="mt-2 max-h-48 overflow-auto whitespace-pre-wrap rounded-xl border border-white/[0.08] bg-slate-950/70 p-3 text-xs text-slate-300">{checked.description}</pre>
                </details>
              )}
              <Field label="Tags (separate with commas)" right={`${asTags(tags).reduce((n, t) => n + t.length + 1, 0)}/500`}>
                <input value={tags} onChange={(e) => setTags(e.target.value)} placeholder="history, rome, facts" className={`${input} w-full`} />
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Category">
                  <select value={meta.category_id} onChange={(e) => set({ category_id: e.target.value })} className={`${input} w-full`}>
                    {Object.entries(categories).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
                  </select>
                </Field>
                <Field label="Spoken language">
                  <select value={meta.language} onChange={(e) => set({ language: e.target.value })} className={`${input} w-full`}>
                    {LANGUAGES.map(([code, name]) => <option key={code} value={code}>{name}</option>)}
                  </select>
                </Field>
              </div>
            </div>
          </Card>
        )}

        {meta && (
          <Card title="Who sees it, and when">
            <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Visibility">
              {[["private", "Private"], ["unlisted", "Unlisted"], ["public", "Public"], ["schedule", "Schedule"]].map(([id, label]) => (
                <button key={id} type="button" role="radio" aria-checked={visibility === id} onClick={() => setVisibility(id)} className={`rounded-lg border px-4 py-2 text-sm transition ${visibility === id ? "border-sky-400/60 bg-sky-400/15 text-sky-200" : "border-white/10 text-slate-300 hover:border-white/20"}`}>
                  {label}
                </button>
              ))}
            </div>
            {visibility === "schedule" && (
              <div className="mt-3">
                <Field label="Publish at (your computer's time)" hint="It is uploaded as private now and YouTube makes it public at that time.">
                  <input type="datetime-local" value={local} onChange={(e) => setLocal(e.target.value)} className={input} />
                </Field>
              </div>
            )}
            <div className="mt-4 grid gap-2 text-sm text-slate-300">
              <label className="flex items-start gap-2"><input type="checkbox" className="mt-1" checked={meta.synthetic} onChange={(e) => set({ synthetic: e.target.checked })} /> <span>This video has AI-made or AI-changed pictures or voice <span className="text-slate-500">(YouTube asks creators to say so when it looks real)</span></span></label>
              <label className="flex items-start gap-2"><input type="checkbox" className="mt-1" checked={meta.made_for_kids} onChange={(e) => set({ made_for_kids: e.target.checked })} /> <span>Made for kids <span className="text-slate-500">(leave off unless the video is made for children)</span></span></label>
              {checked?.video && !checked.video.short && (
                <label className="flex items-start gap-2"><input type="checkbox" className="mt-1" checked={meta.thumbnail === "cover"} onChange={(e) => set({ thumbnail: e.target.checked ? "cover" : "none" })} /> <span>Use the project's cover as the thumbnail</span></label>
              )}
            </div>
            {meta.thumbnail === "cover" && checked?.video && !checked.video.short && (
              <img src={`/api/projects/${slug}/cover.png?aspect=16:9&v=${meta.title.length}`} alt="Thumbnail" className="mt-3 h-24 rounded-lg border border-white/10" />
            )}
          </Card>
        )}

        {meta && (
          <Card title="Upload">
            {problems.length > 0 && <div className="mb-3"><Notice tone="warn"><ul className="list-disc pl-5">{problems.map((p) => <li key={p}>{p}</li>)}</ul></Notice></div>}
            <div className="flex flex-wrap items-center gap-3">
              <Button variant="primary" disabled={!status?.connected || !video || problems.length > 0 || running || Boolean(busy)} onClick={send}>
                <Upload className="h-4 w-4" /> {visibility === "schedule" ? "Upload and schedule" : "Upload to YouTube"}
              </Button>
              <Button size="sm" onClick={save} disabled={Boolean(busy)}>Save these details</Button>
              {running && <Button size="sm" onClick={() => api(`/publish/${slug}/upload/cancel`, { method: "POST" }).then(setUpload)}>Stop</Button>}
              {!status?.connected && <span className="text-sm text-amber-300">Connect YouTube above first (or copy the text below and upload by hand).</span>}
              {busy && <span className="text-sm text-slate-400">{busy}</span>}
            </div>
            {upload && upload.state !== "idle" && (
              <div className="mt-4">
                <div className="h-2 overflow-hidden rounded-full bg-slate-800">
                  <div className={`h-full rounded-full transition-all ${upload.state === "error" ? "bg-red-500" : upload.state === "done" ? "bg-emerald-400" : "bg-sky-400"}`} style={{ width: `${upload.total ? Math.round((100 * upload.sent) / upload.total) : 0}%` }} />
                </div>
                <p className="mt-2 text-sm text-slate-300">
                  {upload.state === "running" && `Sending ${niceSize(upload.sent)} of ${niceSize(upload.total)}…`}
                  {upload.state === "done" && <>✓ Uploaded: <a className="text-sky-400 underline" href={upload.url} target="_blank" rel="noreferrer">{upload.url}</a></>}
                  {upload.state === "cancelled" && "Stopped."}
                </p>
                {upload.note && <p className="mt-1 text-sm text-amber-300">{upload.note}</p>}
                {upload.error && upload.state === "error" && <p className="mt-1 text-sm text-red-300">{upload.error}</p>}
              </div>
            )}
            {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
            <div className="mt-5 flex flex-wrap items-center gap-2 border-t border-white/[0.06] pt-4">
              <span className="text-xs uppercase tracking-wider text-slate-500">Upload by hand instead</span>
              <CopyButton label="Copy title" text={meta.title} />
              <CopyButton label="Copy description" text={checked?.description ?? meta.description} />
              <CopyButton label="Copy tags" text={asTags(tags).join(", ")} />
              {meta.thumbnail === "cover" && <a href={`/api/projects/${slug}/cover.png?aspect=16:9`} download="thumbnail.png" className="inline-flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs font-medium hover:bg-white/[0.07]">Download thumbnail</a>}
            </div>
          </Card>
        )}

        {history.length > 0 && (
          <Card title="Uploaded from this app">
            <ul className="divide-y divide-white/[0.06] text-sm">
              {history.map((h) => (
                <li key={h.video_id + h.at} className="flex flex-wrap items-center gap-3 py-2">
                  <a href={h.url} target="_blank" rel="noreferrer" className="text-sky-400 hover:underline">{h.title}</a>
                  <Badge>{h.publish_at ? `scheduled ${new Date(h.publish_at).toLocaleString()}` : h.privacy}</Badge>
                  <span className="ml-auto text-xs text-slate-500">{new Date(h.at).toLocaleString()}</span>
                </li>
              ))}
            </ul>
          </Card>
        )}
        {slug && <a href={href(`/projects/${slug}/export`)} className="text-sm text-sky-400 hover:underline">← Back to the project</a>}
      </div>
    </div>
  );
}
