// Read scene times from a timestamps file or pasted text: one time per line, or a
// subtitle file (.srt / .vtt: each block's start time). Lines without a time are skipped.
//   0:06   1:13.5   00:01:02,500   1:02:03   "Scene 2 - 0:06 - The Romans…"   "0:00 - 0:06"   12.5s

const CLOCK = /(?<!\d)(\d{1,2}:)?(\d{1,3}):(\d{2})(?:[.,](\d{1,3}))?(?!\d)/;
const SECONDS = /^\s*(\d+(?:[.,]\d+)?)\s*s?\s*$/i;

export function readTime(text) {
  const clock = CLOCK.exec(text);
  if (clock) {
    const [, hours, minutes, seconds, fraction] = clock;
    if (Number(seconds) >= 60) return null;
    const value = Number(hours ? hours.slice(0, -1) : 0) * 3600 + Number(minutes) * 60 + Number(seconds);
    return value + (fraction ? Number(`0.${fraction}`) : 0);
  }
  const plain = SECONDS.exec(text);
  return plain ? Number(plain[1].replace(",", ".")) : null;
}

export function readTimestamps(text) {
  const lines = text.replace(/^﻿/, "").split(/\r?\n/);
  const subtitles = lines.some((line) => line.includes("-->"));
  const times = [];
  for (const line of lines) {
    if (subtitles && !line.includes("-->")) continue; // block numbers and words
    const time = readTime(subtitles ? line.split("-->")[0] : line);
    if (time !== null) times.push(Math.round(time * 1000) / 1000);
  }
  return times;
}
