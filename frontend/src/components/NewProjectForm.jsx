import { useState } from "react";

import { api } from "../api.js";
import { go } from "../router.js";
import { Button, input } from "./ui.jsx";

const FORMATS = {
  "16:9": "YouTube",
  "9:16": "Shorts / Reels",
  "1:1": "Square",
};

export default function NewProjectForm({ compact = false }) {
  const [title, setTitle] = useState("");
  const [formats, setFormats] = useState(["16:9"]);
  const [error, setError] = useState("");

  const toggle = (format) =>
    setFormats((now) => (now.includes(format) ? now.filter((f) => f !== format) : [...now, format]));

  async function create(event) {
    event.preventDefault();
    setError("");
    try {
      const project = await api("/projects", { method: "POST", body: { title, formats } });
      go(`/projects/${project.slug}`);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <form onSubmit={create}>
      <div className={`flex flex-wrap items-center gap-3 ${compact ? "" : "sm:flex-nowrap"}`}>
        <input
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          placeholder="What's your next video about?"
          className={`${input} min-w-0 flex-1 basis-full py-2.5 sm:basis-0`}
        />
        <div className="flex gap-1">
          {Object.entries(FORMATS).map(([format, label]) => (
            <button
              key={format}
              type="button"
              title={label}
              onClick={() => toggle(format)}
              className={`rounded-lg border px-3 py-2 text-sm ${
                formats.includes(format) ? "border-sky-500 bg-sky-500/15 text-sky-200" : "border-slate-700 text-slate-400"
              }`}
            >
              {format}
            </button>
          ))}
        </div>
        <Button type="submit" variant="primary" disabled={!title.trim() || !formats.length} className="py-2.5">
          + Create video
        </Button>
      </div>
      {error && <p className="mt-2 text-sm text-red-400">{error}</p>}
    </form>
  );
}
