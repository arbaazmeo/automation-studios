// Settings → Voice check: paste the text of a scene that won't speak and see exactly what
// Microsoft's voice service does with it, request by request. Nothing is saved to a project.
import { useState } from "react";

import { api } from "../api.js";
import { Badge, Button, Card, Notice, input, useTask } from "./ui.jsx";

export default function VoiceCheckCard() {
  const [voice, setVoice] = useState("en-US-GuyNeural");
  const [text, setText] = useState("");
  const [result, setResult] = useState(null);
  const { busy, error, run } = useTask();

  const check = () =>
    run("Checking… (long texts can take a minute)", async () => {
      setResult(null);
      setResult(await api("/voices/check", { method: "POST", body: { voice: voice.trim(), text } }));
    });

  return (
    <Card
      title="Voice check"
      subtitle="A scene won't speak? Paste its text here. The text is sent to the voice service and cut at sentence ends if needed, so you can see which sentence it refuses. Nothing is saved; Microsoft voices need no key."
    >
      <div className="grid gap-3">
        <label className="block text-xs text-slate-400">
          Voice
          <input value={voice} onChange={(e) => setVoice(e.target.value)} className={`${input} mt-1 w-full font-mono`} />
        </label>
        <label className="block text-xs text-slate-400">
          Text
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={5} maxLength={6000} className={`${input} mt-1 w-full`} placeholder="Paste the narration of the scene that fails" />
        </label>
        <div>
          <Button size="sm" onClick={check} disabled={!!busy || !text.trim() || !voice.trim()}>{busy || "Check this text"}</Button>
        </div>
        {error && <Notice tone="error">{error}</Notice>}
        {result && (
          <div className="grid gap-2 text-sm">
            {result.ok ? (
              <Notice tone="ok">It speaks: {result.seconds ? `${result.seconds} seconds of audio` : "audio was made"}{result.fragments.length > 1 ? `, in ${result.fragments.filter((f) => f.ok).length} parts` : ""}.</Notice>
            ) : (
              <Notice tone="warn">{result.problem}</Notice>
            )}
            {result.fragments.length > 0 && (
              <ul className="grid gap-1">
                {result.fragments.map((f, i) => (
                  <li key={i} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-800 px-3 py-1.5 text-xs">
                    <Badge tone={f.ok ? "green" : "amber"}>{f.ok ? "spoken" : "no audio"}</Badge>
                    <span className="text-slate-400">{f.chars} characters · {f.attempts} {f.attempts === 1 ? "try" : "tries"}</span>
                    {f.note && <span className="text-slate-500">{f.note}</span>}
                    <span className="truncate font-mono text-slate-500">“{f.text}”</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
