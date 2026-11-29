import { describe, expect, it } from "vitest";

import { PENDING, applyFields, clearPending, conflicts, forgetPrevious, loadPending, previousForm, rememberPrevious, savePending } from "./briefHandoff.js";

const memory = () => {
  const data = new Map();
  return { getItem: (k) => (data.has(k) ? data.get(k) : null), setItem: (k, v) => data.set(k, String(v)), removeItem: (k) => data.delete(k), data };
};
const brief = { id: "tb_" + "1".repeat(32), title: "Why Romans fattened dormice" };

describe("the pending brief", () => {
  it("is carried to the next page", () => {
    const s = memory();
    expect(savePending(brief, s, 1000)).toBe(true);
    expect(loadPending(s, 2000)).toEqual({ state: "ready", brief });
  });
  it("says nothing when no brief is waiting (the normal, manual way)", () => {
    expect(loadPending(memory())).toEqual({ state: "none" });
    expect(loadPending(null)).toEqual({ state: "none" });
  });
  it("explains a blocked, damaged, incomplete or old brief and never deletes it", () => {
    const s = memory();
    s.setItem(PENDING, "{ nope");
    expect(loadPending(s).state).toBe("unavailable");
    s.setItem(PENDING, JSON.stringify({ brief: { id: 5 } }));
    expect(loadPending(s).reason).toMatch(/incomplete/);
    savePending(brief, s, 0);
    expect(loadPending(s, 25 * 3600 * 1000).reason).toMatch(/more than a day old/);
    expect(s.getItem(PENDING)).not.toBeNull(); // still there until the person dismisses it
    const blocked = { getItem: () => { throw new Error("blocked"); }, setItem: () => { throw new Error("blocked"); } };
    expect(loadPending(blocked).reason).toMatch(/blocking/);
    expect(savePending(brief, blocked)).toBe(false);
    clearPending(s);
    expect(loadPending(s)).toEqual({ state: "none" });
  });
});

describe("loading a brief into the Script Writer form", () => {
  const fields = { topic: "New topic", reference: "RESEARCH", audience: "adults", language: "English", format: "short", seconds: 45 };
  it("only changes the boxes it fills; Notes and the rest stay", () => {
    const form = { topic: "", notes: "keep my notes", reference: "", audience: "", language: "Spanish", format: "long", seconds: 60, tone: "Engaging" };
    const next = applyFields(form, fields);
    expect(next).toMatchObject({ topic: "New topic", reference: "RESEARCH", audience: "adults", language: "English", format: "short", seconds: 45 });
    expect(next.notes).toBe("keep my notes");
    expect(next.tone).toBe("Engaging");
    expect(form.topic).toBe(""); // (the old form object is untouched)
  });
  it("names what you typed that would be replaced, and nothing when there is nothing", () => {
    expect(conflicts({ topic: "", reference: "", audience: "" }, fields)).toEqual([]);
    expect(conflicts({ topic: "My own idea", reference: "my script", audience: "" }, fields)).toEqual(["Topic", "Reference"]);
    expect(conflicts({ topic: "New topic", reference: "RESEARCH", audience: "adults" }, fields)).toEqual([]);
    expect(conflicts({ notes: "n" }, fields)).toEqual([]); // (Notes is never filled, so never replaced)
    expect(conflicts({ notes: "n", language: "Spanish", format: "long", seconds: 300 }, fields)).toEqual(["Language", "Format", "Length"]);
    expect(conflicts({ language: "English", format: "short", seconds: 45 }, fields)).toEqual([]);
  });
  it("keeps one copy of the old form so it can be restored", () => {
    const s = memory();
    const old = { topic: "My own idea", notes: "n" };
    expect(rememberPrevious(old, s)).toBe(true);
    expect(previousForm(s)).toEqual(old);
    forgetPrevious(s);
    expect(previousForm(s)).toBeNull();
    expect(previousForm({ getItem: () => "{ nope" })).toBeNull();
  });
  it("applies a tone with a capital letter, as the form's own list does", () => {
    expect(applyFields({ tone: "Engaging" }, { tone: "playful" }).tone).toBe("Playful");
  });
});
