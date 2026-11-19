// Turn what you typed into queue items.

// One topic per line ("1. Why…" and "- Why…" numbering is dropped)
export function parseTopics(text) {
  return text
    .split(/\r?\n/)
    .map((line) => line.replace(/^\s*(?:[-*•]|\d+[.)])\s+/, "").trim())
    .filter((line) => line.length >= 3)
    .map((topic) => ({ topic }));
}

// Scripts pasted in one box, separated by a line of dashes (---)
export function parseScripts(text) {
  return text
    .split(/^\s*-{3,}\s*$/m)
    .map((block) => block.trim())
    .filter(Boolean)
    .map((script) => ({ script, title: "" }));
}

// "why-romans-ate-mice.txt" → "why romans ate mice"
export function titleFromFile(name) {
  return name.replace(/\.[^.]+$/, "").replace(/[-_]+/g, " ").trim();
}
