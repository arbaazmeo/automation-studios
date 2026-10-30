// The pop-up shown whenever the computer's drive is full ("No space left on device"),
// wherever it happens: a render, an upload, a voiceover. Explains it in plain words.
import { useEffect, useState } from "react";

import { Button, Modal } from "./ui.jsx";

export default function StorageAlert() {
  const [message, setMessage] = useState(null);
  useEffect(() => {
    const show = (e) => setMessage(e.detail?.message || "The drive is full.");
    window.addEventListener("studio:disk-full", show);
    return () => window.removeEventListener("studio:disk-full", show);
  }, []);
  if (!message) return null;
  const close = () => setMessage(null);
  return (
    <Modal title="💾 Your drive is full" subtitle="The video couldn't be saved: there isn't enough free space." onClose={close}>
      <p className="rounded-lg border border-red-500/40 bg-red-500/10 px-3 py-2 text-sm text-red-200">{message}</p>
      <h3 className="mt-5 text-sm font-semibold">How to fix it (any one is enough)</h3>
      <ol className="mt-2 list-decimal space-y-2 pl-5 text-sm text-slate-300">
        <li>
          <b>Save the video on another drive.</b> In the Export step, click <b>Browse…</b> next to “Save to” and pick a folder on a drive with
          more space (for example <code>D:\Videos</code> or a USB drive).
        </li>
        <li>
          <b>Delete old videos you don't need.</b> The Export step lists every finished video with its size; 🗑 deletes one.
        </li>
        <li>
          <b>Free up space in Windows:</b> empty the Recycle Bin, then Settings → System → Storage → Temporary files → Remove files.
        </li>
        <li>
          <b>Make a Preview (480p) first:</b> it needs about a fifth of the space of the final 1080p video.
        </li>
      </ol>
      <p className="mt-4 text-xs text-slate-500">Nothing half-finished was kept, so no space is wasted. When there's room again, just click Render once more.</p>
      <div className="mt-5 flex justify-end">
        <Button variant="primary" onClick={close}>
          OK
        </Button>
      </div>
    </Modal>
  );
}
