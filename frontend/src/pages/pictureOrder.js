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
