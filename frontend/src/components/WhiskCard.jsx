// Settings → Google Whisk: use the browser extension so every picture is made in the
// user's own Whisk (their own Google sign-in and plan).
import { useCallback, useEffect, useState } from "react";

import { api } from "../api.js";
import { Badge, Card, Notice, useTask } from "./ui.jsx";

export default function WhiskCard() {
  const [status, setStatus] = useState(null);
  const { error, run } = useTask();
  const refresh = useCallback(() => api("/whisk/status").then(setStatus).catch(() => {}), []);
  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, [refresh]);

  if (!status) return null;
  const toggle = async (enabled) => {
    const next = await run("", () => api("/whisk/enabled", { method: "PUT", body: { enabled } }));
    if (next) setStatus(next);
  };
  return (
    <Card
      title="🌸 Google Whisk (browser extension)"
      subtitle="Make every picture in your own Whisk, with your own Google sign-in and plan. Works in Image Studio and in Batch & Autopilot."
      actions={
        <label className="flex cursor-pointer items-center gap-2 text-sm font-medium">
          <input type="checkbox" role="switch" checked={status.enabled} onChange={(e) => toggle(e.target.checked)} aria-label="Use Whisk for pictures" className="h-5 w-5 accent-fuchsia-500" />
          {status.enabled ? <span className="text-fuchsia-300">Use Whisk</span> : <span className="text-slate-400">Off</span>}
        </label>
      }
    >
      <div className="mb-3 flex flex-wrap items-center gap-2 text-sm">
        <Badge tone={status.connected ? "green" : "slate"}>{status.connected ? "● Extension connected" : "○ Extension not connected"}</Badge>
        {status.working > 0 && <Badge tone="sky">Making a picture…</Badge>}
        {status.pending > 0 && <Badge tone="amber">{status.pending} waiting</Badge>}
        {status.enabled && !status.connected && <span className="text-amber-300">Pictures will fail until it's connected.</span>}
      </div>
      <ol className="list-decimal space-y-1.5 pl-5 text-sm text-slate-300">
        <li>
          Get the extension: <a href="/api/whisk/extension.zip" className="text-sky-400 underline">download the ZIP</a> and unzip it (or use the folder <code className="text-xs">{status.extension_folder}</code>).
        </li>
        <li>
          In Chrome or Edge open <code className="text-xs">chrome://extensions</code>, switch on <b>Developer mode</b>, click <b>Load unpacked</b> and choose the extension folder.
        </li>
        <li>
          Open <a href="https://labs.google/fx/tools/whisk" target="_blank" rel="noreferrer" className="text-sky-400 underline">labs.google/fx/tools/whisk</a>, sign in to <b>your</b> Google account and <b>keep that tab open</b>.
        </li>
        <li>This page shows “Extension connected”. Switch on <b>Use Whisk</b> above.</li>
      </ol>
      <p className="mt-3 text-xs text-slate-500">
        While it's on, Whisk makes <b>all</b> pictures (nothing else is used as a backup) and uses your own Whisk allowance. The extension types each prompt into Whisk and
        saves the picture it makes, one at a time. If a picture fails, open the extension's popup → Advanced → “Check the Whisk page”.
      </p>
      <div className="mt-3"><Notice tone="warn">Whisk has no official connection for other apps, so this is unofficial: Google's terms may not allow automating it, and Google can change the page at any time (the extension may then need an update). Use it only with your own account, at your own risk.</Notice></div>
      {error && <div className="mt-3"><Notice tone="error">{error}</Notice></div>}
    </Card>
  );
}
