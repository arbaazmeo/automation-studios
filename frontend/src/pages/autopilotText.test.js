import { describe, expect, it } from "vitest";

import { parseScripts, parseTopics, titleFromFile } from "./autopilotText.js";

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
