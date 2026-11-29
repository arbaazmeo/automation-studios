// A researched topic from Competitor Intel waiting for the Script Writer. It asks first:
// nothing in the form changes until you press "Load", and if you had typed something that
// would be replaced, a copy is kept so you can restore it.
import { useEffect, useState } from "react";

import { api } from "../api.js";
import { applyFields, clearPending, conflicts, forgetPrevious, loadPending, previousForm, rememberPrevious } from "../briefHandoff.js";
import { Button, Notice } from "./ui.jsx";

export default function BriefBanner({ form, setForm, setTab }) {
  const [view, setView] = useState({ state: "none" });
  const [done, setDone] = useState(null);
  const [copy, setCopy] = useState(() => previousForm()); // a saved copy of the form, if any
  const [note, setNote] = useState("");

  useEffect(() => {
    const pending = loadPending();
    if (pending.state !== "ready") {
      setView(pending);
      return undefined;
    }
    let alive = true;
    setView({ state: "checking", brief: pending.brief });
    api("/handoff/script-writer", { method: "POST", body: { brief: pending.brief } })
      .then((res) => alive && setView({ state: "ready", brief: pending.brief, res }))
      .catch((err) => alive && setView({ state: "unavailable", reason: `This researched topic can't be used: ${err.message}` }));
    return () => {
      alive = false;
    };
  }, []);

  // Restore and "undo the restore" are the same swap: the form you are leaving is kept, so a
  // restore can never throw away what you typed since.
  const swap = () => {
    const other = previousForm();
    if (!other) {
      setNote("No saved copy was found, so nothing changed.");
      setCopy(null);
      return;
    }
    if (!rememberPrevious(form)) {
      setNote("I couldn't keep a copy of the current form, so nothing was changed.");
      return;
    }
    setForm(other);
    setNote("Done. The form you just left is saved: use the same link to switch back.");
    setCopy(other);
  };

  const dismiss = () => {
    clearPending();
    setView({ state: "none" });
  };

  const swapLink = (label) => (
    <button type="button" className="underline" onClick={swap}>{label}</button>
  );
  if (done) {
    return (
      <div className="mb-6">
        <Notice tone="ok">
          Loaded “{done.title}” into the form. Check it, then press the write button.
          {done.restorable && <> {swapLink("Restore what I had before")}</>}
          {note && <> {note}</>}{" "}
          <button type="button" className="underline" onClick={() => setDone(null)}>Hide</button>
        </Notice>
      </div>
    );
  }
  if (view.state === "none") {
    if (!copy) return null; // the normal, manual page: nothing to show
    return (
      <div className="mb-6">
        <Notice tone="info">
          A copy of your form from before a researched topic was loaded is saved. {swapLink("Swap it back in")}{" "}
          <button type="button" className="underline" onClick={() => { forgetPrevious(); setCopy(null); }}>Forget the copy</button>
          {note && <> {note}</>}
        </Notice>
      </div>
    );
  }
  if (view.state === "unavailable") {
    return (
      <div className="mb-6">
        <Notice tone="warn">
          {view.reason} Open the topic again from Competitor Intel. Your Script Writer form was not changed.{" "}
          <button type="button" className="underline" onClick={dismiss}>Dismiss</button>
        </Notice>
      </div>
    );
  }
  if (view.state === "checking") return <div className="mb-6"><Notice>Checking the researched topic…</Notice></div>;

  const { brief, res } = view;
  const replaced = conflicts(form, res.fields);
  const load = () => {
    if (replaced.length > 0 && !rememberPrevious(form)) {
      setView({ state: "unavailable", reason: "I couldn't keep a copy of what you typed, so nothing was replaced." });
      return;
    }
    setForm((f) => applyFields(f, res.fields));
    clearPending();
    setTab("write");
    setDone({ title: brief.title, restorable: replaced.length > 0 });
  };
  return (
    <div className="mb-6">
      <Notice tone="info">
        <p className="font-medium">A researched topic is ready: “{brief.title}”</p>
        <ul className="mt-1 list-disc pl-5 text-xs">
          {res.placed.map((t) => <li key={t}>{t}</li>)}
          {res.warnings.map((t) => <li key={t}>{t}</li>)}
          {replaced.length > 0 && <li>Loading will replace what you typed in: <b>{replaced.join(", ")}</b>. A copy is kept and you can restore it.</li>}
        </ul>
        <div className="mt-2 flex gap-2">
          <Button variant="primary" size="sm" onClick={load}>Load into the form</Button>
          <Button size="sm" onClick={dismiss}>Not now</Button>
        </div>
      </Notice>
    </div>
  );
}
