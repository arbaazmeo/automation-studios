import { describe, expect, it } from "vitest";

import { parseScripts, parseTopics, researchNote, titleFromFile } from "./autopilotText.js";

describe("autopilot text", () => {
  it("reads one topic per line and drops numbering", () => {
    expect(parseTopics("1. Why Romans ate mice\n- The last lighthouse keeper\n\n  \nab\nHow salt built empires\r\n").map((t) => t.topic)).toEqual([
      "Why Romans ate mice",
      "The last lighthouse keeper",
      "How salt built empires",
    ]);
  });
  it("splits pasted scripts at --- lines", () => {
    const items = parseScripts("First scene.\n\nSecond.\n---\nAnother video.\n----\n\n");
    expect(items.map((i) => i.script)).toEqual(["First scene.\n\nSecond.", "Another video."]);
  });
  it("makes titles from file names", () => {
    expect(titleFromFile("why-romans_ate mice.txt")).toBe("why romans ate mice");
  });
});

describe("research note", () => {
  const id = "tb_" + "a".repeat(32);
  it("says yes with only the id and the length", () => {
    const job = { options: { brief: { id, title: "SECRET TITLE" }, brief_sent: { brief_id: id, characters: 1234 } } };
    expect(researchNote(job)).toEqual({ sent: true, id, characters: 1234 });
  });
  it("says no when a topic was picked but nothing reached the AI yet", () => {
    expect(researchNote({ options: { brief: { id }, brief_sent: null } }).sent).toBe(false);
  });
  it("copes with old jobs and missing data", () => {
    expect(researchNote({ options: {} }).sent).toBe(false);
    expect(researchNote({}).sent).toBe(false);
    expect(researchNote(undefined).sent).toBe(false);
    expect(researchNote({ options: { brief_sent: { characters: 5 } } }).sent).toBe(false);
  });
});
