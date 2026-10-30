import { describe, expect, it } from "vitest";

import {
  clipLength, deleteLine, deleteScene, fromProject, groupWords, lineEnd, lineStart, lineText, moveClip,
  moveCut, moveLine, sceneAt, setLineText, snap, splitClip, splitLine, splitScene, swapScenes,
  toPayload, trimClipEnd, trimClipStart, trimLine,
  addOverlay, completeOrder, deleteOverlay, freeLayer, moveOverlay, moveTrack, splitOverlay,
  trimOverlayEnd, trimOverlayStart, cleanLook, resetCaptionLook, setCaptionLook, setWordLook,
  addEffect, deleteEffect, moveEffect, setTransition, splitEffect, trimEffectEnd, trimEffectStart,
  applyTheme, clearTheme, setStyle, freeLane, settleLane, moveVoice, toggleHidden, addText, moveText, setTextLook, splitText, trimTextEnd, trimTextStart,
} from "./model.js";

const TOTAL = 10;
const scene = (start, media) => ({ start, media, text: `at ${start}`, image_prompt: "", transition: "fade", motion: "auto" });
const clip = (extra) => ({ id: "c1", kind: "music", path: "a.mp3", start: 2, offset: 0, duration: null, volume: 0.25, fade_in: 1, fade_out: 2, loop: false, duck: true, ...extra });
const word = (text, start, end) => ({ text, start, end });
const doc = (extra = {}) => ({ scenes: [scene(0, "a.png"), scene(4, "b.png"), scene(7, "c.png")], clips: [clip()], lines: [], voiceVolume: 1, ...extra });

describe("scenes", () => {
  it("finds the scene at a time", () => {
    expect(sceneAt(doc().scenes, 0)).toBe(0);
    expect(sceneAt(doc().scenes, 4)).toBe(1);
    expect(sceneAt(doc().scenes, 9.9)).toBe(2);
  });

  it("moves a cut but keeps every scene at least 0.2 s long", () => {
    expect(moveCut(doc(), 1, 5, TOTAL).scenes[1].start).toBe(5);
    expect(moveCut(doc(), 1, 99, TOTAL).scenes[1].start).toBe(6.8);
    expect(moveCut(doc(), 1, -5, TOTAL).scenes[1].start).toBe(0.2);
    expect(moveCut(doc(), 0, 1, TOTAL)).toBeNull(); // the first scene always starts at 0
  });

  it("swaps pictures but not times or narration", () => {
    const d = swapScenes(doc(), 0, 2);
    expect(d.scenes.map((s) => s.media)).toEqual(["c.png", "b.png", "a.png"]);
    expect(d.scenes.map((s) => s.start)).toEqual([0, 4, 7]);
    expect(d.scenes[0].text).toBe("at 0");
  });

  it("splits a scene into two with the same picture", () => {
    const { doc: d, index } = splitScene(doc(), 2, TOTAL);
    expect(index).toBe(1);
    expect(d.scenes.map((s) => [s.start, s.media])).toEqual([[0, "a.png"], [2, "a.png"], [4, "b.png"], [7, "c.png"]]);
    expect(d.scenes[1].transition).toBe("cut");
    expect(splitScene(doc(), 4.1, TOTAL)).toBeNull(); // too close to a cut
  });

  it("deletes scenes, never the last one", () => {
    const d = deleteScene(doc(), 0);
    expect(d.scenes.map((s) => [s.start, s.media])).toEqual([[0, "b.png"], [7, "c.png"]]);
    expect(deleteScene({ ...doc(), scenes: [scene(0, "a")] }, 0)).toBeNull();
  });

  it("never changes the doc it was given (undo depends on it)", () => {
    const d = doc();
    const copy = JSON.stringify(d);
    moveCut(d, 1, 5, TOTAL);
    splitScene(d, 2, TOTAL);
    swapScenes(d, 0, 1);
    expect(JSON.stringify(d)).toBe(copy);
  });
});

describe("music and sound clips", () => {
  it("works out how long a clip plays, like the mixer", () => {
    expect(clipLength(clip(), 5, TOTAL)).toBe(5);
    expect(clipLength(clip({ offset: 1 }), 5, TOTAL)).toBe(4);
    expect(clipLength(clip({ loop: true }), 5, TOTAL)).toBe(8);
    expect(clipLength(clip({ duration: 3 }), 5, TOTAL)).toBe(3);
    expect(clipLength(clip({ start: 9 }), 5, TOTAL)).toBe(1);
  });

  it("moves, but not past the end", () => {
    expect(moveClip(doc(), "c1", 3.5, TOTAL).clips[0].start).toBe(3.5);
    expect(moveClip(doc(), "c1", -1, TOTAL).clips[0].start).toBe(0);
  });

  it("trims the start: skips into the file and keeps the end in place", () => {
    const c = trimClipStart(doc(), "c1", 3, 5, TOTAL).clips[0];
    expect([c.start, c.offset, c.duration]).toEqual([3, 1, 4]);
    expect(trimClipStart(doc(), "c1", 0, 5, TOTAL).clips[0].start).toBe(2); // can't start before the file does
  });

  it("trims the end, not past the file unless it loops", () => {
    expect(trimClipEnd(doc(), "c1", 4, 5, TOTAL).clips[0].duration).toBe(2);
    expect(trimClipEnd(doc(), "c1", 99, 5, TOTAL).clips[0].duration).toBe(5);
    expect(trimClipEnd(doc({ clips: [clip({ loop: true })] }), "c1", 99, 5, TOTAL).clips[0].duration).toBe(8);
  });

  it("splits a clip so the second part carries on from the same moment", () => {
    const { doc: d, id } = splitClip(doc(), "c1", 4, 5, TOTAL);
    const [a, b] = d.clips;
    expect([a.start, a.offset, a.duration, a.fade_out]).toEqual([2, 0, 2, 0]);
    expect([b.id, b.start, b.offset, b.duration, b.fade_in]).toEqual([id, 4, 2, 3, 0]);
    expect(id).not.toBe("c1");
  });
});

describe("captions", () => {
  const words = [word("Ancient", 0, 0.4), word("surgeons", 0.4, 0.9), word("used", 0.9, 1.1), word("ants.", 1.1, 1.5), word("Really", 2.5, 2.9), word("big", 2.9, 3.1)];

  it("groups words into lines like the server", () => {
    const lines = groupWords(words);
    expect(lines.map(lineText)).toEqual(["Ancient surgeons used ants.", "Really big"]);
  });

  it("moves a line between its neighbours", () => {
    const d = { ...doc(), lines: groupWords(words) };
    const moved = moveLine(d, d.lines[1].id, 2, TOTAL).lines[1];
    expect([lineStart(moved), lineEnd(moved)]).toEqual([2, 2.6]);
    expect(lineStart(moveLine(d, d.lines[1].id, 0, TOTAL).lines[1])).toBe(1.5); // not over line 1
  });

  it("trims a line by stretching its words", () => {
    const d = { ...doc(), lines: groupWords(words) };
    const t = trimLine(d, d.lines[0].id, "end", 3, TOTAL).lines[0];
    expect(lineEnd(t)).toBe(2.5); // stops at the next line
    expect(t.words[1].start).toBe(0.667);
  });

  it("edits text: same word count keeps times, otherwise spreads evenly", () => {
    const d = { ...doc(), lines: groupWords(words) };
    const same = setLineText(d, d.lines[0].id, "Old surgeons used ants.").lines[0];
    expect(same.words.map((w) => w.start)).toEqual([0, 0.4, 0.9, 1.1]);
    const fewer = setLineText(d, d.lines[0].id, "Ants!").lines[0];
    expect(fewer.words).toEqual([word("Ants!", 0, 1.5)]);
    expect(setLineText(d, d.lines[0].id, "  ").lines).toHaveLength(1); // empty text deletes it
  });

  it("splits and deletes lines", () => {
    const d = { ...doc(), lines: groupWords(words) };
    const { doc: s } = splitLine(d, d.lines[0].id, 0.9);
    expect(s.lines.map(lineText)).toEqual(["Ancient surgeons", "used ants.", "Really big"]);
    expect(deleteLine(d, d.lines[0].id).lines.map(lineText)).toEqual(["Really big"]);
  });
});

describe("snapping and saving", () => {
  it("snaps to the nearest point within reach", () => {
    expect(snap(4.07, [0, 4, 4.1], 0.2)).toEqual({ time: 4.1, point: 4.1 });
    expect(snap(5, [0, 4], 0.2)).toEqual({ time: 5, point: null });
  });

  it("round-trips a project", () => {
    const project = { scenes: [scene(0, "a")], audio_clips: [clip()], voice_volume: 0.9 };
    const d = fromProject(project, [word("Hi", 0, 0.5)]);
    expect(toPayload(d, true)).toEqual({ scenes: project.scenes, audio_clips: project.audio_clips, overlays: [], effects: [], texts: [], words: [word("Hi", 0, 0.5)], voice_volume: 0.9, captions: null, voice_start: 0, hidden_tracks: [], fx: [], style_preset: "" });
    expect(toPayload(d, false).words).toBeNull();
  });
});

describe("overlays", () => {
  const visual = { opacity: 1, chroma: { enabled: false } };
  const base = () => ({ ...doc(), overlays: [] });

  it("adds a picture for 3 s (a clip for its length) on a free layer", () => {
    const { doc: d, id } = addOverlay(base(), "images/a.png", 2, TOTAL, null, visual);
    expect(d.overlays[0]).toMatchObject({ id, start: 2, duration: 3, layer: 0, offset: 0 });
    const { doc: d2 } = addOverlay(d, "images/b.mp4", 3, TOTAL, 1.5, visual);
    expect(d2.overlays[1]).toMatchObject({ start: 3, duration: 1.5, layer: 1 }); // overlaps → above
    const { doc: d3 } = addOverlay(d, "images/c.png", 6, TOTAL, null, visual);
    expect(d3.overlays[1].layer).toBe(0); // no overlap → same layer
    expect(addOverlay(base(), "images/a.png", 9, TOTAL, null, visual).doc.overlays[0].duration).toBe(1);
  });

  it("copies the look, so later edits don't leak between overlays", () => {
    const { doc: d } = addOverlay(base(), "images/a.png", 0, TOTAL, null, visual);
    d.overlays[0].visual.opacity = 0.2;
    expect(visual.opacity).toBe(1);
  });

  it("moves and trims; clips can't be stretched past their file", () => {
    let { doc: d, id } = addOverlay(base(), "images/v.mp4", 2, TOTAL, 4, visual);
    expect(moveOverlay(d, id, 20, TOTAL).overlays[0].start).toBe(9.9);
    d = trimOverlayStart(d, id, 3, 4);
    expect(d.overlays[0]).toMatchObject({ start: 3, duration: 3, offset: 1 });
    expect(trimOverlayStart(d, id, 0, 4).overlays[0].start).toBe(2); // back to the clip's first frame
    expect(trimOverlayEnd(d, id, 9, 4, TOTAL).overlays[0].duration).toBe(3); // 4 s file − 1 s skipped
    const pic = addOverlay(base(), "images/a.png", 2, TOTAL, null, visual);
    expect(trimOverlayEnd(pic.doc, pic.id, 9, null, TOTAL).overlays[0].duration).toBe(7);
  });

  it("splits a clip so the second half continues from the same frame", () => {
    const { doc: d, id } = addOverlay(base(), "images/v.mp4", 2, TOTAL, 4, visual);
    const { doc: s, id: second } = splitOverlay(d, id, 3);
    expect(s.overlays.map((o) => [o.start, o.duration, o.offset])).toEqual([[2, 1, 0], [3, 3, 1]]);
    expect(second).not.toBe(id);
    expect(deleteOverlay(s, id).overlays).toHaveLength(1);
  });

  it("finds a free layer", () => {
    const overlays = [{ id: "a", layer: 0, start: 0, duration: 5 }, { id: "b", layer: 1, start: 0, duration: 2 }];
    expect(freeLayer(overlays, 1, 3)).toBe(2);
    expect(freeLayer(overlays, 3, 4)).toBe(1);
    expect(freeLayer(overlays, 1, 3, "a")).toBe(0);
  });
});

describe("track order", () => {
  it("fills in missing tracks and drops unknown ones", () => {
    expect(completeOrder(["picture", "captions", "bogus"])).toEqual(["picture", "captions", "text", "effects", "overlays", "voice", "music", "sfx"]);
    expect(completeOrder(null)).toEqual(["captions", "text", "effects", "overlays", "picture", "voice", "music", "sfx"]);
  });

  it("moves a track", () => {
    const order = completeOrder(null);
    expect(moveTrack(order, "captions", 2)).toEqual(["text", "effects", "captions", "overlays", "picture", "voice", "music", "sfx"]);
    expect(moveTrack(order, "captions", 99)).toBe(order);
  });
});

describe("caption looks", () => {
  const lineDoc = () => ({ ...doc(), captions: { style: "classic", custom: { color: "#FFFFFF" } }, lines: groupWords([word("One", 0, 0.4), word("two.", 0.4, 0.8), word("Three", 1.5, 2)]) });

  it("changes all captions, and null goes back to the style", () => {
    const d = setCaptionLook(lineDoc(), { size: 90, color: null }, "all");
    expect(d.captions.custom).toEqual({ size: 90 });
  });

  it("changes one caption only", () => {
    const d0 = lineDoc();
    const d = setCaptionLook(d0, { color: "#FF0000" }, "this", d0.lines[0].id);
    expect(d.lines[0].words.map((w) => w.look)).toEqual([{ color: "#FF0000" }, { color: "#FF0000" }]);
    expect(d.lines[1].words[0].look).toBeUndefined();
    expect(resetCaptionLook(d, d0.lines[0].id).lines[0].words[0].look).toBeNull();
  });

  it("styles a single word", () => {
    const d0 = lineDoc();
    const d = setWordLook(d0, d0.lines[0].id, 1, { emphasis: true });
    expect(d.lines[0].words[1].word_look).toEqual({ emphasis: true });
    expect(setWordLook(d, d0.lines[0].id, 1, null).lines[0].words[1].word_look).toBeNull();
    expect(cleanLook({ a: null })).toBeNull();
  });
});

describe("video effects", () => {
  const base = () => ({ ...doc(), effects: [] });

  it("adds, moves, trims, splits and deletes", () => {
    let { doc: d, id } = addEffect(base(), "glitch", 3, TOTAL);
    expect(d.effects[0]).toMatchObject({ kind: "glitch", start: 3, duration: 2, intensity: 60 });
    expect(addEffect(base(), "flash", 9.5, TOTAL).doc.effects[0].duration).toBe(0.5);
    expect(moveEffect(d, id, 20, TOTAL).effects[0].start).toBe(9.9);
    d = trimEffectStart(d, id, 4);
    expect(d.effects[0]).toMatchObject({ start: 4, duration: 1 });
    expect(trimEffectEnd(d, id, 99, TOTAL).effects[0].duration).toBe(6);
    const { doc: s } = splitEffect(trimEffectEnd(d, id, 8, TOTAL), id, 6);
    expect(s.effects.map((e) => [e.start, e.duration])).toEqual([[4, 2], [6, 2]]);
    expect(deleteEffect(s, id).effects).toHaveLength(1);
  });

  it("puts a transition on every cut or on one scene", () => {
    expect(setTransition(doc(), "spin").scenes.map((s) => s.transition)).toEqual(["fade", "spin", "spin"]);
    expect(setTransition(doc(), "spin", 2).scenes.map((s) => s.transition)).toEqual(["fade", "fade", "spin"]);
  });
});

describe("voice and hidden tracks", () => {
  it("moves the voiceover and its captions together", () => {
    const d = { ...doc(), voiceStart: 0, lines: groupWords([word("Hi", 0.5, 1), word("there.", 1, 1.5)]) };
    const moved = moveVoice(d, 2);
    expect(moved.voiceStart).toBe(2);
    expect(moved.lines[0].words.map((w) => [w.start, w.end])).toEqual([[2.5, 3], [3, 3.5]]);
    expect(moveVoice(moved, -5).voiceStart).toBe(0);
  });

  it("hides and shows tracks", () => {
    const d = toggleHidden({ ...doc(), hidden: [] }, "music");
    expect(d.hidden).toEqual(["music"]);
    expect(toggleHidden(d, "music").hidden).toEqual([]);
  });
});

describe("text clips", () => {
  it("adds on a free lane, moves, trims, splits and restyles", () => {
    const base = { ...doc(), texts: [] };
    let { doc: d, id } = addText(base, "title", 2, TOTAL);
    expect(d.texts[0]).toMatchObject({ start: 2, duration: 3, lane: 0, template: "title", text: "Your text here" });
    expect(addText(d, "label", 3, TOTAL).doc.texts[1].lane).toBe(1); // overlaps → next lane
    expect(moveText(d, id, 50, TOTAL).texts[0].start).toBe(9.9);
    d = trimTextStart(d, id, 3);
    expect(d.texts[0]).toMatchObject({ start: 3, duration: 2 });
    expect(trimTextEnd(d, id, 99, TOTAL).texts[0].duration).toBe(7);
    const { doc: s } = splitText(d, id, 4);
    expect(s.texts.map((t) => [t.start, t.duration])).toEqual([[3, 1], [4, 1]]);
    expect(setTextLook(d, id, { color: "#FF0000" }).texts[0].look).toEqual({ color: "#FF0000" });
    expect(setTextLook(setTextLook(d, id, { color: "#FF0000" }), id, { color: null }).texts[0].look).toEqual({});
  });

  it("trims sped-up clips by what's left in the file", () => {
    const base = { ...doc(), overlays: [] };
    const { doc: d, id } = addOverlay(base, "images/v.mp4", 0, TOTAL, 4, {});
    const fast = { ...d, overlays: d.overlays.map((o) => ({ ...o, speed: 2 })) };
    expect(trimOverlayEnd(fast, id, 9, 4, TOTAL).overlays[0].duration).toBe(2); // 4 s file at 2×
    expect(splitOverlay(fast, id, 1).doc.overlays[1].offset).toBe(2);
  });
});

describe("stacking at the same time", () => {
  const doc = { effects: [], texts: [], overlays: [], clips: [] };

  it("puts a second effect at the same moment on the next lane", () => {
    const one = addEffect(doc, "shake", 1, 10);
    const two = addEffect(one.doc, "flash", 1.5, 10);
    const three = addEffect(two.doc, "blur", 5, 10);
    const lanes = three.doc.effects.map((e) => e.lane);
    expect(lanes).toEqual([0, 1, 0]);
  });

  it("moves a dropped item off another one on its lane", () => {
    const d = { ...doc, texts: [
      { id: "a", start: 0, duration: 3, lane: 0 },
      { id: "b", start: 2, duration: 3, lane: 0 },
      { id: "c", start: 1, duration: 3, lane: 1 },
    ] };
    const settled = settleLane(d, "texts", "b");
    expect(settled.texts.find((t) => t.id === "b").lane).toBe(2); // 0 and 1 are busy then
    expect(settleLane(settled, "texts", "a")).toBe(settled); // already fine: unchanged
  });

  it("only counts sounds of the same kind and their real length", () => {
    const clips = [
      { id: "m", kind: "music", start: 0, duration: 0, path: "m.mp3", lane: 0 },
      { id: "s", kind: "sfx", start: 1, duration: 1, lane: 0 },
      { id: "n", kind: "music", start: 4, duration: 2, lane: 0 },
    ];
    const len = (c) => c.duration || 10; // the music file is 10 s long
    expect(settleLane({ clips }, "clips", "n", len).clips[2].lane).toBe(1);
    expect(freeLane(clips.filter((c) => c.kind === "sfx"), 0, 5)).toBe(1);
  });
});

describe("themes", () => {
  const doc = {
    scenes: [{ start: 0, transition: "fade", motion: "auto" }, { start: 2, transition: "fade", motion: "auto" }],
    captions: { enabled: true, style: "classic" },
    fx: [],
    stylePreset: "",
  };
  const theme = { name: "cinematic", transition: "fade-black", motion: "drift", fx: ["teal-orange", "letterbox"], caption_style: "netflix" };

  it("sets the whole look at once and is saved with the timeline", () => {
    const themed = applyTheme(doc, theme);
    expect(themed.scenes.map((s) => s.transition)).toEqual(["fade-black", "fade-black"]);
    expect(themed.scenes[1].motion).toBe("drift");
    expect(themed.captions.style).toBe("netflix");
    expect(toPayload(themed, false)).toMatchObject({ fx: ["teal-orange", "letterbox"], style_preset: "cinematic" });
    expect(doc.fx).toEqual([]); // the old doc is untouched (undo works)
  });

  it("fine-tunes and clears", () => {
    const tuned = setStyle(applyTheme(doc, theme), { fx: ["vivid"], motion: "pulse", captionStyle: "punchy" });
    expect(tuned.fx).toEqual(["vivid"]);
    expect(tuned.scenes[0]).toMatchObject({ motion: "pulse", transition: "fade-black" });
    expect(tuned.captions.style).toBe("punchy");
    expect(clearTheme(tuned)).toMatchObject({ fx: [], stylePreset: "" });
  });
});
