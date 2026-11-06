import { describe, expect, it } from "vitest";

import { describeScenes, parseScenes } from "./sceneSelection.js";

describe("scene selection", () => {
  it("reads numbers and ranges", () => {
    expect(parseScenes("2-4, 8", 10)).toEqual([1, 2, 3, 7]);
    expect(parseScenes("9-", 10)).toEqual([8, 9]);
    expect(parseScenes("3 1 3", 10)).toEqual([0, 2]);
    expect(parseScenes("", 10)).toEqual([]);
  });
  it("refuses what doesn't exist", () => {
    expect(parseScenes("0", 5)).toBe(null);
    expect(parseScenes("4-9", 5)).toBe(null);
    expect(parseScenes("two", 5)).toBe(null);
  });
  it("writes a selection back", () => {
    expect(describeScenes([1, 2, 3, 5, 7, 8])).toBe("2-4, 6, 8-9");
    expect(describeScenes([])).toBe("");
  });
});
