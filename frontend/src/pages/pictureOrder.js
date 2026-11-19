// Pictures from Whisk & co: named 1.png, 2.png… (or "scene 3") go in number order;
// anything else in the order they were downloaded.
const NUMBERED = /^(?:scene|image|picture|img)?[\s_-]*(\d{1,4})(?:\s*\(\d+\))?$/i;
export function sortPictures(files) {
  const stem = (f) => f.name.replace(/\.[^.]+$/, "");
  if (files.every((f) => NUMBERED.test(stem(f)))) {
    return [...files].sort((a, b) => Number(NUMBERED.exec(stem(a))[1]) - Number(NUMBERED.exec(stem(b))[1]));
  }
  return [...files].sort((a, b) => a.lastModified - b.lastModified);
}

// How many prompts a pasted list holds (numbered lines, or paragraphs, or lines): the
// server reads it the same way, this is only for the button's label.
export function parsePromptCount(text) {
  const numbered = text.split(/\r?\n/).filter((l) => /^\s*[*_#>\-\s]*(?:scene|prompt|image|picture|shot)?\s*#?\s*\d{1,4}\s*[.):\-\u2013\u2014]\s*\S/i.test(l));
  if (numbered.length) return numbered.length;
  const blocks = text.split(/\n\s*\n/).filter((b) => b.trim());
  return blocks.length === 1 ? blocks[0].split("\n").filter((l) => l.trim()).length : blocks.length;
}
