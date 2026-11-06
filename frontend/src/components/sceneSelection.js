// "2-5, 8, 10-" → scene indexes (0-based) for scenes 2,3,4,5,8,10…last. Scene numbers
// start at 1 as on screen. Returns null when the text can't be read.
export function parseScenes(text, count) {
  const chosen = new Set();
  for (const part of text.split(/[,;\s]+/).filter(Boolean)) {
    const range = /^(\d+)?\s*[-–]\s*(\d+)?$/.exec(part);
    const one = /^\d+$/.test(part);
    if (!range && !one) return null;
    const from = one ? Number(part) : Number(range[1] ?? 1);
    const to = one ? Number(part) : Number(range[2] ?? count);
    if (from < 1 || to > count || from > to) return null;
    for (let n = from; n <= to; n++) chosen.add(n - 1);
  }
  return [...chosen].sort((a, b) => a - b);
}

// [1,2,3,5,7,8] → "2-4, 6, 8-9" (scene numbers, as on screen)
export function describeScenes(indexes) {
  const parts = [];
  let start = null;
  indexes.forEach((i, k) => {
    if (start === null) start = i;
    if (indexes[k + 1] !== i + 1) {
      parts.push(start === i ? `${i + 1}` : `${start + 1}-${i + 1}`);
      start = null;
    }
  });
  return parts.join(", ");
}
