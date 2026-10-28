import { describe, expect, it } from "vitest";

import {
  clipLength, deleteLine, deleteScene, fromProject, groupWords, lineEnd, lineStart, lineText, moveClip,
  moveCut, moveLine, sceneAt, setLineText, snap, splitClip, splitLine, splitScene, swapScenes,
  toPayload, trimClipEnd, trimClipStart, trimLine,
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
    expect(toPayload(d, true)).toEqual({ scenes: project.scenes, audio_clips: project.audio_clips, words: [word("Hi", 0, 0.5)], voice_volume: 0.9 });
    expect(toPayload(d, false).words).toBeNull();
  });
});
