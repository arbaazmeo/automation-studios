import { useEffect, useRef, useState } from "react";

import { usePreferredAspect } from "../aspect.js";
import CaptionLookEditor, { effectiveLook } from "./CaptionLookEditor.jsx";
import { api, formatTime } from "../api.js";

const SOURCES = {
  auto: "Automatic (best available)",
  voice: "From the voiceover made here (exact)",
  transcribe: "Transcribe my voiceover with Groq (exact, needs key)",
  script: "From the script text (estimated, offline)",
};
const LANGUAGES = { "": "Detect language", en: "English", ur: "Urdu", hi: "Hindi" };
const SAMPLE = ["Ancient", "surgeons", "used", "ants"];
const CATEGORIES = ["Trending", "Word by word", "Karaoke", "Bold & fun", "Clean", "Cinematic"];
const HOVER_DELAY = 400; // ms of pointing at a card before its preview is made

// "#RRGGBBAA" (AA = transparency, as in the .ass format) → CSS colour
function css(hex) {
  if (hex.length < 9) return hex;
  const alpha = 1 - parseInt(hex.slice(7, 9), 16) / 255;
  return `${hex.slice(0, 7)}${Math.round(alpha * 255).toString(16).padStart(2, "0")}`;
}

// A look-alike of a caption style in its real font (the video itself is drawn by FFmpeg)
function StylePreview({ style }) {
  const o = style.outline_color;
  const outline = style.box
    ? "none"
    : style.glow
      ? `0 0 6px ${style.highlight}, 0 0 12px ${style.highlight}, 0 0 2px ${o}`
      : `-2px -2px 0 ${o}, 2px -2px 0 ${o}, -2px 2px 0 ${o}, 2px 2px 0 ${o}, 0 3px 4px #000a`;
  const words = SAMPLE.slice(0, style.max_words ?? 3);
  const spoken = Math.min(1, words.length - 1);
  return (
    <span
      className="inline-block rounded-md px-2 py-0.5 leading-tight"
      style={{
        fontFamily: `"${style.font}", sans-serif`,
        fontSize: style.max_words === 1 ? 26 : 19,
        fontWeight: style.bold ? 800 : 400,
        fontStyle: style.italic ? "italic" : "normal",
        letterSpacing: style.spacing ? `${style.spacing / 3}px` : undefined,
        background: style.box ? css(style.box_color) : "transparent",
        color: style.color,
        textShadow: outline,
        textTransform: style.uppercase ? "uppercase" : "none",
      }}
    >
      {words.map((word, i) => {
        let look;
        if (i === spoken && style.word_box) {
          look = { background: style.word_box_color, color: style.word_box_text, textShadow: "none", borderRadius: 8, padding: "0 6px" };
        } else if (i === spoken && style.animation !== "static" && style.animation !== "fade") {
          look = { color: style.glow ? "#fff" : style.highlight };
        } else if (style.accent && word === "surgeons") {
          look = { color: style.accent };
        }
        return (
          <span key={word} className="inline-block" style={look}>
            {word}
            {i < words.length - 1 ? "\u00a0" : ""}
          </span>
        );
      })}
    </span>
  );
}

// The gallery: category tabs, cards in the real fonts, and a live preview of your
// own video when you point at a card. Clicking a card picks the style.
function StyleGallery({ project, styles, settings, onPick }) {
  const [tab, setTab] = useState("Trending");
  const [aspect, setAspect] = usePreferredAspect(project);
  const [hovered, setHovered] = useState(null);
  const [previews, setPreviews] = useState({}); // "style|aspect" → url, "loading" or {error}
  const timer = useRef(null);
  const requested = useRef(new Set());

  const showing = hovered ?? settings.style;
  const key = `${showing}|${aspect}`;
  const preview = previews[key];

  useEffect(() => {
    if (!showing || requested.current.has(key)) return;
    clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      requested.current.add(key);
      setPreviews((all) => ({ ...all, [key]: "loading" }));
      api(`/projects/${project.slug}/captions/preview`, {
        method: "POST",
        body: { ...settings, style: showing, aspect, custom: showing === settings.style ? settings.custom : {} },
      })
        .then((res) => setPreviews((all) => ({ ...all, [key]: res.url })))
        .catch((err) => {
          requested.current.delete(key); // allow another try
          setPreviews((all) => ({ ...all, [key]: { error: err.message } }));
        });
    }, HOVER_DELAY);
    return () => clearTimeout(timer.current);
  }, [key, showing, aspect, project.slug, settings]);

  const shown = styles.filter((s) => tab === "All" || s.category === tab);
  const tall = aspect === "9:16";
  const tabClass = (on) =>
    `rounded-full px-3 py-1 text-xs font-medium ${on ? "bg-fuchsia-600 text-white" : "bg-slate-800 text-slate-300 hover:bg-slate-700"}`;

  return (
    <div className="mt-6 grid gap-4 lg:grid-cols-[1fr_auto]">
      <div className="min-w-0">
        <div className="flex flex-wrap gap-2">
          {[...CATEGORIES, "All"].map((name) => (
            <button key={name} onClick={() => setTab(name)} className={tabClass(tab === name)}>
              {name}
            </button>
          ))}
        </div>
        <div className="mt-3 grid max-h-[28rem] grid-cols-2 gap-2 overflow-y-auto pr-1 sm:grid-cols-3" onMouseLeave={() => setHovered(null)}>
          {shown.map((style) => (
            <button
              key={style.name}
              onMouseEnter={() => setHovered(style.name)}
              onFocus={() => setHovered(style.name)}
              onClick={() => onPick(style.name)}
              className={`rounded-xl border p-2 text-left transition ${
                settings.style === style.name
                  ? "border-fuchsia-500 bg-fuchsia-500/10"
                  : "border-slate-800 hover:-translate-y-0.5 hover:border-slate-500"
              }`}
            >
              <div className="flex h-16 items-center justify-center overflow-hidden rounded-lg bg-gradient-to-br from-slate-600 to-slate-800 px-1 text-center">
                <StylePreview style={style} />
              </div>
              <div className="mt-1.5 truncate text-xs font-medium">
                {settings.style === style.name && "✓ "}
                {style.name}
              </div>
              <div className="truncate text-[11px] text-slate-500">{style.description}</div>
            </button>
          ))}
        </div>
      </div>

      <div className="flex flex-col items-center gap-2">
        <div
          className="flex items-center justify-center overflow-hidden rounded-xl border border-slate-800 bg-black"
          style={{ width: tall ? 200 : 320, height: tall ? 356 : aspect === "1:1" ? 320 : 180 }}
        >
          {typeof preview === "string" && preview !== "loading" ? (
            <video key={preview} src={preview} autoPlay loop muted playsInline className="h-full w-full object-contain" />
          ) : (
            <p className="px-4 text-center text-xs text-slate-400">
              {preview === "loading"
                ? "Making a preview of your video…"
                : preview?.error
                  ? preview.error
                  : "Point at a style to see it on your video"}
            </p>
          )}
        </div>
        <div className="text-xs text-slate-400">
          {hovered ? "Preview: " : "Chosen: "}
          <span className="font-medium text-slate-200">{showing}</span>
        </div>
        {project.formats.length > 1 && (
          <div className="flex gap-1">
            {project.formats.map((f) => (
              <button key={f} onClick={() => setAspect(f)} className={tabClass(aspect === f)}>
                {f}
              </button>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

export default function CaptionsPanel({ project, onChange }) {
  const [styles, setStyles] = useState([]);
  const [fonts, setFonts] = useState([]);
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
    api("/caption-fonts").then(setFonts).catch(() => {});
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

      {project.audio && (
        <>
          <StyleGallery
            project={project}
            styles={styles}
            settings={settings}
            onPick={(style) => {
              const { pos_x, pos_y } = settings.custom ?? {};
              saveSettings({ style, custom: pos_x != null ? { pos_x, pos_y } : {}, enabled: info.words > 0 ? true : settings.enabled });
            }}
          />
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

          {styles.length > 0 && (
            <details className="mt-6 rounded-xl border border-slate-800 bg-slate-950/40 p-4">
              <summary className="cursor-pointer text-sm font-semibold text-slate-200">
                🎨 Customize all captions <span className="font-normal text-slate-500">(font, colours, outline, animations, position)</span>
              </summary>
              <div className="mt-3 max-w-md">
                <CaptionLookEditor
                  value={effectiveLook(styles.find((x) => x.name === settings.style) ?? styles[0], settings.custom, null, settings)}
                  fonts={fonts}
                  onChange={(changes, live) => {
                    if (live) return; // saved when you let go of a slider
                    const custom = Object.fromEntries(Object.entries({ ...settings.custom, ...changes }).filter(([, v]) => v !== null && v !== undefined));
                    saveSettings({ custom });
                  }}
                />
                <button type="button" onClick={() => saveSettings({ custom: {} })} className="mt-2 text-xs text-sky-400 hover:underline">
                  ↺ Back to the template's look
                </button>
                <p className="mt-2 text-xs text-slate-500">
                  To restyle a single caption or a single word, or drag captions on the video, open the <b>Timeline</b> step and click a caption.
                </p>
              </div>
            </details>
          )}
        </>
      )}

      {info.words > 0 && (
        <>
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
