// Competitor Intelligence: follow other channels, see which of their videos did far better than
// usual (outliers), and turn that pattern into topic ideas. Uses your connected YouTube channel
// and YouTube's own free data; nothing is scraped.
import { ClipboardCopy, Lightbulb, ListPlus, PenLine, Plus, RefreshCw, Trash2, TrendingUp } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { api } from "../api.js";
import { Badge, Button, Card, Notice, PageHeader, input, useTask } from "../components/ui.jsx";
import { savePending } from "../briefHandoff.js";
import { go, href } from "../router.js";

const count = (n) => (n == null ? "hidden" : new Intl.NumberFormat("en", { notation: "compact" }).format(n));
const day = (iso) => (iso ? new Date(iso).toLocaleDateString() : "never");
const watch = (id) => `https://www.youtube.com/watch?v=${id}`;

function Ideas({ channel }) {
  const [niche, setNiche] = useState("");
  const [format, setFormat] = useState("short");
  const [result, setResult] = useState(null);
  const { busy, error, run } = useTask();
  const [working, setWorking] = useState({}); // card number -> what it is doing
  const [outcome, setOutcome] = useState({}); // card number -> what happened

  // One idea becomes a researched topic (a TopicBrief), then goes to the Script Writer or to
  // Autopilot. Asking Autopilot twice for the same topic gives back the same video.
  const send = async (idea, n, where, again = false) => {
    if (working[n]) return;
    setWorking((w) => ({ ...w, [n]: where }));
    setOutcome((o) => ({ ...o, [n]: null }));
    try {
      const brief = await api(`/competitors/${channel}/briefs`, {
        method: "POST",
        body: { title: idea.title, angle: idea.angle, hook: idea.hook, why: idea.why, score: idea.score, provider: result.provider, niche: result.niche, language: "English", format: result.format },
      });
      if (where === "write") {
        if (!savePending(brief)) throw new Error("Your browser blocked temporary storage, so the topic can't be carried to the Script Writer. Allow site data for this page and try again.");
        go("/script-writer");
        return;
      }
      const res = await api("/handoff/autopilot", { method: "POST", body: { brief, again } });
      setOutcome((o) => ({ ...o, [n]: { job: res.job, created: res.created } }));
    } catch (err) {
      setOutcome((o) => ({ ...o, [n]: { error: err.message } }));
    } finally {
      setWorking((w) => ({ ...w, [n]: null }));
    }
  };
  const make = () =>
    run("Thinking…", async () => {
      const res = await api(`/competitors/${channel}/ideas`, { method: "POST", body: { niche, format, count: 8 } });
      setWorking({});
      setOutcome({}); // (new ideas: the old cards' results no longer apply)
      setResult({ ...res, niche, format }); // (remember what these ideas were made for)
    });
  return (
    <Card title="Topic ideas from their best videos" subtitle="Learns why their outliers worked and suggests new topics in that pattern, never their wording.">
      <div className="flex flex-wrap items-end gap-3">
        <label className="grow text-xs text-slate-400">
          Your niche (optional)
          <input value={niche} onChange={(e) => setNiche(e.target.value)} maxLength={300} placeholder="e.g. space facts" className={`${input} mt-1 w-full`} />
        </label>
        <select value={format} onChange={(e) => setFormat(e.target.value)} className={input} aria-label="Format">
          <option value="short">Short</option>
          <option value="long">Long video</option>
        </select>
        <Button variant="primary" onClick={make} disabled={!!busy}><Lightbulb className="h-4 w-4" />{busy || "Get ideas"}</Button>
      </div>
      {error && <div className="mt-3"><Notice tone="error">{error}</Notice></div>}
      {result && (
        <ul className="mt-4 grid gap-3">
          {result.ideas.ideas.map((idea, n) => (
            <li key={`${n}-${idea.title}`} className="rounded-lg border border-slate-800 p-3">
              <div className="flex items-start justify-between gap-3">
                <p className="font-medium text-slate-100">{idea.title}</p>
                <div className="flex shrink-0 items-center gap-2">
                  <Badge tone={idea.score >= 70 ? "green" : "slate"}>{idea.score}</Badge>
                  <button type="button" title="Copy the title" onClick={() => navigator.clipboard?.writeText(idea.title)} className="text-slate-500 hover:text-sky-300"><ClipboardCopy className="h-4 w-4" /></button>
                </div>
              </div>
              <p className="mt-1 text-sm text-slate-400">{idea.angle}</p>
              <p className="mt-1 text-xs text-slate-500">Hook: {idea.hook}</p>
              <div className="mt-3 flex flex-wrap items-center gap-2">
                <Button size="sm" onClick={() => send(idea, n, "write")} disabled={!!working[n]}><PenLine className="h-4 w-4" />{working[n] === "write" ? "Preparing…" : "Write script"}</Button>
                <Button size="sm" onClick={() => send(idea, n, "queue")} disabled={!!working[n]}><ListPlus className="h-4 w-4" />{working[n] === "queue" ? "Queuing…" : "Queue video"}</Button>
              </div>
              {outcome[n]?.error && <div className="mt-2"><Notice tone="error">{outcome[n].error}</Notice></div>}
              {outcome[n]?.job && (
                <div className="mt-2">
                  {outcome[n].created ? (
                    <Notice tone="ok">Queued as video #{outcome[n].job.id}. <a className="underline" href={href("/autopilot")}>Open Batch &amp; Autopilot</a></Notice>
                  ) : (
                    <Notice tone="info">
                      Already in the queue as video #{outcome[n].job.id} ({outcome[n].job.state}), so nothing new was added.{" "}
                      <a className="underline" href={href("/autopilot")}>Open Batch &amp; Autopilot</a>{" · "}
                      <button type="button" className="underline" disabled={!!working[n]} onClick={() => send(idea, n, "queue", true)}>Queue it again anyway</button>
                    </Notice>
                  )}
                </div>
              )}
            </li>
          ))}
          <li className="text-xs text-slate-500">Written by {result.provider}. “Write script” opens the <a className="text-sky-400 hover:underline" href={href("/script-writer")}>Script Writer</a> with the research ready to load; “Queue video” adds it to Batch &amp; Autopilot.</li>
        </ul>
      )}
    </Card>
  );
}

function Channel({ id, onChange }) {
  const [info, setInfo] = useState(null);
  const [missing, setMissing] = useState("");
  const { busy, error, run } = useTask();
  useEffect(() => {
    setInfo(null);
    setMissing("");
    api(`/competitors/${id}`).then(setInfo).catch((err) => setMissing(err.message));
  }, [id]);
  if (missing) return <Notice tone="warn">{missing}</Notice>;
  if (!info) return <p className="text-sm text-slate-500">Loading…</p>;
  const refresh = () =>
    run("Refreshing…", async () => {
      setInfo(await api(`/competitors/${id}/refresh`, { method: "POST" }));
      onChange();
    });
  const remove = () =>
    run("Removing…", async () => {
      await api(`/competitors/${id}`, { method: "DELETE" });
      onChange(true);
    });
  return (
    <div className="grid gap-6">
      <Card
        title={info.title}
        subtitle={`${info.handle || ""} · ${count(info.subscribers)} subscribers · updated ${day(info.updated)}`}
        actions={
          <div className="flex gap-2">
            <Button onClick={refresh} disabled={!!busy}><RefreshCw className="h-4 w-4" />{busy || "Refresh"}</Button>
            <Button onClick={remove} disabled={!!busy} title="Stop following"><Trash2 className="h-4 w-4" /></Button>
          </div>
        }
      >
        {error && <div className="mb-3"><Notice tone="error">{error}</Notice></div>}
        <p className="text-sm text-slate-400">
          Typical video: <b className="text-slate-200">{count(info.median_views)}</b> views. Last {info.videos} videos read.
          {info.growth.days > 0 && <> Since the last refresh ({info.growth.days} days): <b className="text-slate-200">+{count(info.growth.views)}</b> views in total.</>}
        </p>
      </Card>

      <Card title="Outlier videos" subtitle="At least 2× this channel's typical views. Videos under 3 days old are left out: too early to tell.">
        {info.outlier_videos.length === 0 ? (
          <p className="text-sm text-slate-500">None yet. Refresh in a few days, or follow a channel with more videos.</p>
        ) : (
          <ul className="grid gap-2">
            {info.outlier_videos.map((v) => (
              <li key={v.id} className="flex items-center justify-between gap-3 rounded-lg border border-slate-800 px-3 py-2">
                <a href={watch(v.id)} target="_blank" rel="noreferrer noopener" className="min-w-0 truncate text-sm text-slate-200 hover:text-sky-300">{v.title}</a>
                <span className="flex shrink-0 items-center gap-2 text-xs text-slate-400">
                  {v.short && <Badge tone="sky">Short</Badge>}
                  {count(v.views)} views <Badge tone="green"><TrendingUp className="mr-1 inline h-3 w-3" />{v.ratio}×</Badge>
                </span>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {info.outlier_videos.length > 0 && <Ideas channel={id} />}

      {info.growth.top.length > 0 && (
        <Card title="Growing now" subtitle="Most views gained since the last refresh.">
          <ul className="grid gap-1 text-sm">
            {info.growth.top.map((g) => (
              <li key={g.id} className="flex justify-between gap-3"><span className="truncate text-slate-300">{g.title}</span><span className="text-slate-400">+{count(g.gained)}</span></li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  );
}

export default function Competitors() {
  const [data, setData] = useState(null);
  const [selected, setSelected] = useState("");
  const [ref, setRef] = useState("");
  const { busy, error, run } = useTask();
  const load = useCallback(
    (gone) =>
      api("/competitors").then((d) => {
        setData(d);
        setSelected((cur) => (gone || !d.channels.some((c) => c.id === cur) ? d.channels[0]?.id ?? "" : cur));
      }).catch(() => {}),
    [],
  );
  useEffect(() => { load(); }, [load]);

  const add = () =>
    run("Adding…", async () => {
      try {
        const ch = await api("/competitors", { method: "POST", body: { ref } });
        setRef("");
        await load();
        setSelected(ch.id);
      } finally {
        load();
      }
    });

  return (
    <div>
      <PageHeader eyebrow="Research" title="Competitor Intelligence" subtitle="Follow channels, find the videos that did far better than usual, and turn the pattern into new topic ideas." />
      {data && !data.connected && (
        <div className="mb-6"><Notice tone="warn">Connect your YouTube channel first: this tool reads other channels through your own connection. <a className="underline" href={href("/publishing")}>Go to Publishing</a>.</Notice></div>
      )}
      <div className="grid gap-6 lg:grid-cols-[18rem_1fr]">
        <div className="grid content-start gap-4">
          <Card title="Follow a channel">
            <div className="grid gap-2">
              <input value={ref} onChange={(e) => setRef(e.target.value)} onKeyDown={(e) => e.key === "Enter" && ref.trim() && add()} placeholder="youtube.com/@name or @name" className={`${input} w-full`} aria-label="Channel link or @handle" />
              <Button variant="primary" onClick={add} disabled={!!busy || !ref.trim() || !data?.connected}><Plus className="h-4 w-4" />{busy || "Add"}</Button>
              {error && <Notice tone="error">{error}</Notice>}
            </div>
          </Card>
          {data?.channels.length > 0 && (
            <Card title="Following">
              <ul className="grid gap-1">
                {data.channels.map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => setSelected(c.id)} className={`flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-sm ${selected === c.id ? "bg-sky-500/10 text-sky-200" : "text-slate-300 hover:bg-slate-800/60"}`}>
                      <span className="truncate">{c.title}</span>
                      {c.outliers > 0 && <Badge tone="green">{c.outliers}</Badge>}
                    </button>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
        <div>
          {selected ? <Channel key={selected} id={selected} onChange={load} /> : data && <p className="text-sm text-slate-500">Add a channel to start. Paste its link or @handle.</p>}
        </div>
      </div>
    </div>
  );
}
