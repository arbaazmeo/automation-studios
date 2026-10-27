import { useEffect, useState } from "react";

import { api, formatTime } from "../api.js";

const SOURCES = {
  auto: "Automatic (best available)",
  voice: "From the voiceover made here (exact)",
  transcribe: "Transcribe my voiceover with Groq (exact, needs key)",
  script: "From the script text (estimated, offline)",
};
const LANGUAGES = { "": "Detect language", en: "English", ur: "Urdu", hi: "Hindi" };
const SAMPLE = ["Ancient", "surgeons", "used", "ants"];

// "#RRGGBBAA" (AA = transparency, as in the .ass format) → CSS colour
function css(hex) {
  if (hex.length < 9) return hex;
  const alpha = 1 - parseInt(hex.slice(7, 9), 16) / 255;
  return `${hex.slice(0, 7)}${Math.round(alpha * 255).toString(16).padStart(2, "0")}`;
}

// A small look-alike of a caption style (the real one is drawn by FFmpeg)
function StylePreview({ style }) {
  const outline = style.box ? "none" : `0 0 3px ${style.outline_color}, 0 0 1px ${style.outline_color}`;
  return (
    <span
      className="inline-block rounded px-2 py-0.5"
      style={{
        fontFamily: style.font,
        fontWeight: style.bold ? 800 : 400,
        fontStyle: style.italic ? "italic" : "normal",
        background: style.box ? css(style.box_color) : "transparent",
        color: style.color,
        textShadow: outline,
        textTransform: style.uppercase ? "uppercase" : "none",
      }}
    >
      {SAMPLE.slice(0, style.max_words ?? 4).map((word, i) => (
        <span key={word} style={i === 1 && style.animation !== "static" ? { color: style.highlight } : undefined}>
          {word}{" "}
        </span>
      ))}
    </span>
  );
}

export default function CaptionsPanel({ project, onChange }) {
  const [styles, setStyles] = useState([]);
  const [info, setInfo] = useState(null);
  const [lines, setLines] = useState([]);
  const [source, setSource] = useState("auto");
  const [language, setLanguage] = useState("");
  const [hasGroq, setHasGroq] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const base = `/projects/${project.slug}/captions`;

  useEffect(() => {
    api("/caption-styles").then(setStyles).catch(() => {});
    api("/health").then((h) => setHasGroq(h.keys.groq)).catch(() => {});
  }, []);

  useEffect(() => {
    api(base).then(setInfo).catch((err) => setError(err.message));
  }, [base, project.audio]);

  useEffect(() => {
    if (info) setLines(info.lines);
  }, [info]);

  async function run(label, action) {
    setBusy(label);
    setError("");
    try {
      const next = await action();
      setInfo(next);
      // keep the project's copy of the settings up to date (the render panel uses it)
      onChange({ ...project, captions: next.settings });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  const make = () =>
    run(source === "transcribe" ? "Transcribing… (can take a minute)" : "Making captions…", () =>
      api(`${base}/generate`, { method: "POST", body: { source, language: language || null } }),
    );
  const saveSettings = (change) =>
    run("Saving…", () => api(`${base}/settings`, { method: "PATCH", body: { ...info.settings, ...change } }));
  const saveLines = () => run("Saving text…", () => api(`${base}/lines`, { method: "PUT", body: { lines } }));
  const remove = () => run("Removing…", () => api(base, { method: "DELETE" }));

  if (!info) return null;
  const settings = info.settings;
  const changed = lines.some((line, i) => line.text !== info.lines[i]?.text);
  const select = "rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm outline-none focus:border-sky-500";

  return (
    <section className="mt-8 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-semibold">Captions</h2>
        {info.words > 0 && (
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={settings.enabled}
              onChange={(e) => saveSettings({ enabled: e.target.checked })}
              className="h-4 w-4 accent-fuchsia-500"
            />
            Show captions in the video
          </label>
        )}
      </div>
      <p className="mt-1 text-sm text-slate-400">Word-by-word animated captions, drawn into the video when it renders.</p>

      {!project.audio ? (
        <p className="mt-3 text-sm text-amber-300">Add a voiceover first.</p>
      ) : (
        <div className="mt-4 flex flex-wrap items-center gap-3">
          <select value={source} onChange={(e) => setSource(e.target.value)} className={select}>
            {Object.entries(SOURCES).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
          {source === "transcribe" && (
            <select value={language} onChange={(e) => setLanguage(e.target.value)} className={select}>
              {Object.entries(LANGUAGES).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          )}
          <button
            onClick={make}
            disabled={!!busy}
            className="rounded-lg bg-fuchsia-600 px-4 py-2 text-sm font-medium hover:bg-fuchsia-500 disabled:opacity-40"
          >
            ✨ {info.words ? "Remake captions" : "Make captions"}
          </button>
        </div>
      )}
      {source === "transcribe" && !hasGroq && (
        <p className="mt-2 text-xs text-amber-300">
          Needs a free Groq API key: add <code>GROQ_API_KEY=...</code> to your <code>.env</code> file and restart.
        </p>
      )}
      {busy && <p className="mt-3 text-sm text-sky-300">{busy}</p>}
      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}

      {info.words > 0 && (
        <>
          <h3 className="mt-6 text-sm font-semibold text-slate-300">Caption style ({styles.length})</h3>
          <div className="mt-2 grid max-h-80 gap-2 overflow-y-auto pr-1 sm:grid-cols-2 lg:grid-cols-3">
            {styles.map((style) => (
              <button
                key={style.name}
                onClick={() => saveSettings({ style: style.name, enabled: true })}
                className={`rounded-xl border p-3 text-left ${
                  settings.style === style.name
                    ? "border-fuchsia-500 bg-fuchsia-500/10"
                    : "border-slate-800 hover:border-slate-600"
                }`}
              >
                <div className="rounded-lg bg-slate-700/60 px-2 py-3 text-center text-sm">
                  <StylePreview style={style} />
                </div>
                <div className="mt-2 text-sm font-medium">{style.name}</div>
                <div className="text-xs text-slate-500">
                  {style.description} · {style.animation}
                </div>
              </button>
            ))}
          </div>

          <div className="mt-4 flex flex-wrap gap-3 text-sm text-slate-400">
            <label className="flex items-center gap-2">
              Position
              <select
                value={settings.position ?? ""}
                onChange={(e) => saveSettings({ position: e.target.value || null })}
                className={select}
              >
                <option value="">Style's choice</option>
                <option value="bottom">Bottom</option>
                <option value="middle">Middle</option>
                <option value="top">Top</option>
              </select>
            </label>
            <label className="flex items-center gap-2">
              Words at once
              <select
                value={settings.max_words ?? ""}
                onChange={(e) => saveSettings({ max_words: e.target.value ? Number(e.target.value) : null })}
                className={select}
              >
                <option value="">Style's choice</option>
                {[1, 2, 3, 4, 5, 6, 8, 10].map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex items-center gap-2">
              CAPITALS
              <select
                value={settings.uppercase === null ? "" : String(settings.uppercase)}
                onChange={(e) => saveSettings({ uppercase: e.target.value === "" ? null : e.target.value === "true" })}
                className={select}
              >
                <option value="">Style's choice</option>
                <option value="true">Yes</option>
                <option value="false">No</option>
              </select>
            </label>
          </div>

          <details className="mt-6">
            <summary className="cursor-pointer text-sm text-slate-400">
              Edit caption text ({lines.length} lines, {info.words} words)
            </summary>
            <div className="mt-3 max-h-96 space-y-2 overflow-y-auto pr-1">
              {lines.map((line, i) => (
                <div key={`${i}-${line.start}`} className="flex items-center gap-3">
                  <span className="w-14 shrink-0 font-mono text-xs text-slate-500">{formatTime(line.start)}</span>
                  <input
                    value={line.text}
                    onChange={(e) => setLines((all) => all.map((l, j) => (j === i ? { ...l, text: e.target.value } : l)))}
                    className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-sm outline-none focus:border-sky-500"
                  />
                </div>
              ))}
            </div>
            <div className="mt-3 flex flex-wrap gap-3">
              <button
                onClick={saveLines}
                disabled={!changed || !!busy}
                className="rounded-lg bg-sky-600 px-4 py-1.5 text-sm font-medium hover:bg-sky-500 disabled:opacity-40"
              >
                Save text
              </button>
              <button onClick={remove} className="rounded-lg border border-slate-700 px-3 py-1.5 text-sm text-slate-400 hover:border-red-500 hover:text-red-300">
                Delete captions
              </button>
              <a
                href={`/api/projects/${project.slug}/files/captions/captions.srt`}
                download
                className="self-center text-sm text-sky-400 hover:underline"
              >
                ⬇ captions.srt (for YouTube)
              </a>
            </div>
          </details>
        </>
      )}
    </section>
  );
}
