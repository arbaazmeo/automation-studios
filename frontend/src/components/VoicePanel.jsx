import { useEffect, useRef, useState } from "react";

import { api, formatTime, upload } from "../api.js";
import VoiceBrowser, { VoiceRow, loadVoices } from "./VoiceBrowser.jsx";
import { href } from "../router.js";
import { Modal } from "./ui.jsx";

const SPEEDS = ["-20%", "-10%", "+0%", "+10%", "+20%"];
const PITCHES = { "-20Hz": "Much deeper", "-10Hz": "Deeper", "+0Hz": "Normal", "+10Hz": "Higher", "+20Hz": "Much higher" };

// Same rule as split_script() in studio/voiceover.py: paragraphs are scenes,
// and if there are no blank lines at all, every line is a scene.
function splitScript(text) {
  const paragraphs = text.split(/\n\s*\n/).map((p) => p.trim()).filter(Boolean);
  if (paragraphs.length === 1) {
    const lines = paragraphs[0].split("\n").map((l) => l.trim()).filter(Boolean);
    if (lines.length > 1) return lines;
  }
  return paragraphs;
}

export default function VoicePanel({ project, onChange }) {
  const [voices, setVoices] = useState([]);
  const [script, setScript] = useState(() => project.scenes.map((s) => s.text).join("\n\n").trim());
  const [voice, setVoice] = useState(project.voice);
  const [rate, setRate] = useState(project.voice_rate);
  const [pitch, setPitch] = useState(project.voice_pitch ?? "+0Hz");
  const [picking, setPicking] = useState(false);
  const [autoNote, setAutoNote] = useState("");
  const [audioPath, setAudioPath] = useState("");
  const audioInput = useRef(null);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    loadVoices().then(setVoices).catch((err) => setError(err.message));
  }, []);

  const chosen = voices.find((v) => v.id === voice) ?? {
    id: voice, name: voice, language: "", gender: "", traits: [], provider: voice.startsWith("eleven:") ? "elevenlabs" : "edge",
  };

  async function autoVoice() {
    setError("");
    setAutoNote("");
    try {
      const found = await api("/voices/auto", { method: "POST", body: { text: script } });
      if (!found.voices.length) throw new Error("Couldn't tell the script's language. Write a bit more first.");
      setVoice(found.voices[0].id);
      setAutoNote(`Language: ${found.language_name ?? found.language} → ${found.voices[0].name}`);
    } catch (err) {
      setError(err.message);
    }
  }
  const sceneCount = splitScript(script).length;
  const imageCount = project.scenes.filter((s) => s.media).length;

  async function run(label, action) {
    setBusy(label);
    setError("");
    try {
      onChange(await action());
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  const saveScript = () =>
    run("Saving script…", () =>
      api(`/projects/${project.slug}/script`, { method: "PUT", body: { text: script } }),
    );

  const generate = () =>
    run("Generating voiceover… this can take a minute for long scripts", async () => {
      await api(`/projects/${project.slug}/script`, { method: "PUT", body: { text: script } });
      return api(`/projects/${project.slug}/voiceover`, { method: "POST", body: { voice, rate, pitch } });
    });

  const uploadAudio = (file) =>
    run("Uploading voiceover…", () =>
      upload(`/projects/${project.slug}/upload-voiceover`, [file], { fieldName: "file" }),
    );

  const importAudio = () =>
    run("Importing voiceover…", () =>
      api(`/projects/${project.slug}/import-voiceover`, { method: "POST", body: { path: audioPath } }),
    );

  const input = "rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 outline-none focus:border-sky-500";
  const button = "rounded-lg px-4 py-2 font-medium disabled:opacity-40";

  return (
    <section className="mt-8 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <h2 className="font-semibold">Voiceover</h2>

      <div className="mt-3 flex flex-wrap items-center gap-3 rounded-xl border border-slate-800 bg-slate-950/50 p-4">
        <span className="text-sm text-slate-300">Already have a voiceover?</span>
        <button
          type="button"
          disabled={!!busy}
          onClick={() => audioInput.current.click()}
          className="rounded-lg bg-sky-600 px-4 py-2 text-sm font-medium hover:bg-sky-500 disabled:opacity-40"
        >
          📁 Browse voiceover…
        </button>
        <input
          ref={audioInput}
          type="file"
          accept="audio/*,.mp3,.wav,.m4a,.ogg,.aac,.flac"
          hidden
          onChange={(e) => {
            if (e.target.files[0]) uploadAudio(e.target.files[0]);
            e.target.value = "";
          }}
        />
        <span className="text-xs text-slate-500">MP3, WAV, M4A… Then add images below and set their times.</span>
      </div>

      <div className="mt-6 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-300">Or generate one from a script</h3>
        <a href={href(`/script-writer/${project.slug}`)} className="rounded-lg bg-gradient-to-r from-fuchsia-600 to-sky-600 px-3 py-1.5 text-xs font-semibold text-white hover:brightness-110">
          ✨ Write it with AI
        </a>
      </div>
      <p className="mt-1 text-sm text-slate-400">
        Write the narration. <b>Each paragraph becomes one scene</b> (or each line, if there are no empty
        lines). Scene 1 gets image 1, scene 2 gets image 2, and so on.
      </p>

      <textarea
        value={script}
        onChange={(e) => setScript(e.target.value)}
        rows={8}
        placeholder={"Long ago, people lived in caves...\n\nThey told stories around the fire..."}
        className={`${input} mt-4 w-full font-mono text-sm`}
      />
      <p className="mt-1 text-xs text-slate-500">
        {sceneCount} scenes{imageCount > 0 && ` · ${imageCount} images`}
      </p>
      {imageCount > 0 && sceneCount > 0 && sceneCount !== imageCount && (
        <p className="mt-1 text-xs text-amber-300">
          ⚠ The script has {sceneCount} scenes but there are {imageCount} images. Give each image its own
          paragraph or line.
        </p>
      )}

      <div className="mt-5 rounded-xl border border-slate-800 bg-slate-950/50 p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm font-semibold text-slate-300">Voice</span>
          <div className="flex gap-2">
            <button type="button" onClick={autoVoice} disabled={!script.trim()} className={`${button} border border-slate-700 text-sm hover:border-slate-500`} title="Find the script's language and pick a voice">
              ✨ Auto
            </button>
            <button type="button" onClick={() => setPicking(true)} className={`${button} bg-sky-600 text-sm hover:bg-sky-500`}>
              Change voice…
            </button>
          </div>
        </div>
        <VoiceRow voice={chosen} />
        {autoNote && <p className="mt-2 text-xs text-emerald-300">✓ {autoNote}</p>}
        <div className="mt-3 flex flex-wrap gap-4">
          <label className="flex items-center gap-2 text-sm text-slate-400">
            Speed
            <select value={rate} onChange={(e) => setRate(e.target.value)} className={input}>
              {SPEEDS.map((s) => (
                <option key={s} value={s}>
                  {s === "+0%" ? "Normal" : s}
                </option>
              ))}
            </select>
          </label>
          {chosen.provider !== "elevenlabs" && (
            <label className="flex items-center gap-2 text-sm text-slate-400">
              Pitch
              <select value={pitch} onChange={(e) => setPitch(e.target.value)} className={input}>
                {Object.entries(PITCHES).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
      </div>
      {picking && (
        <Modal title="Choose a voice" subtitle="Listen with ▶, then press Use." onClose={() => setPicking(false)} wide>
          <VoiceBrowser
            voices={voices}
            selectedId={voice}
            initialLanguage={chosen.language.split(" (")[0]}
            onSelect={(v) => {
              setVoice(v.id);
              setPicking(false);
            }}
          />
        </Modal>
      )}

      <div className="mt-4 flex flex-wrap gap-3">
        <button onClick={saveScript} disabled={!!busy || !sceneCount} className={`${button} border border-slate-700 hover:border-slate-500`}>
          Save script
        </button>
        <button onClick={generate} disabled={!!busy || !sceneCount} className={`${button} bg-emerald-600 hover:bg-emerald-500`}>
          🎙 Generate voiceover
        </button>
      </div>

      {busy && <p className="mt-3 text-sm text-sky-300">{busy}</p>}
      {error && <p className="mt-3 text-sm text-red-400">{error}</p>}

      {project.audio && (
        <div className="mt-6">
          <p className="text-sm text-slate-400">
            Voiceover · {formatTime(project.audio_duration ?? 0)} · {project.audio}
          </p>
          {/* the ?v= part makes the browser load the new file after re-generating */}
          <audio
            controls
            src={`/api/projects/${project.slug}/files/${project.audio}?v=${project.updated_at}`}
            className="mt-2 w-full"
          />
        </div>
      )}

      <details className="mt-6 text-sm">
        <summary className="cursor-pointer text-slate-400">Or type the path of a voiceover file</summary>
        <div className="mt-3 flex flex-wrap gap-3">
          <input
            value={audioPath}
            onChange={(e) => setAudioPath(e.target.value)}
            placeholder="C:\Users\Arbaa\Downloads\my voiceover.mp3"
            className={`${input} min-w-0 flex-1`}
          />
          <button onClick={importAudio} disabled={!!busy || !audioPath.trim()} className={`${button} bg-sky-600 hover:bg-sky-500`}>
            Use this file
          </button>
        </div>
      </details>
    </section>
  );
}
