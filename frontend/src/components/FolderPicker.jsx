import { Folder, HardDrive } from "lucide-react";
// Choose a folder on this computer (where to save the video), like Windows' own
// "Browse for folder" window: quick places on the left, folders on the right.
import { useCallback, useEffect, useState } from "react";

import { api, niceSize } from "../api.js";
import { Button, Modal, input } from "./ui.jsx";

export default function FolderPicker({ start, onPick, onClose }) {
  const [listing, setListing] = useState(null);
  const [address, setAddress] = useState(start || "");
  const [error, setError] = useState("");
  const [newName, setNewName] = useState(null);

  const open = useCallback(async (path) => {
    setError("");
    try {
      const next = await api(`/system/folders${path ? `?path=${encodeURIComponent(path)}` : ""}`);
      setListing(next);
      setAddress(next.path ?? "");
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    open(start);
  }, [open, start]);

  async function create() {
    if (!newName?.trim() || !listing?.path) return;
    try {
      const made = await api("/system/folders", { method: "POST", body: { parent: listing.path, name: newName.trim() } });
      setListing(made);
      setAddress(made.path);
      setNewName(null);
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <Modal title="Choose where to save the video" subtitle="Pick a folder, or type its address and press Enter." onClose={onClose} wide>
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          open(address);
        }}
      >
        <Button onClick={() => listing?.parent && open(listing.parent)} disabled={!listing?.parent} title="Up one folder">
          ↑
        </Button>
        <input value={address} onChange={(e) => setAddress(e.target.value)} placeholder="C:\Users\you\Videos" className={`${input} flex-1 font-mono`} aria-label="Folder address" />
        <Button type="submit">Go</Button>
      </form>
      {error && <p className="mt-2 text-sm text-red-400">{error}</p>}

      <div className="mt-4 grid gap-4 sm:grid-cols-[200px_1fr]">
        <ul className="space-y-0.5 text-sm">
          {listing?.places.map((p) => (
            <li key={p.path}>
              <button type="button" onClick={() => open(p.path)} className={`w-full truncate rounded-lg px-3 py-1.5 text-left hover:bg-slate-800 ${listing.path === p.path ? "bg-slate-800 text-white" : "text-slate-300"}`}>
                {p.name.includes("drive") || p.name.startsWith("Computer") ? <HardDrive className="mr-1.5 inline h-4 w-4 align-[-3px]" /> : <Folder className="mr-1.5 inline h-4 w-4 align-[-3px]" />}{p.name}
              </button>
            </li>
          ))}
        </ul>
        <div className="flex min-h-[300px] flex-col rounded-xl border border-slate-800 bg-slate-950/60">
          <ul className="max-h-[45vh] flex-1 overflow-y-auto p-1 text-sm">
            {!listing?.path && <li className="p-4 text-slate-500">Pick a place on the left to start.</li>}
            {listing?.path && listing.folders.length === 0 && <li className="p-4 text-slate-500">No folders inside. You can save here, or make a new folder.</li>}
            {listing?.folders.map((f) => (
              <li key={f.path}>
                <button type="button" onDoubleClick={() => open(f.path)} onClick={() => open(f.path)} className="w-full truncate rounded-lg px-3 py-1.5 text-left text-slate-200 hover:bg-slate-800">
                  {f.name}
                </button>
              </li>
            ))}
          </ul>
          {listing?.path && (
            <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 p-2 text-xs text-slate-400">
              {newName === null ? (
                <Button size="sm" onClick={() => setNewName("Automation Studios")}>
                  + New folder
                </Button>
              ) : (
                <form
                  className="flex gap-2"
                  onSubmit={(e) => {
                    e.preventDefault();
                    create();
                  }}
                >
                  <input autoFocus value={newName} onChange={(e) => setNewName(e.target.value)} className={`${input} py-1 text-xs`} aria-label="New folder name" />
                  <Button size="sm" type="submit">
                    Create
                  </Button>
                  <Button size="sm" onClick={() => setNewName(null)}>
                    Cancel
                  </Button>
                </form>
              )}
              <span className="ml-auto">Free on this drive: <b className="text-slate-200">{niceSize(listing.free_bytes)}</b></span>
            </div>
          )}
        </div>
      </div>

      <div className="mt-5 flex items-center justify-between gap-3">
        <p className="truncate font-mono text-xs text-slate-400">{listing?.path ?? ""}</p>
        <div className="flex gap-2">
          <Button onClick={onClose}>Cancel</Button>
          <Button variant="primary" disabled={!listing?.path} onClick={() => onPick(listing.path)}>
            ✓ Save here
          </Button>
        </div>
      </div>
    </Modal>
  );
}
