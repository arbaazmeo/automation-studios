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
  for (const o of doc.overlays ?? []) if (o.id !== skip.overlay) points.push(o.start, o.start + o.duration);
  for (const e of doc.effects ?? []) if (e.id !== skip.effect) points.push(e.start, e.start + e.duration);
  for (const t of doc.texts ?? []) if (t.id !== skip.text) points.push(t.start, t.start + t.duration);
  doc.scenes.forEach((s, i) => i > 0 && i !== skip.scene && points.push(s.start));
  for (const line of doc.lines) if (line.id !== skip.line) points.push(lineStart(line), lineEnd(line));
  for (const clip of doc.clips) if (clip.id !== skip.clip) points.push(clip.start, clip.start + lengthOf(clip));
  return points;
}

export function fromProject(project, words) {
  return {
    scenes: project.scenes.map((s) => ({ ...s })),
    clips: project.audio_clips.map((c) => ({ ...c })),
    overlays: (project.overlays ?? []).map((o) => structuredClone(o)),
    effects: (project.effects ?? []).map((e) => ({ ...e })),
    texts: (project.texts ?? []).map((t) => structuredClone(t)),
    lines: groupWords(words),
    voiceVolume: project.voice_volume,
    captions: structuredClone(project.captions),
    voiceStart: project.voice_start ?? 0,
    hidden: [...(project.hidden_tracks ?? [])],
    fx: [...(project.fx ?? [])],
    stylePreset: project.style_preset ?? "",
  };
}

export function toPayload(doc, includeWords) {
  return {
    scenes: doc.scenes,
    audio_clips: doc.clips,
    overlays: doc.overlays,
    effects: doc.effects ?? [],
    texts: doc.texts ?? [],
    words: includeWords ? flattenWords(doc.lines) : null,
    voice_volume: doc.voiceVolume,
    captions: doc.captions ?? null,
    voice_start: doc.voiceStart ?? 0,
    hidden_tracks: doc.hidden ?? [],
    fx: doc.fx ?? null,
    style_preset: doc.stylePreset ?? null,
  };
}

// ------------------------------------------------------------------ overlays

const VIDEO_FILE = /\.(mp4|mov|mkv|webm|m4v)$/i;
export const isVideo = (path) => VIDEO_FILE.test(path ?? "");

const findOverlay = (doc, id) => doc.overlays.findIndex((o) => o.id === id);
const replaceOverlay = (doc, id, overlay) => ({ ...doc, overlays: doc.overlays.map((o) => (o.id === id ? overlay : o)) });

export const overlayEnd = (o) => o.start + o.duration;

// The lowest layer with room at [start, end): new overlays don't hide each other by accident
export function freeLayer(overlays, start, end, skip) {
  for (let layer = 0; layer < 20; layer++) {
    if (!overlays.some((o) => o.id !== skip && o.layer === layer && o.start < end && overlayEnd(o) > start)) return layer;
  }
  return 19;
}

export function addOverlay(doc, media, start, total, fileDuration, defaults) {
  const length = Math.min(isVideo(media) ? fileDuration || 3 : 3, Math.max(MIN_CLIP, total - start));
  const overlay = {
    id: newId(),
    media,
    start: round(Math.max(0, Math.min(start, total - MIN_CLIP))),
    duration: round(length),
    offset: 0,
    layer: 0,
    visual: structuredClone(defaults),
  };
  overlay.layer = freeLayer(doc.overlays, overlay.start, overlay.start + overlay.duration);
  return { doc: { ...doc, overlays: [...doc.overlays, overlay] }, id: overlay.id };
}

export function moveOverlay(doc, id, start, total) {
  const i = findOverlay(doc, id);
  if (i < 0) return null;
  const o = doc.overlays[i];
  return replaceOverlay(doc, id, { ...o, start: round(clamp(start, 0, Math.max(0, total - MIN_CLIP))) });
}

export function trimOverlayStart(doc, id, start, fileDuration) {
  const i = findOverlay(doc, id);
  if (i < 0) return null;
  const o = doc.overlays[i];
  const end = overlayEnd(o);
  const lo = isVideo(o.media) ? Math.max(0, o.start - o.offset / (o.speed ?? 1)) : 0;
  const s = clamp(start, lo, end - MIN_CLIP);
  const offset = isVideo(o.media) ? round(o.offset + (s - o.start) * (o.speed ?? 1)) : 0;
  return replaceOverlay(doc, id, { ...o, start: round(s), duration: round(end - s), offset });
}

export function trimOverlayEnd(doc, id, end, fileDuration, total) {
  const i = findOverlay(doc, id);
  if (i < 0) return null;
  const o = doc.overlays[i];
  let most = total - o.start;
  if (isVideo(o.media) && fileDuration) most = Math.min(most, (fileDuration - o.offset) / (o.speed ?? 1));
  return replaceOverlay(doc, id, { ...o, duration: round(clamp(end - o.start, MIN_CLIP, Math.max(MIN_CLIP, most))) });
}

export function splitOverlay(doc, id, t) {
  const i = findOverlay(doc, id);
  if (i < 0) return null;
  const o = doc.overlays[i];
  if (t - o.start < MIN_CLIP || overlayEnd(o) - t < MIN_CLIP) return null;
  const first = { ...o, duration: round(t - o.start) };
  const second = {
    ...structuredClone(o),
    id: newId(),
    start: round(t),
    duration: round(overlayEnd(o) - t),
    offset: isVideo(o.media) ? round(o.offset + (t - o.start) * (o.speed ?? 1)) : 0,
  };
  const overlays = [...doc.overlays.slice(0, i), first, second, ...doc.overlays.slice(i + 1)];
  return { doc: { ...doc, overlays }, id: second.id };
}

export function deleteOverlay(doc, id) {
  return findOverlay(doc, id) < 0 ? null : { ...doc, overlays: doc.overlays.filter((o) => o.id !== id) };
}

export function updateOverlay(doc, id, changes) {
  const i = findOverlay(doc, id);
  return i < 0 ? null : replaceOverlay(doc, id, { ...doc.overlays[i], ...changes });
}

// ------------------------------------------------------------------ track order

export const BASE_TRACKS = ["captions", "text", "effects", "overlays", "picture", "voice", "music", "sfx"];

// A saved order (from an older version, or with names missing) → a complete one
export function completeOrder(saved) {
  const known = (saved ?? []).filter((t, i, all) => BASE_TRACKS.includes(t) && all.indexOf(t) === i);
  return [...known, ...BASE_TRACKS.filter((t) => !known.includes(t))];
}

export function moveTrack(order, track, to) {
  const from = order.indexOf(track);
  if (from < 0 || to < 0 || to >= order.length || from === to) return order;
  const next = order.filter((t) => t !== track);
  next.splice(to, 0, track);
  return next;
}

// ------------------------------------------------------------------ caption looks

// Drop "use the style's choice" values (null / undefined) from a set of changes
export function cleanLook(look) {
  const out = {};
  for (const [k, v] of Object.entries(look ?? {})) if (v !== null && v !== undefined) out[k] = v;
  return Object.keys(out).length ? out : null;
}

// Change the look of all captions (scope "all") or of one caption (scope "this")
export function setCaptionLook(doc, changes, scope, lineId) {
  if (scope === "all") {
    const custom = cleanLook({ ...doc.captions.custom, ...changes }) ?? {};
    return { ...doc, captions: { ...doc.captions, custom } };
  }
  const i = findLine(doc, lineId);
  if (i < 0) return null;
  const line = doc.lines[i];
  const words = line.words.map((w) => ({ ...w, look: cleanLook({ ...w.look, ...changes }) }));
  return replaceLine(doc, i, { ...line, words });
}

// Forget a caption's own look (it goes back to looking like the others)
export function resetCaptionLook(doc, lineId) {
  const i = findLine(doc, lineId);
  if (i < 0) return null;
  const line = doc.lines[i];
  return replaceLine(doc, i, { ...line, words: line.words.map((w) => ({ ...w, look: null })) });
}

export function setWordLook(doc, lineId, index, changes) {
  const i = findLine(doc, lineId);
  if (i < 0 || !doc.lines[i].words[index]) return null;
  const line = doc.lines[i];
  const words = line.words.map((w, j) => (j === index ? { ...w, word_look: changes === null ? null : cleanLook({ ...w.word_look, ...changes }) } : w));
  return replaceLine(doc, i, { ...line, words });
}

// ------------------------------------------------------------------ video effects

const findEffect = (doc, id) => doc.effects.findIndex((e) => e.id === id);
const replaceEffect = (doc, id, effect) => ({ ...doc, effects: doc.effects.map((e) => (e.id === id ? effect : e)) });

export function addEffect(doc, kind, start, total, duration = 2, intensity = 60) {
  const s = round(Math.max(0, Math.min(start, total - MIN_CLIP)));
  const effect = { id: newId(), kind, start: s, duration: round(Math.max(MIN_CLIP, Math.min(duration, total - s))), intensity, lane: 0 };
  // effects can be stacked: a second one at the same time goes on the next free lane
  effect.lane = freeLane(doc.effects, effect.start, effect.start + effect.duration);
  return { doc: { ...doc, effects: [...doc.effects, effect] }, id: effect.id };
}

export function moveEffect(doc, id, start, total) {
  const i = findEffect(doc, id);
  if (i < 0) return null;
  const e = doc.effects[i];
  return replaceEffect(doc, id, { ...e, start: round(clamp(start, 0, Math.max(0, total - MIN_CLIP))) });
}

export function trimEffectStart(doc, id, start) {
  const i = findEffect(doc, id);
  if (i < 0) return null;
  const e = doc.effects[i];
  const end = e.start + e.duration;
  const s = clamp(start, 0, end - MIN_CLIP);
  return replaceEffect(doc, id, { ...e, start: round(s), duration: round(end - s) });
}

export function trimEffectEnd(doc, id, end, total) {
  const i = findEffect(doc, id);
  if (i < 0) return null;
  const e = doc.effects[i];
  return replaceEffect(doc, id, { ...e, duration: round(clamp(end - e.start, MIN_CLIP, Math.max(MIN_CLIP, total - e.start))) });
}

export function splitEffect(doc, id, t) {
  const i = findEffect(doc, id);
  if (i < 0) return null;
  const e = doc.effects[i];
  if (t - e.start < MIN_CLIP || e.start + e.duration - t < MIN_CLIP) return null;
  const second = { ...e, id: newId(), start: round(t), duration: round(e.start + e.duration - t) };
  const effects = [...doc.effects.slice(0, i), { ...e, duration: round(t - e.start) }, second, ...doc.effects.slice(i + 1)];
  return { doc: { ...doc, effects }, id: second.id };
}

export function deleteEffect(doc, id) {
  return findEffect(doc, id) < 0 ? null : { ...doc, effects: doc.effects.filter((e) => e.id !== id) };
}

export function updateEffect(doc, id, changes) {
  const i = findEffect(doc, id);
  return i < 0 ? null : replaceEffect(doc, id, { ...doc.effects[i], ...changes });
}

// Put one transition on every cut (index > 0), or on one scene
export function setTransition(doc, name, index = null) {
  return { ...doc, scenes: doc.scenes.map((s, i) => (i > 0 && (index === null || i === index) ? { ...s, transition: name } : s)) };
}

// ------------------------------------------------------------------ voice, hidden tracks, lanes

// Move the voiceover; its captions move with it (they are its words)
export function moveVoice(doc, start) {
  const next = round(Math.max(0, start));
  const delta = next - (doc.voiceStart ?? 0);
  if (!delta) return doc;
  const shift = (w) => ({ ...w, start: round(Math.max(0, w.start + delta)), end: round(Math.max(0, w.end + delta)) });
  return { ...doc, voiceStart: next, lines: doc.lines.map((l) => ({ ...l, words: l.words.map(shift) })) };
}

// Hide (or mute) a track; hidden tracks are left out of the exported video too
export function toggleHidden(doc, track) {
  const hidden = doc.hidden ?? [];
  return { ...doc, hidden: hidden.includes(track) ? hidden.filter((t) => t !== track) : [...hidden, track] };
}

export const AUDIO_TRACKS = ["voice", "music", "sfx"];

// ------------------------------------------------------------------ text clips

const findText = (doc, id) => doc.texts.findIndex((t) => t.id === id);
const replaceText = (doc, id, text) => ({ ...doc, texts: doc.texts.map((t) => (t.id === id ? text : t)) });

export function addText(doc, template, start, total, text = "Your text here") {
  const s = round(Math.max(0, Math.min(start, total - MIN_CLIP)));
  const clip = { id: newId(), text, start: s, duration: round(Math.max(MIN_CLIP, Math.min(3, total - s))), lane: 0, template, look: {} };
  clip.lane = freeLane(doc.texts, clip.start, clip.start + clip.duration);
  return { doc: { ...doc, texts: [...doc.texts, clip] }, id: clip.id };
}

export function moveText(doc, id, start, total) {
  const i = findText(doc, id);
  return i < 0 ? null : replaceText(doc, id, { ...doc.texts[i], start: round(clamp(start, 0, Math.max(0, total - MIN_CLIP))) });
}

export function trimTextStart(doc, id, start) {
  const i = findText(doc, id);
  if (i < 0) return null;
  const t = doc.texts[i];
  const end = t.start + t.duration;
  const s = clamp(start, 0, end - MIN_CLIP);
  return replaceText(doc, id, { ...t, start: round(s), duration: round(end - s) });
}

export function trimTextEnd(doc, id, end, total) {
  const i = findText(doc, id);
  if (i < 0) return null;
  const t = doc.texts[i];
  return replaceText(doc, id, { ...t, duration: round(clamp(end - t.start, MIN_CLIP, Math.max(MIN_CLIP, total - t.start))) });
}

export function splitText(doc, id, at) {
  const i = findText(doc, id);
  if (i < 0) return null;
  const t = doc.texts[i];
  if (at - t.start < MIN_CLIP || t.start + t.duration - at < MIN_CLIP) return null;
  const second = { ...structuredClone(t), id: newId(), start: round(at), duration: round(t.start + t.duration - at) };
  const texts = [...doc.texts.slice(0, i), { ...t, duration: round(at - t.start) }, second, ...doc.texts.slice(i + 1)];
  return { doc: { ...doc, texts }, id: second.id };
}

export function deleteText(doc, id) {
  return findText(doc, id) < 0 ? null : { ...doc, texts: doc.texts.filter((t) => t.id !== id) };
}

export function updateText(doc, id, changes) {
  const i = findText(doc, id);
  return i < 0 ? null : replaceText(doc, id, { ...doc.texts[i], ...changes });
}

// Change a text's look: null removes a change (back to the template)
export function setTextLook(doc, id, changes) {
  const i = findText(doc, id);
  if (i < 0) return null;
  return replaceText(doc, id, { ...doc.texts[i], look: cleanLook({ ...doc.texts[i].look, ...changes }) ?? {} });
}

// ------------------------------------------------------------------ lanes: stacking at one time

// Effects, texts, stickers/overlays and sounds can play at the same time, each on its own
// lane (row). Two things never share a lane at the same moment, like in CapCut.
// `len` gives an item's length (sound clips work theirs out from the file).
const MAX_LANES = 20;
const laneOf = (item, key) => item[key] ?? 0;
const ownLength = (o) => o.duration;
const clash = (items, lane, start, end, skip, key, len) =>
  items.some((o) => o.id !== skip && laneOf(o, key) === lane && o.start < end - 0.001 && o.start + len(o) > start + 0.001);

// The lowest lane with room at [start, end)
export function freeLane(items, start, end, skip = null, key = "lane", len = ownLength) {
  for (let lane = 0; lane < MAX_LANES; lane++) if (!clash(items, lane, start, end, skip, key, len)) return lane;
  return MAX_LANES - 1;
}

// After a drop or a trim: if the item now covers another on its lane, move it to the
// nearest lane with room. `group` is "effects", "texts", "overlays" or "clips".
export function settleLane(doc, group, id, len = ownLength) {
  const items = doc[group];
  const item = items?.find((o) => o.id === id);
  if (!item) return doc;
  const key = group === "overlays" ? "layer" : "lane";
  const neighbours = group === "clips" ? items.filter((c) => c.kind === item.kind) : items;
  const start = item.start;
  const end = start + len(item);
  const here = laneOf(item, key);
  for (let step = 0; step < MAX_LANES; step++) {
    for (const lane of step ? [here + step, here - step] : [here]) {
      if (lane < 0 || lane >= MAX_LANES || clash(neighbours, lane, start, end, id, key, len)) continue;
      return lane === here ? doc : { ...doc, [group]: items.map((o) => (o.id === id ? { ...o, [key]: lane } : o)) };
    }
  }
  return doc;
}

// ------------------------------------------------------------------ style & themes

// A theme sets the whole video's look at once: transition and camera motion for every
// scene, the colour look (FX) and the caption style (same as PATCH /style with a template).
export function applyTheme(doc, theme) {
  return {
    ...doc,
    scenes: doc.scenes.map((s) => ({ ...s, transition: theme.transition, motion: theme.motion })),
    fx: [...theme.fx],
    stylePreset: theme.name,
    captions: theme.caption_style && doc.captions ? { ...doc.captions, style: theme.caption_style } : doc.captions,
  };
}

// Fine-tuning after (or without) a theme: { fx, transition, motion, captionStyle }
export function setStyle(doc, { fx, transition, motion, captionStyle }) {
  let next = { ...doc };
  if (fx) next.fx = fx;
  if (transition || motion) {
    next.scenes = doc.scenes.map((s) => ({ ...s, ...(transition ? { transition } : {}), ...(motion ? { motion } : {}) }));
  }
  if (captionStyle && doc.captions) next.captions = { ...doc.captions, style: captionStyle };
  return next;
}

export function clearTheme(doc) {
  return { ...doc, fx: [], stylePreset: "" };
}
