// The researched-topic handoff, browser side: Competitor Intel leaves a "pending brief" in
// this tab's sessionStorage and the Script Writer picks it up. Nothing here sends anything
// to the server and nothing silently replaces what you typed.
export const PENDING = "studio.pendingBrief";
export const PREVIOUS = "studio.scriptWriter.previousForm";
const MAX_AGE_MS = 24 * 60 * 60 * 1000;

const store = () => {
  try {
    return globalThis.sessionStorage ?? null;
  } catch {
    return null; // (the browser blocks storage)
  }
};

// Keep a brief for the next page. Returns false (so the caller can say so) if it didn't stick.
export function savePending(brief, storage = store(), now = Date.now()) {
  try {
    storage.setItem(PENDING, JSON.stringify({ brief, savedAt: now }));
    return JSON.parse(storage.getItem(PENDING)).brief?.id === brief.id;
  } catch {
    return false;
  }
}

// What is waiting? { state: "none" } (the normal case: nothing to do), or "ready", or
// "unavailable" with a plain-words reason. A record that can't be used is NOT deleted: the
// person dismisses it, so nothing disappears quietly.
export function loadPending(storage = store(), now = Date.now()) {
  let raw;
  try {
    raw = storage ? storage.getItem(PENDING) : null;
  } catch {
    return { state: "unavailable", reason: "Your browser is blocking temporary storage, so the researched topic couldn't be carried over." };
  }
  if (raw == null) return { state: "none" };
  let record;
  try {
    record = JSON.parse(raw);
  } catch {
    return { state: "unavailable", reason: "The researched topic was damaged and can't be read." };
  }
  if (!record || typeof record !== "object" || !record.brief || typeof record.brief.id !== "string" || typeof record.brief.title !== "string") {
    return { state: "unavailable", reason: "The researched topic is incomplete." };
  }
  if (typeof record.savedAt === "number" && now - record.savedAt > MAX_AGE_MS) {
    return { state: "unavailable", reason: "The researched topic is more than a day old. Open it again from Competitor Intel." };
  }
  return { state: "ready", brief: record.brief };
}

export function clearPending(storage = store()) {
  try {
    storage?.removeItem(PENDING);
  } catch {
    // nothing to clear
  }
}

// The form boxes a brief would fill, and which of them already hold something different
// (every box it overwrites is listed: a copy of the form is kept whenever there is one).
const LABELS = { topic: "Topic", audience: "Audience", reference: "Reference", language: "Language", format: "Format", seconds: "Length", tone: "Tone" };
export function conflicts(form, fields) {
  return Object.keys(fields)
    .filter((k) => k in LABELS)
    .filter((k) => {
      const mine = form[k];
      const theirs = fields[k];
      const empty = mine === undefined || mine === null || String(mine).trim() === "";
      return !empty && String(mine) !== String(theirs);
    })
    .map((k) => LABELS[k]);
}

const cap = (text) => (text ? text.charAt(0).toUpperCase() + text.slice(1) : text);

// The new form: only the boxes the brief fills change; Notes and everything else stay.
export function applyFields(form, fields) {
  const next = { ...form };
  for (const key of Object.keys(LABELS)) if (key in fields) next[key] = key === "tone" ? cap(fields[key]) : fields[key];
  return next;
}

// One level of "undo": the form as it was before a brief replaced anything.
export function rememberPrevious(form, storage = globalThis.localStorage) {
  try {
    storage.setItem(PREVIOUS, JSON.stringify(form));
    return true;
  } catch {
    return false;
  }
}
export function previousForm(storage = globalThis.localStorage) {
  try {
    return JSON.parse(storage.getItem(PREVIOUS) || "null");
  } catch {
    return null;
  }
}
export function forgetPrevious(storage = globalThis.localStorage) {
  try {
    storage.removeItem(PREVIOUS);
  } catch {
    // nothing to forget
  }
}
