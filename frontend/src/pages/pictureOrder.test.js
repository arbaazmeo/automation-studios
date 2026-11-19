import { describe, expect, it } from "vitest";

import { parsePromptCount, sortPictures } from "./pictureOrder.js";

const file = (name, lastModified = 0) => ({ name, lastModified });
const names = (files) => files.map((f) => f.name);

describe("sortPictures", () => {
  it("puts numbered pictures in number order, not text order", () => {
    expect(names(sortPictures([file("10.png"), file("2.png"), file("1.jpg")]))).toEqual(["1.jpg", "2.png", "10.png"]);
    expect(names(sortPictures([file("Scene 3.png"), file("scene-1.png"), file("scene_2.webp")]))).toEqual(["scene-1.png", "scene_2.webp", "Scene 3.png"]);
  });
  it("keeps the download order for names without a scene number (Whisk)", () => {
    const whisk = [file("Whisk_9b1e2.png", 30), file("Whisk_04ac.png", 10), file("Whisk_77fd.png", 20)];
    expect(names(sortPictures(whisk))).toEqual(["Whisk_04ac.png", "Whisk_77fd.png", "Whisk_9b1e2.png"]);
  });
});

describe("parsePromptCount", () => {
  it("counts numbered prompts, paragraphs and lines like the server", () => {
    expect(parsePromptCount("Here you go:\n\n**1. Prompt:** A feast,\nwarm light\n2) A jar\nScene 3 - A party")).toBe(3);
    expect(parsePromptCount("First\n\nSecond")).toBe(2);
    expect(parsePromptCount("one\ntwo\nthree")).toBe(3);
    expect(parsePromptCount("  ")).toBe(0);
  });
});
