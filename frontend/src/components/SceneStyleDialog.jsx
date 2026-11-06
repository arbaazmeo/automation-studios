// Add a transition or a camera motion to every scene, or only to the scenes you pick.
import { useMemo, useState } from "react";

import { formatTime } from "../api.js";
import { describeScenes, parseScenes } from "./sceneSelection.js";
import { Button, Modal, input } from "./ui.jsx";

const KINDS = {
  transition: { title: "Add a transition", what: "transition", none: "cut", noneLabel: "None (straight cut)", hint: "Plays as the picture changes into a scene." },
  motion: { title: "Add a camera motion", what: "motion", none: "none", noneLabel: "None (still picture)", hint: "Moves the camera over the picture while it's on screen." },
};
const nice = (name) => name.replace(/-/g, " ");

export default function SceneStyleDialog({ kind, choices, project, onClose, onApply }) {
  const k = KINDS[kind];
  // A transition goes INTO a scene, so the first scene never has one
  const allowed = useMemo(() => project.scenes.map((_, i) => i).filter((i) => kind === "motion" || i > 0), [project.scenes, kind]);
  const [value, setValue] = useState(choices.find((c) => c !== k.none && c !== "auto") ?? k.none);
  const [which, setWhich] = useState("all");
  const [chosen, setChosen] = useState([]);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const pick = (list) => {
    const clean = list.filter((i) => allowed.includes(i)).sort((a, b) => a - b);
    setChosen(clean);
    setTyped(describeScenes(clean));
  };
  const toggle = (i) => pick(chosen.includes(i) ? chosen.filter((x) => x !== i) : [...chosen, i]);
  const typedOk = parseScenes(typed, project.scenes.length) !== null;
  const target = which === "all" ? allowed : chosen;

  const apply = async () => {
    setBusy(true);
    setError("");
    try {
      await onApply({ [kind]: value, scenes: target });
      onClose();
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  };

  return (
    <Modal title={k.title} subtitle={k.hint} onClose={onClose} wide>
      <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">1 · Which {k.what}</h3>
      <div className="mt-2 flex max-h-44 flex-wrap gap-1.5 overflow-y-auto">
        {choices.map((c) => (
          <button
            key={c}
            type="button"
            onClick={() => setValue(c)}
            className={`rounded-lg border px-2.5 py-1 text-xs capitalize ${value === c ? "border-cyan-400 bg-cyan-500/15 text-cyan-200" : "border-slate-700 text-slate-300 hover:border-slate-500"}`}
          >
            {c === k.none ? k.noneLabel : c === "auto" ? "auto (a different one per scene)" : nice(c)}
          </button>
        ))}
      </div>

      <h3 className="mt-5 text-xs font-semibold uppercase tracking-wider text-slate-400">2 · On which scenes</h3>
      <div className="mt-2 flex flex-wrap gap-4 text-sm">
        <label className="flex items-center gap-2">
          <input type="radio" name="which" checked={which === "all"} onChange={() => setWhich("all")} />
          All scenes{kind === "transition" ? " (from scene 2: the first has nothing before it)" : ""}
        </label>
        <label className="flex items-center gap-2">
          <input type="radio" name="which" checked={which === "some"} onChange={() => setWhich("some")} />
          Only the scenes I choose
        </label>
      </div>

      {which === "some" && (
        <div className="mt-3 rounded-xl border border-slate-800 bg-slate-950/50 p-3">
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <input
              value={typed}
              onChange={(e) => {
                setTyped(e.target.value);
                const read = parseScenes(e.target.value, project.scenes.length);
                if (read) setChosen(read.filter((i) => allowed.includes(i)));
              }}
              placeholder="Type scene numbers, e.g. 2-5, 8, 12-"
              aria-label="Scene numbers"
              className={`${input} w-64 ${typedOk ? "" : "border-red-500"}`}
            />
            <Button size="sm" onClick={() => pick(allowed)}>Select all</Button>
            <Button size="sm" onClick={() => pick([])}>Clear</Button>
            <span className="text-xs text-slate-500">or click the scenes below</span>
          </div>
          <div className="mt-3 grid max-h-72 grid-cols-3 gap-2 overflow-y-auto sm:grid-cols-6">
            {project.scenes.map((scene, i) => {
              const on = chosen.includes(i);
              const off = !allowed.includes(i);
              const picture = scene.media && /\.(png|jpe?g|webp|bmp)$/i.test(scene.media);
              return (
                <button
                  key={i}
                  type="button"
                  disabled={off}
                  onClick={() => toggle(i)}
                  title={scene.text}
                  className={`overflow-hidden rounded-lg border text-left text-[11px] disabled:opacity-30 ${on ? "border-cyan-400 ring-1 ring-cyan-400" : "border-slate-700 hover:border-slate-500"}`}
                >
                  <div className="relative aspect-video bg-black">
                    {picture && <img src={`/api/projects/${project.slug}/files/${scene.media}`} alt="" loading="lazy" className="h-full w-full object-cover" />}
                    {on && <span className="absolute right-1 top-1 rounded bg-cyan-500 px-1 font-bold text-black">✓</span>}
                  </div>
                  <div className="px-1.5 py-1">
                    <b>{i + 1}</b> · {formatTime(scene.start)} · <span className="capitalize text-slate-400">{nice(kind === "transition" ? scene.transition : scene.motion)}</span>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}
      <div className="mt-5 flex items-center justify-end gap-2">
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="primary" disabled={busy || target.length === 0} onClick={apply}>
          {value === k.none ? "Remove from" : `Add “${nice(value)}” to`} {which === "all" ? "all" : target.length} scene{target.length === 1 ? "" : "s"}
        </Button>
      </div>
    </Modal>
  );
}
