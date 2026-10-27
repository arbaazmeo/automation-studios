# Automation Studios — Roadmap

An all-in-one, local-first web app that takes a video from **idea → script → voice → images → edited video → captions → upload**, for both long-form (16:9) and Shorts/Reels (9:16).

It is the successor to [StudioFlow](https://github.com/arbaazmeo/studioflow) and is inspired by a reference "AutoCut AI Suite" tool (studied from 4 demo videos). Everything that tool does is mapped below, plus the things it does not do.

---

## 1. Target machine (design constraints)

| Spec | Value | What it means for the design |
|---|---|---|
| Laptop | Dell Latitude 7390, Windows 11 Pro | Must run on Windows: paths, `.bat` launcher, no Linux-only tools |
| CPU | i5-8350U, 4 cores / 8 threads | Render **1–2 videos at a time**; queue the rest |
| GPU | Intel UHD 620 (no NVIDIA) | Encode with **Intel Quick Sync** (`h264_qsv`), fall back to `libx264` |
| RAM | 16 GB (~3.5 GB usually free) | **No MoviePy, no local LLMs, no local image models**. FFmpeg streams frames instead of holding them in memory |

Rule: heavy AI runs in the cloud (APIs); everything else (rendering, files, projects) stays local.

---

## 2. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Backend | **Python 3.12+ (3.14 installed) + FastAPI** | Python you already know; FastAPI gives a clean API for the web UI |
| Frontend | **React + Vite + Tailwind CSS** | Needed for drag-and-drop, image grids and a timeline editor |
| Waveform / timeline | **wavesurfer.js** | Waveform + regions in the editor |
| Database | **SQLite** (via SQLModel) | One file, zero setup; stores projects, scenes, jobs, channel data |
| Job queue | In-process worker threads backed by SQLite | Works on Windows without Redis; survives restarts |
| Live progress | WebSocket | Progress bars for renders, image batches, transcriptions |
| Rendering | **FFmpeg** (direct `subprocess`) | `xfade` (≈50 transitions), `zoompan` (Ken Burns), overlays, `libass` captions |
| Voice | **edge-tts** | Free, many voices incl. **Urdu (ur-PK)**, and gives **word timings** for captions |
| Script AI | **Claude** (primary) | Script quality, structured JSON scenes, vision for style analysis |
| Secondary AI | **Gemini** | Cheap bulk text, YouTube-URL analysis, **official image generation API** |
| Transcription | **Groq Whisper API** (cloud) + `faster-whisper` small (offline fallback) | Whisper Large v3 is too heavy for this laptop locally |
| Competitor data | YouTube Data API v3 | Carried over from StudioFlow |
| Launch | `start.bat` → opens `http://127.0.0.1:7870` | One double-click, like a desktop app |

All AI providers sit behind one interface (`studio/ai/provider.py`), so swapping a model is a settings change.

---

## 3. Core idea: the Project

The reference tool glues its tools together with **timestamp file names** (`0-06.png` means "this image appears at 0:06"). We keep that convention for import/export, but internally every video is a **Project**:

```
projects/<slug>/
├── project.json        # the source of truth (below)
├── audio/              # voice per scene + full mix
├── images/             # 0-00.png, 0-06.png, ...  (timecode-named)
├── captions/           # .ass / .srt
├── renders/            # video_16x9.mp4, video_9x16.mp4, preview.mp4
└── meta/               # title, description, tags, thumbnail
```

```jsonc
// project.json (simplified)
{
  "title": "Why ancient humans saw colors differently",
  "format": ["16:9", "9:16"],
  "style_preset": "stick-figure",
  "voice": "en-US-GuyNeural",
  "scenes": [
    { "id": 1, "start": 0.0, "text": "Narration...", "image_prompt": "...", "image": "images/0-00.png",
      "transition": "fade", "motion": "zoom-in" }
  ]
}
```

No guessing which `.mp3` is "latest" (the StudioFlow bug): every file belongs to exactly one project.

---

## 4. Feature map: reference tool vs. ours

| Reference tool feature | Ours | Status |
|---|---|---|
| Dashboard with tool cards, AI API Keys, dark mode | Same, plus job queue panel and per-video cost tracker | Must |
| **AI Audio Transcriber** (Whisper v3, word timestamps, SRT/TXT, speaker detection) | Groq Whisper API + local fallback; SRT/VTT/TXT/timestamped script | Must |
| **Viral Script Writer** (5–6 reference scripts, ±1% word count, Viral Power Score, Topic Ideas, Autopilot) | Claude-based; reference scripts or a competitor channel (from Intel) as input; topic ideas; word-count targeting; score | Must |
| **Visual Prompt Generator** (8–10 style reference images, timestamped prompts, saved Master Prompts per style: stick figure, flat 2D, Pixar, anime, watercolor, oil painting…) | Claude vision describes the style → reusable **Style Preset**; script → timestamped scene prompts | Must |
| **Bulk Image Generator** (aspect ratio, Character Match with face ref, Style Match, Reroll, ZIP) | Official Gemini image API with reference images; grid, reroll, per-scene approve | Must |
| Flow browser extension / automating Google Flow & Gemini websites | **Skipped**: breaks site terms, can get accounts flagged, breaks when the site changes. Official APIs instead | Skip |
| **AutoCut Studio PRO**: voiceover + timecoded images, aspect ratio, Atmosphere/Theme FX, 23+ transitions, camera motion | FFmpeg renderer: `xfade` transitions, Ken Burns / "auto mix" motion, FX overlays (snow, dust, grain, light leaks, vignette) | Must |
| Timeline editor (player, waveform, thumbnails, split/delete/ripple, snap, undo/redo, clip scale/position, keyframes) | React timeline, built in stages (view → reorder/trim → per-clip motion → keyframes) | Later |
| Export settings (1080p, 30 fps, YouTube-optimized) | Presets per platform + fast 480p **preview render** | Must |
| **Auto Caption Studio** (37 kinetic presets, karaoke, 1/2 lines, burn-in, language auto-detect incl. Urdu/Roman Urdu, info-card pop-ups) | ASS-subtitle styles with word highlight; caption presets; keyword pop-up cards later | Must / Later |
| **Scriblume** doodle explainer (icons, highlighted words, 16:9 + 1:1 + 9:16 at once) | Second render style ("explainer mode") using an icon library | Later |
| **Batch export** (folder of `.txt` → videos, `.done.json` resume) | Batch queue with resume and error files | Must |
| Presets, Brand Kit | Saved settings per channel: voice, style, fonts, colors, intro/outro, watermark | Later |
| Auto title / description / tags | Generated per project | Must |
| — (not in reference tool) | **Competitor Intelligence v2**: channel tracking over time, outlier videos, topic ideas fed into Script Writer | Must |
| — | **Urdu / Roman Urdu voices** via edge-tts | Must |
| — | **YouTube upload + scheduling** | Later |
| — | **Autopilot**: topic → finished video with checkpoints for approval | Later |

---

## 5. Phases

Each phase ends with something you can run. Don't start the next phase until the "Done when" is true.

### Phase 0 — Setup ✅
- Install: Python 3.12+ (have 3.14), Node.js LTS, Git, FFmpeg (check `ffmpeg -encoders | findstr qsv`)
- Repo layout, virtual environment, `.gitignore`, `.env.example`, UTF-8 `requirements.txt`
- Tools: `ruff` (lint), `pytest` (tests)
- FastAPI "hello" endpoint + React "hello" page talking to it
- **Learn:** venv, pip, npm, git branches, what an API is
- **Done when:** `start.bat` opens the browser and the page shows "Backend connected ✅"

### Phase 1 — Project model & storage ✅
- ✅ `Project` / `Scene` models, `project.json` read/write (SQLite moved to Phase 4, where the job queue needs it)
- ✅ Timecode helpers: `"1-13"` ⇄ `73.0` seconds; import a folder of `0-06.png` files
- ✅ API + dashboard: create/list/open projects, import images
- **Learn:** Pydantic models, JSON, unit tests
- **Done when:** tests pass for timecode parsing and a project survives save → load

### Phase 2 — Voice engine ✅
- ✅ edge-tts per scene with **word timings**; voice picker with cached previews (incl. Urdu)
- ✅ Combine scene audio into one track; exact scene durations (measured on WAV copies, so no drift)
- ✅ Import an existing voiceover instead (duration from FFprobe)
- **Learn:** `async`/`await`, audio formats
- **Done when:** a script produces `voice.mp3` + a JSON list of every word's start/end time

### Phase 3 — Render engine v1 ✅
- ✅ Images/clips → Ken Burns motion → `xfade` transitions (20 kinds) → voice → MP4, rendered in
  small pieces (low memory, 2 at a time) and joined without re-encoding; exact frame counts, so no drift
- ✅ 16:9, 9:16 and 1:1 (crop when shapes are close, blurred-background fill when they aren't)
- ✅ Quick Sync encoding detected automatically, CPU fallback; preview (480p) vs final (1080p)
- ✅ Background render with a progress bar and video player on the project page
- **Learn:** `subprocess`, FFmpeg filter graphs, threads
- **Done when:** a 3-minute video with transitions renders faster than StudioFlow did and stays in sync

### Phase 4 — Web UI v1 + styles ✅
- ✅ **Browse buttons**: voiceover file, images, whole image folder; drag & drop (files are uploaded
  into the project)
- ✅ Images with **any names**: time-named files (`0-06.png`) use their times; numbered/plain names
  (`1.png, 2.png, 10.png`) go in natural order, spread evenly over the voiceover
- ✅ **Editable scene times** with image thumbnails, "paste all times at once", remove one / clear all
- ✅ **Style library (110 choices)**: 59 transitions, 17 camera motions, 22 atmosphere FX (grain,
  vignette, letterbox, flicker, glow, VHS, colour looks…) and 12 one-click style templates
  (documentary, horror, cinematic, bedtime story, retro VHS, noir…). Every one is render-tested
- ✅ Per-scene transition and camera motion in the scenes table
- ➡ The multi-video job queue moved to Phase 8, where batch rendering needs it
- **Learn:** React components, state, file uploads, background jobs
- **Done when:** you make a video entirely from the browser, with the look you want ✅

### Phase 5 — Captions (built, waiting for the first real test on the laptop)
- ✅ Word timings from three sources: the voiceover made here (exact), Groq Whisper
  transcription of an imported voiceover (exact, needs `GROQ_API_KEY`), or the script text
  spread over each scene (estimated, offline)
- ✅ **35 caption styles** with 8 animations: karaoke fill, highlight, bounce, pop, word-by-word,
  typewriter, fade, static; boxed, outlined, neon, serif, comic, viral bold uppercase…
- ✅ Position (bottom / middle / top), words on screen, CAPITALS; Shorts captions sit above
  the app buttons
- ✅ Edit caption text line by line (unchanged lines keep exact timing); `.srt` and `.ass` files
  saved for YouTube or other editors
- ✅ Drawn during the normal render (no extra encoding pass); a new voiceover clears old captions
- Urdu / Hindi: uses Windows' own fonts through libass; check on the laptop
- Later: a local (offline) transcriber as an alternative to Groq
- **Done when:** a Short has animated word-by-word captions burned in, in English and Urdu

### Phase 6 — AI Script Writer
- Provider layer (Claude primary, Gemini secondary), API keys page
- Inputs: topic, reference scripts or competitor video, target length/word count, tone, language
- Output: scenes JSON (narration + timing + image prompt) + title/description/tags
- Topic Ideas, Viral Score (rubric-based)
- **Learn:** prompt design, structured outputs, handling API errors & retries
- **Done when:** a topic becomes a ready-to-render project

### Phase 7 — Visual Prompts & Bulk Images
- Style Presets: upload reference images → AI writes a reusable style description
- Character sheets (name + description + face reference) for consistency
- Bulk generation with progress grid, reroll, approve, ZIP download
- **Done when:** a whole project's scene images are generated in one click, in one consistent style

### Phase 8 — Batch & Autopilot
- Job queue stored in SQLite: line up many renders/voiceovers, live progress, cancel, retry
- Folder of scripts/topics → queued videos, `.done.json` / `.error.txt`, resume after crash
- Autopilot: topic → script → voice → images → render, pausing at checkpoints you choose
- Presets & Brand Kit
- **Done when:** you queue 10 topics at night and have 10 videos in the morning

### Phase 9 — Timeline Editor
- Stage 1: player + waveform + thumbnail track, click to seek
- Stage 2: reorder, trim, swap image, change transition per clip
- Stage 3: per-clip zoom/position/rotation, motion presets
- Stage 4: keyframes, undo/redo, split/ripple delete
- **Done when:** you can fix a bad scene without re-running the whole pipeline

### Phase 10 — Competitor Intelligence v2
- Port StudioFlow's channel cloner to the new engine; store snapshots in SQLite
- Outlier detection over time, thumbnail/title patterns, "send to Script Writer"
- **Done when:** one click turns a competitor's outlier video into topic ideas for you

### Phase 11 — Publishing & Explainer mode
- YouTube upload (OAuth), scheduling, thumbnail upload
- Explainer/doodle render style with an icon library (OpenMoji), 1:1 export
- Caption info-card pop-ups

### Phase 12 — Polish & packaging
- Settings page, logs viewer, error reporting, disk-space cleanup
- One-click installer for Windows

---

## 6. Ground rules

1. **The engine never depends on the UI.** Everything works from Python/CLI first; the UI calls the API.
2. **Secrets live in `.env`** (never committed). Ship `.env.example` instead.
3. **One small step at a time.** Write → run → confirm → commit.
4. **Tests for the tricky parts** (timecodes, timing math, FFmpeg command building).
5. **Official APIs only**: no scraping/automating websites behind a login.
6. **Respect content rights**: reference scripts are for structure analysis. Generated scripts must be original.
