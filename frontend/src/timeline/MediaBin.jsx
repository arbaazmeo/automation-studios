import { ArrowLeftRight, Image as ImageIcon, Music2, Smile, Sparkles, Stamp, Type } from "lucide-react";
// The editor's left panel: your pictures and clips, and the sound library.
// Drag a picture onto the timeline, or use the buttons on each one.
import { useEffect, useRef, useState } from "react";

import { api, formatTime, upload } from "../api.js";
import SoundBrowser from "../components/SoundBrowser.jsx";
import { EffectsGallery, TransitionsGallery } from "./FxGallery.jsx";
import { StickerGallery, TextGallery } from "./TextStickers.jsx";

export const MEDIA_TYPE = "application/x-studio-media";

function Tile({ slug, item, onAddOverlay, onUseForScene, canUse }) {
  const url = `/api/projects/${slug}/files/${item.path}`;
  return (
    <div
      draggable
      onDragStart={(e) => {
        e.dataTransfer.setData(MEDIA_TYPE, JSON.stringify(item));
        e.dataTransfer.effectAllowed = "copy";
      }}
      className="group relative aspect-video cursor-grab overflow-hidden rounded-lg bg-slate-800 ring-sky-500 hover:ring-2 active:cursor-grabbing"
      title={`${item.path.split("/").pop()} · drag onto the timeline`}
    >
      {item.kind === "video" ? (
        <video src={`${url}#t=0.5`} muted preload="metadata" className="pointer-events-none h-full w-full object-cover" />
      ) : (
        <img src={url} alt="" loading="lazy" draggable={false} className="pointer-events-none h-full w-full object-cover" />
      )}
      {item.kind === "video" && <span className="absolute right-1 top-1 rounded bg-black/70 px-1 text-[10px] text-white">{formatTime(item.duration ?? 0)}</span>}
      <div className="absolute inset-x-0 bottom-0 flex gap-1 bg-gradient-to-t from-black/80 to-transparent p-1 opacity-0 transition group-hover:opacity-100">
        <button type="button" onClick={() => onAddOverlay(item)} title="Add on top, at the playhead" className="flex-1 rounded bg-sky-600 py-0.5 text-[10px] font-medium text-white hover:bg-sky-500">
          + Overlay
        </button>
        <button type="button" disabled={!canUse} onClick={() => onUseForScene(item)} title={canUse ? "Use for the selected scene" : "Select a scene first"} className="flex-1 rounded bg-slate-700 py-0.5 text-[10px] font-medium text-white hover:bg-slate-600 disabled:opacity-40">
          Use in scene
        </button>
      </div>
    </div>
  );
}

export default function MediaBin({ slug, onAddOverlay, onUseForScene, canUse, onAddSound, fx }) {
  const [tab, setTab] = useState("media");
  const [media, setMedia] = useState(null);
  const [kind, setKind] = useState("music");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const input = useRef(null);
  const logoInput = useRef(null);

  const load = () => api(`/projects/${slug}/media`).then(setMedia).catch((err) => setError(err.message));
  useEffect(() => {
    load();
  }, [slug]);

  async function importFiles(files) {
    setError("");
    setBusy(`Importing ${files.length} file${files.length > 1 ? "s" : ""}…`);
    try {
      for (const file of files) await upload(`/projects/${slug}/media-file`, [file], { fieldName: "file" });
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  const TABS = [
    ["media", <ImageIcon key="i" className="h-[18px] w-[18px]" />, "Media"],
    ["audio", <Music2 key="i" className="h-[18px] w-[18px]" />, "Audio"],
    ["text", <Type key="i" className="h-[18px] w-[18px]" />, "Text"],
    ["stickers", <Smile key="i" className="h-[18px] w-[18px]" />, "Stickers"],
    ["effects", <Sparkles key="i" className="h-[18px] w-[18px]" />, "Effects"],
    ["transitions", <ArrowLeftRight key="i" className="h-[18px] w-[18px]" />, "Transitions"],
  ];
  return (
    <div className="flex h-full min-h-0">
      <nav className="flex w-14 shrink-0 flex-col items-center gap-1 border-r border-slate-800 bg-slate-900/80 py-2">
        {TABS.map(([id, glyph, label]) => (
          <button key={id} type="button" onClick={() => setTab(id)} className={`flex w-12 flex-col items-center rounded-lg py-1.5 text-[9px] transition ${tab === id ? "bg-sky-500/15 text-sky-300" : "text-slate-400 hover:bg-slate-800 hover:text-white"}`}>
            <span className="mb-0.5 flex h-5 items-center leading-none">{glyph}</span>
            {label}
          </button>
        ))}
      </nav>
      <div className="editor-scroll min-w-0 flex-1 overflow-y-auto p-3">
        {tab === "media" && (
          <div
            onDragOver={(e) => e.dataTransfer.types.includes("Files") && e.preventDefault()}
            onDrop={(e) => {
              if (!e.dataTransfer.files.length) return;
              e.preventDefault();
              importFiles([...e.dataTransfer.files]);
            }}
          >
            <div className="flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">Project media</span>
              <button type="button" onClick={() => input.current.click()} className="rounded-lg bg-sky-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-sky-500">
                + Import
              </button>
              <input ref={input} type="file" multiple accept="image/*,video/*" hidden onChange={(e) => (importFiles([...e.target.files]), (e.target.value = ""))} />
            </div>
            <button type="button" onClick={() => logoInput.current.click()} className="mt-2 w-full rounded-lg border border-dashed border-slate-600 py-1.5 text-xs text-slate-300 hover:border-sky-500" title="Your logo in a corner for the whole video">
              <Stamp className="mr-1 inline h-3.5 w-3.5 align-[-2px]" />Add logo watermark…
            </button>
            <input
              ref={logoInput}
              type="file"
              accept="image/*"
              hidden
              onChange={async (e) => {
                const file = e.target.files[0];
                e.target.value = "";
                if (!file) return;
                setBusy("Adding your logo…");
                try {
                  const { path } = await upload(`/projects/${slug}/media-file`, [file], { fieldName: "file" });
                  fx.onAddLogo(path);
                  await load();
                } catch (err) {
                  setError(err.message);
                } finally {
                  setBusy("");
                }
              }}
            />
            {busy && <p className="mt-2 text-xs text-sky-300">{busy}</p>}
            {error && <p className="mt-2 text-xs text-red-400">{error}</p>}
            {media && !media.length && <p className="mt-6 rounded-lg border border-dashed border-slate-700 p-4 text-center text-xs text-slate-500">Drop pictures or clips here, or press Import.</p>}
            <div className="mt-3 grid grid-cols-2 gap-2">
              {media?.map((item) => (
                <Tile key={item.path} slug={slug} item={item} onAddOverlay={onAddOverlay} onUseForScene={onUseForScene} canUse={canUse} />
              ))}
            </div>
            <p className="mt-3 text-[11px] text-slate-600">Tip: drag a picture onto the Picture track to replace that scene, or onto Overlay to put it on top.</p>
          </div>
        )}
        {tab === "text" && <TextGallery onAdd={fx.onAddText} />}
        {tab === "stickers" && <StickerGallery onAdd={fx.onAddSticker} />}
        {tab === "effects" && <EffectsGallery slug={slug} aspect={fx.aspect} time={fx.time} onAdd={fx.onAddEffect} />}
        {tab === "transitions" && (
          <TransitionsGallery
            slug={slug}
            aspect={fx.aspect}
            time={fx.time}
            transitions={fx.transitions}
            current={fx.currentTransition}
            target={fx.transitionTarget}
            onApply={fx.onApplyTransition}
            onApplyAll={fx.onApplyAllTransitions}
          />
        )}
        {tab === "audio" && (
          <div className="[&_.grid]:grid-cols-1">
            <p className="mb-2 text-[11px] text-slate-500">Sounds are added at the playhead.</p>
            <SoundBrowser kind={kind} onKindChange={setKind} onAdd={(choice) => onAddSound({ ...choice, kind })} />
          </div>
        )}
      </div>
    </div>
  );
}
