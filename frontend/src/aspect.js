// The video shape (16:9, 9:16, 1:1) you're looking at, remembered per project.
// It only changes when you change it, on every page of the project.
import { useState } from "react";

const key = (slug) => `automation-studios:aspect:${slug}`;

function read(project) {
  try {
    const saved = window.localStorage.getItem(key(project.slug));
    if (saved && ["16:9", "9:16", "1:1"].includes(saved)) return saved;
  } catch {
    // private windows can block storage; fall back to the project's first shape
  }
  return project.formats[0];
}

export function usePreferredAspect(project) {
  const [aspect, setAspect] = useState(() => read(project));
  const choose = (next) => {
    setAspect(next);
    try {
      window.localStorage.setItem(key(project.slug), next);
    } catch {
      // not remembered, but still used on this page
    }
  };
  return [aspect, choose];
}

// Small helper for remembered editor settings (panel sizes, track order…)
export function remember(name, fallback) {
  try {
    const raw = window.localStorage.getItem(`automation-studios:${name}`);
    return raw === null ? fallback : JSON.parse(raw);
  } catch {
    return fallback;
  }
}

export function store(name, value) {
  try {
    window.localStorage.setItem(`automation-studios:${name}`, JSON.stringify(value));
  } catch {
    // ignore
  }
}
