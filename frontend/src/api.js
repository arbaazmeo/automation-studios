// "No space left on device" anywhere (a render, an upload, a voiceover): one clear
// pop-up explains it (StorageAlert in the page frame listens for this event).
const FULL = /no space left on device|not enough free space|drive of .* is full|disk (is )?full/i;
export function reportDiskFull(message) {
  window.dispatchEvent(new CustomEvent("studio:disk-full", { detail: { message } }));
}

// The server answers in JSON; a plain-text answer (a crash, a proxy) is shown as it is
async function answer(res) {
  const text = await res.text().catch(() => "");
  try {
    return JSON.parse(text);
  } catch {
    return text.trim() ? { detail: text.trim().slice(0, 300) } : null;
  }
}

function failure(res, data, fallback) {
  const detail = data?.detail;
  const err = new Error(typeof detail === "string" ? detail : `${fallback} (${res.status})`);
  err.status = res.status;
  if (res.status === 507 || FULL.test(err.message)) {
    err.diskFull = true;
    reportDiskFull(err.message);
  }
  return err;
}

// Small helper for talking to the Python server.
// Throws an Error with the server's message if something goes wrong.
export async function api(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const data = await answer(res);
  if (!res.ok) throw failure(res, data, "Request failed");
  return data;
}

// 73.5 → "1:13.5", 6 → "0:06" (rounded to tenths of a second)
export function formatTime(seconds) {
  const tenths = Math.round(seconds * 10);
  const minutes = Math.floor(tenths / 600);
  const rest = (tenths - minutes * 600) / 10;
  const text = rest % 1 ? rest.toFixed(1) : String(rest);
  return `${minutes}:${text.padStart(rest % 1 ? 4 : 2, "0")}`;
}

// Send files from the browser to the server (Browse buttons, drag & drop)
export async function upload(path, files, fields = {}) {
  const form = new FormData();
  const field = fields.fieldName ?? "files";
  for (const file of files) {
    // Folder uploads know each file's path inside the folder; keep it for the server
    form.append(field, file, file.webkitRelativePath || file.name);
  }
  for (const [key, value] of Object.entries(fields)) {
    if (key !== "fieldName") form.append(key, value);
  }
  const res = await fetch(`/api${path}`, { method: "POST", body: form });
  const data = await answer(res);
  if (!res.ok) throw failure(res, data, "Upload failed");
  return data;
}

// 62.4 → "00:01:02:12" (hours:minutes:seconds:frames). Always the same width, so
// nothing next to it jumps around while the video plays.
export function timecode(seconds, fps = 30) {
  const totalFrames = Math.max(0, Math.round(seconds * fps));
  const f = totalFrames % fps;
  const s = Math.floor(totalFrames / fps);
  const pad = (n) => String(n).padStart(2, "0");
  return `${pad(Math.floor(s / 3600))}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}:${pad(f)}`;
}

// 1_500_000_000 → "1.5 GB"
export function niceSize(bytes) {
  if (bytes == null) return "?";
  for (const [unit, size] of [["GB", 1e9], ["MB", 1e6], ["KB", 1e3]]) if (bytes >= size) return `${(bytes / size).toFixed(1)} ${unit}`;
  return `${bytes} bytes`;
}
