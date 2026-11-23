// Settings: how much space the app uses (and clean-up), updating the app, and the problems log.
import { Download, FolderClock, RefreshCw, Trash2 } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { api, niceSize } from "../api.js";
import { Badge, Button, Card, Modal, Notice, useTask } from "./ui.jsx";

export function StorageCard() {
  const [usage, setUsage] = useState(null);
  const [pick, setPick] = useState({ previews: true, candidates: true, cache: false });
  const [done, setDone] = useState("");
  const { busy, error, run } = useTask();
  const load = useCallback(() => api("/storage").then(setUsage).catch(() => {}), []);
  useEffect(() => {
    load();
  }, [load]);
  if (!usage) return null;
  const rows = [
    ["previews", "Quick previews", usage.previews, "made again whenever you preview"],
    ["candidates", "AI pictures no scene uses", usage.candidates, "extra tries you didn't pick"],
    ["cache", "Voice samples and sound cache", usage.cache, "downloaded again when needed"],
  ];
  const total = rows.filter(([id]) => pick[id]).reduce((n, [, , size]) => n + size, 0);
  const clean = () =>
    run("Cleaning…", async () => {
      const freed = await api("/storage/cleanup", { method: "POST", body: pick });
      setDone(`✓ Freed ${niceSize(freed.bytes)} (${freed.files} files)`);
      await load();
    });
  return (
    <Card
      title="Storage"
      subtitle="Where the disk space goes. Your finished videos, pictures, voiceovers and project data are never removed here."
      actions={usage.low ? <Badge tone="amber">Low disk space</Badge> : <Badge tone="green">{niceSize(usage.free)} free</Badge>}
    >
      <dl className="grid gap-3 text-sm sm:grid-cols-3">
        <div><dt className="text-slate-500">All projects</dt><dd className="font-semibold">{niceSize(usage.projects)}</dd></div>
        <div><dt className="text-slate-500">Finished videos</dt><dd className="font-semibold">{niceSize(usage.videos)}</dd></div>
        <div><dt className="text-slate-500">Saved versions</dt><dd className="font-semibold">{niceSize(usage.versions)}</dd></div>
      </dl>
      {usage.low && <div className="mt-3"><Notice tone="warn">Less than 3 GB is free on this drive. Rendering needs several GB: clean up below, or save videos on another drive.</Notice></div>}
      <div className="mt-4 divide-y divide-white/[0.06] rounded-xl border border-white/[0.08]">
        {rows.map(([id, label, size, hint]) => (
          <label key={id} className="flex cursor-pointer items-center gap-3 px-4 py-2.5 text-sm">
            <input type="checkbox" checked={pick[id]} onChange={(e) => setPick({ ...pick, [id]: e.target.checked })} />
            <span className="flex-1">{label} <span className="text-xs text-slate-500">· {hint}</span></span>
            <span className="font-mono text-slate-300">{niceSize(size)}</span>
          </label>
        ))}
      </div>
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button variant="primary" size="sm" disabled={!total || Boolean(busy)} onClick={clean}>
          <Trash2 className="h-4 w-4" /> Free up {niceSize(total)}
        </Button>
        {busy && <span className="text-sm text-slate-400">{busy}</span>}
        {done && <span className="text-sm text-emerald-300">{done}</span>}
      </div>
      {error && <div className="mt-3"><Notice tone="error">{error}</Notice></div>}
    </Card>
  );
}

export function UpdateCard() {
  const [info, setInfo] = useState(null);
  const [progress, setProgress] = useState(null);
  const timer = useRef(null);
  const { busy, error, run } = useTask();
  useEffect(() => {
    api("/update").then(setInfo).catch(() => {});
    return () => clearInterval(timer.current);
  }, []);
  const check = () => run("Looking for updates…", async () => setInfo(await api("/update/check", { method: "POST" })));
  const update = () =>
    run("", async () => {
      setProgress(await api("/update/start", { method: "POST" }));
      timer.current = setInterval(async () => {
        const now = await api("/update/progress").catch(() => null);
        if (!now) return;
        setProgress(now);
        if (now.state !== "running") {
          clearInterval(timer.current);
          api("/update").then(setInfo).catch(() => {});
        }
      }, 1500);
    });
  if (!info) return null;
  const running = progress?.state === "running";
  return (
    <Card title="Updates" subtitle="Get the newest version of the app without opening PowerShell." actions={<Badge>Version {info.version}{info.commit ? ` · ${info.commit}` : ""}</Badge>}>
      {info.message && <Notice tone="warn">{info.message}</Notice>}
      {info.git && !info.message && (
        <p className="text-sm text-slate-300">
          {info.behind > 0 ? <><b>{info.behind} new change{info.behind === 1 ? "" : "s"}</b> are ready.</> : "You have the newest version (press Check to look again)."}
        </p>
      )}
      {info.changes.length > 0 && (
        <ul className="mt-3 space-y-1 text-sm text-slate-400">
          {info.changes.map((c) => <li key={c.id}><code className="text-xs text-slate-500">{c.id}</code> {c.title}</li>)}
        </ul>
      )}
      {info.dirty && <div className="mt-3"><Notice tone="warn">Files in the app's folder were changed by hand, so it won't update itself. Ask for help and send the problems log below.</Notice></div>}
      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Button size="sm" onClick={check} disabled={!info.git || running || Boolean(busy)}><RefreshCw className="h-4 w-4" /> Check for updates</Button>
        <Button variant="primary" size="sm" onClick={update} disabled={!info.git || info.behind === 0 || info.dirty || running}><Download className="h-4 w-4" /> Update now</Button>
        {busy && <span className="text-sm text-slate-400">{busy}</span>}
      </div>
      {progress && (
        <div className="mt-4 rounded-xl border border-white/[0.08] bg-slate-950/60 p-3 font-mono text-xs text-slate-300">
          {progress.lines.map((l, i) => <div key={i}>{l}</div>)}
          {running && <div className="text-sky-300">Working…</div>}
          {progress.state === "error" && <div className="text-red-300">{progress.error}</div>}
        </div>
      )}
      {progress?.state === "done" && <div className="mt-3"><Notice tone="ok">Updated. Now close the black window and double-click <b>start.bat</b> to use the new version.</Notice></div>}
      {error && <div className="mt-3"><Notice tone="error">{error}</Notice></div>}
    </Card>
  );
}

export function LogCard() {
  const [log, setLog] = useState(null);
  const [copied, setCopied] = useState(false);
  const { busy, error, run } = useTask();
  const load = useCallback(() => api("/logs?lines=200").then(setLog).catch(() => {}), []);
  useEffect(() => {
    load();
  }, [load]);
  if (!log) return null;
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(log.text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* the text is selectable anyway */
    }
  };
  return (
    <Card title="Problems log" subtitle="What went wrong, most recent at the bottom. If something fails, send this (keys are hidden automatically).">
      <pre className="max-h-64 overflow-auto whitespace-pre-wrap rounded-xl border border-white/[0.08] bg-slate-950/70 p-3 font-mono text-[11px] leading-relaxed text-slate-300" aria-label="Problems log">
        {log.text || "Nothing has gone wrong yet."}
      </pre>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button size="sm" onClick={load}><RefreshCw className="h-4 w-4" /> Refresh</Button>
        <Button size="sm" onClick={copy} disabled={!log.text}>{copied ? "✓ Copied" : "Copy"}</Button>
        <a href="/api/logs/download" className="inline-flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-1.5 text-xs font-medium hover:bg-white/[0.07]"><Download className="h-4 w-4" /> Download</a>
        <Button size="sm" variant="danger" disabled={!log.text || Boolean(busy)} onClick={() => run("", async () => setLog(await api("/logs", { method: "DELETE" })))}>Clear</Button>
      </div>
      {error && <div className="mt-3"><Notice tone="error">{error}</Notice></div>}
    </Card>
  );
}

// Saved versions of a project: go back when an edit went wrong
export function VersionsButton({ slug, onRestored }) {
  const [open, setOpen] = useState(false);
  const [list, setList] = useState([]);
  const { busy, error, run } = useTask();
  const load = useCallback(() => api(`/projects/${slug}/backups`).then(setList), [slug]);
  const show = () => run("", async () => { await load(); setOpen(true); });
  return (
    <>
      <Button size="sm" onClick={show} title="Go back to an earlier version of this project"><FolderClock className="h-4 w-4" /> Versions</Button>
      {open && <VersionsDialog list={list} busy={busy} error={error} run={run} slug={slug} load={load} onClose={() => setOpen(false)} onRestored={onRestored} />}
    </>
  );
}

function VersionsDialog({ list, busy, error, run, slug, load, onClose, onRestored }) {
  const reasons = { auto: "Automatic", manual: "Saved by you", "before-restore": "Before a restore" };
  return (
    <Modal title="Versions of this project" subtitle="Pictures, audio and videos are not changed: only the project's data (scenes, times, captions, styles)." onClose={onClose}>
      <Button variant="primary" size="sm" disabled={Boolean(busy)} onClick={() => run("", async () => { await api(`/projects/${slug}/backups`, { method: "POST" }); await load(); })}>Save a version now</Button>
      <ul className="mt-4 max-h-80 divide-y divide-white/[0.06] overflow-y-auto rounded-xl border border-white/[0.08]">
        {list.length === 0 && <li className="px-4 py-3 text-sm text-slate-500">No versions yet: one is kept automatically every few minutes while you edit.</li>}
        {list.map((v) => (
          <li key={v.id} className="flex items-center gap-3 px-4 py-2.5 text-sm">
            <div className="flex-1">
              <div>{new Date(v.created).toLocaleString()}</div>
              <div className="text-xs text-slate-500">{reasons[v.reason]} · {v.scenes} scenes{v.overlays ? ` · ${v.overlays} overlays` : ""}{v.texts ? ` · ${v.texts} texts` : ""}</div>
            </div>
            <Button size="sm" disabled={Boolean(busy)} onClick={() => window.confirm("Go back to this version? The current one is kept too.") && run("", async () => { onRestored(await api(`/projects/${slug}/backups/${v.id}/restore`, { method: "POST" })); onClose(); })}>Restore</Button>
          </li>
        ))}
      </ul>
      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
    </Modal>
  );
}
