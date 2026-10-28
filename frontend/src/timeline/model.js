// The timeline's rules, as plain functions (no React), so they're easy to test.
//
// A "doc" is the part of a project the timeline edits:
//   { scenes: [...], clips: [...], lines: [{ id, words: [{ text, start, end }] }], voiceVolume }
// Every function returns a NEW doc (or null if the edit isn't possible) and never
// changes the one it was given. That's what makes undo/redo simple.

export const MIN_SCENE = 0.2; // same rule as studio/timeline.py
export const MIN_CLIP = 0.1;
export const MIN_LINE = 0.15;

const round = (x) => Math.round(x * 1000) / 1000;
const clamp = (x, lo, hi) => Math.min(hi, Math.max(lo, x));
let counter = 0;
export const newId = () => `${Date.now().toString(36)}${(counter++).toString(36)}`.slice(-10);

// ------------------------------------------------------------------ scenes

export function sceneSpans(scenes, total) {
  return scenes.map((s, i) => ({ index: i, start: i === 0 ? 0 : s.start, end: scenes[i + 1]?.start ?? total }));
}

export function sceneAt(scenes, t) {
  let found = 0;
  scenes.forEach((s, i) => {
    if (s.start <= t + 1e-9) found = i;
  });
  return found;
}

// Move the cut between scene index-1 and scene index (dragging an edge)
export function moveCut(doc, index, time, total) {
  if (index < 1 || index >= doc.scenes.length) return null;
  const lo = doc.scenes[index - 1].start + MIN_SCENE;
  const hi = (doc.scenes[index + 1]?.start ?? total) - MIN_SCENE;
  if (hi < lo) return null;
  const scenes = doc.scenes.map((s, i) => (i === index ? { ...s, start: round(clamp(time, lo, hi)) } : s));
  return { ...doc, scenes };
}

// Swap the pictures of two scenes (dragging a scene onto another). Times, narration
// and transitions stay where they are, because they belong to the voiceover.
export function swapScenes(doc, a, b) {
  if (a === b || !doc.scenes[a] || !doc.scenes[b]) return null;
  const pick = (s) => ({ media: s.media, image_prompt: s.image_prompt, motion: s.motion });
  const scenes = doc.scenes.map((s, i) => (i === a ? { ...s, ...pick(doc.scenes[b]) } : i === b ? { ...s, ...pick(doc.scenes[a]) } : s));
  return { ...doc, scenes };
}

export function splitScene(doc, t, total) {
  const i = sceneAt(doc.scenes, t);
  const start = i === 0 ? 0 : doc.scenes[i].start;
  const end = doc.scenes[i + 1]?.start ?? total;
  if (t - start < MIN_SCENE || end - t < MIN_SCENE) return null;
  const copy = { ...doc.scenes[i], start: round(t), text: "", transition: "cut" };
  const scenes = [...doc.scenes.slice(0, i + 1), copy, ...doc.scenes.slice(i + 1)];
  return { doc: { ...doc, scenes }, index: i + 1 };
}

export function deleteScene(doc, index) {
  if (doc.scenes.length <= 1 || !doc.scenes[index]) return null;
  const scenes = doc.scenes.filter((_, i) => i !== index);
  if (index === 0) scenes[0] = { ...scenes[0], start: 0 };
  return { ...doc, scenes };
}

export function updateScene(doc, index, changes) {
  return { ...doc, scenes: doc.scenes.map((s, i) => (i === index ? { ...s, ...changes } : s)) };
}

// ------------------------------------------------------------------ music & sound clips

// How long a clip plays, the same way studio/mixing.py works it out
export function clipLength(clip, fileDuration, total) {
  const room = total - clip.start;
  if (room <= 0) return 0;
  let length;
  if (clip.loop) length = clip.duration || room;
  else {
    const available = Math.max(0, (fileDuration ?? 0) - clip.offset);
    length = Math.min(clip.duration || available, available);
  }
  return Math.max(0, Math.min(length, room));
}

const findClip = (doc, id) => doc.clips.findIndex((c) => c.id === id);
const replaceClip = (doc, id, clip) => ({ ...doc, clips: doc.clips.map((c) => (c.id === id ? clip : c)) });

export function moveClip(doc, id, start, total) {
  const i = findClip(doc, id);
  if (i < 0) return null;
  return replaceClip(doc, id, { ...doc.clips[i], start: round(clamp(start, 0, Math.max(0, total - MIN_CLIP))) });
}

export function trimClipStart(doc, id, start, fileDuration, total) {
  const i = findClip(doc, id);
  if (i < 0) return null;
  const clip = doc.clips[i];
  const end = clip.start + clipLength(clip, fileDuration, total);
  const lo = Math.max(0, clip.start - clip.offset); // can't start before the file does
  const newStart = clamp(start, lo, end - MIN_CLIP);
  const delta = newStart - clip.start;
  return replaceClip(doc, id, { ...clip, start: round(newStart), offset: round(clip.offset + delta), duration: round(end - newStart) });
}

export function trimClipEnd(doc, id, end, fileDuration, total) {
  const i = findClip(doc, id);
  if (i < 0) return null;
  const clip = doc.clips[i];
  const most = clip.loop ? total - clip.start : Math.min(total - clip.start, (fileDuration ?? 0) - clip.offset);
  const length = clamp(end - clip.start, MIN_CLIP, Math.max(MIN_CLIP, most));
  return replaceClip(doc, id, { ...clip, duration: round(length) });
}

export function splitClip(doc, id, t, fileDuration, total) {
  const i = findClip(doc, id);
  if (i < 0) return null;
  const clip = doc.clips[i];
  const end = clip.start + clipLength(clip, fileDuration, total);
  if (t - clip.start < MIN_CLIP || end - t < MIN_CLIP) return null;
  const first = { ...clip, duration: round(t - clip.start), fade_out: 0 };
  const second = { ...clip, id: newId(), start: round(t), offset: round(clip.offset + (t - clip.start)), duration: round(end - t), fade_in: 0 };
  const clips = [...doc.clips.slice(0, i), first, second, ...doc.clips.slice(i + 1)];
  return { doc: { ...doc, clips }, id: second.id };
}

export function deleteClip(doc, id) {
  if (findClip(doc, id) < 0) return null;
  return { ...doc, clips: doc.clips.filter((c) => c.id !== id) };
}

export function updateClip(doc, id, changes) {
  const i = findClip(doc, id);
  return i < 0 ? null : replaceClip(doc, id, { ...doc.clips[i], ...changes });
}

// ------------------------------------------------------------------ captions

// Same grouping as words_to_lines() in studio/captions.py: up to 8 words, and a
// new line after a sentence ends or the speaker pauses.
export function groupWords(words, maxWords = 8, pause = 0.6) {
  const lines = [];
  let current = [];
  for (const word of [...words].sort((a, b) => a.start - b.start)) {
    const last = current[current.length - 1];
    if (current.length && (current.length >= maxWords || word.start - last.end > pause || /[.!?…।۔]$/.test(last.text))) {
      lines.push(current);
      current = [];
    }
    current.push(word);
  }
  if (current.length) lines.push(current);
  return lines.map((ws) => ({ id: newId(), words: ws.map((w) => ({ ...w })) }));
}

export const lineStart = (line) => line.words[0].start;
export const lineEnd = (line) => line.words[line.words.length - 1].end;
export const lineText = (line) => line.words.map((w) => w.text).join(" ");
export const flattenWords = (lines) => lines.flatMap((l) => l.words);

const findLine = (doc, id) => doc.lines.findIndex((l) => l.id === id);
const replaceLine = (doc, i, line) => ({ ...doc, lines: doc.lines.map((l, j) => (j === i ? line : l)) });

// Put a line's words into [start, end], keeping their rhythm
function stretch(line, start, end) {
  const s0 = lineStart(line);
  const span = lineEnd(line) - s0 || 1;
  const scale = (end - start) / span;
  return { ...line, words: line.words.map((w) => ({ ...w, start: round(start + (w.start - s0) * scale), end: round(start + (w.end - s0) * scale) })) };
}

export function moveLine(doc, id, start, total) {
  const i = findLine(doc, id);
  if (i < 0) return null;
  const line = doc.lines[i];
  const length = lineEnd(line) - lineStart(line);
  const lo = i > 0 ? lineEnd(doc.lines[i - 1]) : 0;
  const hi = (i + 1 < doc.lines.length ? lineStart(doc.lines[i + 1]) : total) - length;
  if (hi < lo) return null;
  const s = clamp(start, lo, hi);
  return replaceLine(doc, i, stretch(line, s, s + length));
}

export function trimLine(doc, id, edge, time, total) {
  const i = findLine(doc, id);
  if (i < 0) return null;
  const line = doc.lines[i];
  let start = lineStart(line);
  let end = lineEnd(line);
  if (edge === "start") start = clamp(time, i > 0 ? lineEnd(doc.lines[i - 1]) : 0, end - MIN_LINE);
  else end = clamp(time, start + MIN_LINE, i + 1 < doc.lines.length ? lineStart(doc.lines[i + 1]) : total);
  return replaceLine(doc, i, stretch(line, start, end));
}

// New text for a line. Same number of words → each keeps its time; otherwise the
// words are spread evenly over the line.
export function setLineText(doc, id, text) {
  const i = findLine(doc, id);
  if (i < 0) return null;
  const line = doc.lines[i];
  const tokens = text.split(/\s+/).filter(Boolean);
  if (!tokens.length) return deleteLine(doc, id);
  if (tokens.length === line.words.length) {
    return replaceLine(doc, i, { ...line, words: line.words.map((w, j) => ({ ...w, text: tokens[j] })) });
  }
  const start = lineStart(line);
  const step = (lineEnd(line) - start) / tokens.length;
  const words = tokens.map((t, j) => ({ text: t, start: round(start + j * step), end: round(start + (j + 1) * step) }));
  return replaceLine(doc, i, { ...line, words });
}

export function splitLine(doc, id, t) {
  const i = findLine(doc, id);
  if (i < 0) return null;
  const line = doc.lines[i];
  const before = line.words.filter((w) => w.start < t);
  const after = line.words.filter((w) => w.start >= t);
  if (!before.length || !after.length) return null;
  const second = { id: newId(), words: after };
  return { doc: { ...doc, lines: [...doc.lines.slice(0, i), { ...line, words: before }, second, ...doc.lines.slice(i + 1)] }, id: second.id };
}

export function deleteLine(doc, id) {
  const i = findLine(doc, id);
  return i < 0 ? null : { ...doc, lines: doc.lines.filter((l) => l.id !== id) };
}

// ------------------------------------------------------------------ snapping & saving

// Pull `time` to the nearest point within `within` seconds. Returns { time, point }.
export function snap(time, points, within) {
  let best = null;
  for (const p of points) {
    if (Math.abs(p - time) <= within && (best === null || Math.abs(p - time) < Math.abs(best - time))) best = p;
  }
  return best === null ? { time, point: null } : { time: best, point: best };
}

// Every edge on the timeline (to snap to), except those of the item being dragged
export function snapPoints(doc, total, playhead, lengthOf, skip = {}) {
  const points = [0, total, playhead];
  doc.scenes.forEach((s, i) => i > 0 && i !== skip.scene && points.push(s.start));
  for (const line of doc.lines) if (line.id !== skip.line) points.push(lineStart(line), lineEnd(line));
  for (const clip of doc.clips) if (clip.id !== skip.clip) points.push(clip.start, clip.start + lengthOf(clip));
  return points;
}

export function fromProject(project, words) {
  return {
    scenes: project.scenes.map((s) => ({ ...s })),
    clips: project.audio_clips.map((c) => ({ ...c })),
    lines: groupWords(words),
    voiceVolume: project.voice_volume,
  };
}

export function toPayload(doc, includeWords) {
  return {
    scenes: doc.scenes,
    audio_clips: doc.clips,
    words: includeWords ? flattenWords(doc.lines) : null,
    voice_volume: doc.voiceVolume,
  };
}
