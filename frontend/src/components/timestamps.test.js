import { describe, expect, it } from "vitest";

import { readTime, readTimestamps } from "./timestamps.js";

describe("readTimestamps", () => {
  it("reads plain lists in any common format", () => {
    expect(readTimestamps("0:00\n0:06\n1:13.5\n00:01:02,500\n1:02:03\n\n")).toEqual([0, 6, 73.5, 62.5, 3723]);
    expect(readTimestamps("12.5s\n20")).toEqual([12.5, 20]);
  });
  it("finds the time inside a line with words, numbers or a range", () => {
    expect(readTimestamps("Scene 1 - 0:00 - The Romans\n2. 0:06 They ate mice\n0:13 - 0:20 jars\nTimes:")).toEqual([0, 6, 13]);
  });
  it("takes each subtitle block's start time", () => {
    const srt = "1\n00:00:00,000 --> 00:00:05,200\nHello\n\n2\n00:00:05,200 --> 00:00:09,000\nWorld 3\n";
    expect(readTimestamps(srt)).toEqual([0, 5.2]);
    expect(readTimestamps("WEBVTT\n\n00:01.000 --> 00:04.000\nHi\n\n00:04.500 --> 00:06.000\nYo")).toEqual([1, 4.5]);
  });
  it("refuses impossible times", () => {
    expect(readTime("0:75")).toBe(null);
    expect(readTime("hello")).toBe(null);
  });
});
