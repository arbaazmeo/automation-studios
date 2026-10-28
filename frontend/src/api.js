// Small helper for talking to the Python server.
// Throws an Error with the server's message if something goes wrong.
export async function api(path, options = {}) {
  const res = await fetch(`/api${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options,
    body: options.body ? JSON.stringify(options.body) : undefined,
  });
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : `Request failed (${res.status})`);
  }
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
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : `Upload failed (${res.status})`);
  }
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
