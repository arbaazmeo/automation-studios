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

### Phase 5 — Captions ✅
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
- ✅ **Caption look upgrade:** 51 styles in 6 categories (Trending, Word by word, Karaoke,
  Bold & fun, Clean, Cinematic); 16 free fonts bundled with the app (Anton, Bebas Neue, Bangers,
  Poppins, Luckiest Guy…) so every computer draws them the same; coloured "pill" behind the
  spoken word, glow, pop with overshoot, wobble, slide; one key word per caption coloured
  automatically; bigger captions on Shorts
- ✅ **Hover a style to see it play on your own video** (5-second sample, made once, then reused)
- ✅ Urdu / Hindi words switch to bundled Noto Nastaliq Urdu / Noto Sans Devanagari fonts
- Later: a local (offline) transcriber as an alternative to Groq
- **Done when:** a Short has animated word-by-word captions burned in, in English and Urdu

### Editor Studio (Phases 6–10): a CapCut-style editor, kept simple
Order chosen so each step builds on the last and nothing has to be rebuilt later. Features are
*inspired by* popular editors (same kinds of controls and effects), never copies of their
templates, names or artwork.

### Phase 6 — Tracks & sound ✅
- Project gets **audio tracks** next to the picture track: voice, **music** and **sound effects**
- Each sound: start time, trim, volume, fade in/out, loop; music **automatically ducks**
  (gets quieter) while the voice speaks
- **Free music library** (Openverse, only licences that allow YouTube/commercial use) with
  one-click add and an automatic credits text for the video description; or upload your own
- **Done when:** a video has background music that dips under the voice, plus a sound effect
- ✅ **Built-in sound library:** 8 looping music beds and 22 sound effects made by the app
  itself (no internet, no licence, no credit); first start prepares them in the background
- ✅ "Add music…" / "Add sound effect…" open a pop-up: categories, ▶ listen, + Add; online
  search (Openverse / Internet Archive) is a second tab with one-click mood chips

### Voice Lab ✅ (added after Phase 6)
- ✅ The full Microsoft voice catalogue (400+ voices, 140+ languages and accents), cached
  for offline use; search by name, language, gender, style; multilingual voices
- ✅ **Auto voice:** finds the script's language (writing system, then a language detector)
  and picks the best voice; also an "✨ Auto" button in the project's voice step
- ✅ Pitch control; "try your own text" with any voice
- ✅ **Voice design** (describe a voice → 3 samples → save) and **voice cloning**
  (recordings + consent checkbox) through ElevenLabs; designed/cloned voices work in projects
  with exact word timings
- Later: a local, offline cloning model as an alternative to ElevenLabs

### Professional app layout ✅ (added after Phase 6)
- ✅ Sidebar app with pages: Dashboard, Projects, Voice Lab, Sound Library, Settings, and
  "coming soon" pages for the AI tools
- ✅ Project editor in 5 steps (Script & voice → Images & timing → Captions → Music & sounds
  → Style & export); every page has its own address (Back/Forward and bookmarks work)
- ✅ Settings page for API keys (saved to `.env`, never shown again)

### Phase 7 — Timeline editor screen ✅
- ✅ **Live preview player** drawn by the browser (no render needed): pictures with their
  camera motion, crossfades, captions in the chosen style, music and sounds with fades and
  ducking, all following the playhead
- ✅ **Multi-track timeline:** picture, captions, voice (waveform), music and sound FX
  (waveforms); ruler, playhead, zoom (Ctrl + wheel, slider, fit), snapping with a guide line
- ✅ Drag to move, drag edges to trim, drag a picture onto another scene to swap them,
  split at the playhead (S), delete, **undo / redo** (100 steps), keyboard shortcuts
- ✅ Inspector: scene (replace picture, transition, motion), caption (text, keeps word
  timing), sound (start, length, volume, fades, loop, ducking), voice volume
- ✅ Saves by itself; every edit is checked on the server and saved completely or not at all
- ✅ Timeline rules have their own unit tests (`cd frontend`, `npm install`, `npm test`)
- Effects track moves to Phase 9 (effects on a time range)

### Phase 7b — Pro editor workspace ✅ (CapCut-style, added after Phase 7)
- ✅ The Timeline step fills the whole window (only the project's step tabs stay on top):
  media panel · player · inspector, timeline below with a draggable divider
- ✅ **Overlay layers**: pictures and clips on top of the scenes (picture-in-picture, green
  screen); drag from the media panel onto the timeline, move between layers
- ✅ Inspector tabs **Video** (Basic · Remove BG · Mask · Retouch), **Adjust**, **Animation**, **AI**
  - Basic: scale (uniform or not), position, rotate, align buttons, framing (auto reframe:
    fill / fit / blur sides), opacity + blend modes, stabilize, enhance quality, reduce noise,
    remove flickers, motion blur
  - Remove BG: **chroma key** with colour picker + screen eyedropper, intensity, feather edge,
    clean up edge (live in the preview through WebGL, exact in the render)
  - Adjust: brightness, contrast, saturation, exposure, temperature, sharpen, vignette
- ✅ Everything above is in the **render** too, checked by tests that read rendered pixels
- ✅ Tracks can be dragged into any order (captions on top by default) and locked
- ✅ Mirrored waveforms on voice / music / sound FX, and a live **level meter**
- ✅ **Platform preview**: YouTube Shorts, Instagram Reels, TikTok (9:16), YouTube (16:9),
  Instagram post (1:1) screens drawn over the player, with a safe-area guide for captions
- ✅ The chosen ratio is remembered and only changes when you change it (all steps);
  picking a new ratio in the editor adds it to the project
- ✅ Fixed-width timecode (00:00:00:00), hand cursor on everything clickable, resize cursors

### Phase 8 — Caption editor ✅
- ✅ Click a caption on the timeline: tabs **Text · Style · Animation · Position**, with a
  switch between **All captions** and **This caption only**
- ✅ Style: template, font (all bundled fonts), size, bold / italic / CAPITALS, letter spacing,
  text / spoken-word / key-word colours, outline colour and width, shadow, glow, background
  box (all captions), word pill and its colours
- ✅ Animation: word animation, plus **in** (fade, pop, slide up, zoom), **out** (fade, pop,
  slide down, zoom) and **loop** (pulse, wobble) animations
- ✅ Position: top / middle / bottom, or **drag the caption on the video** to put it anywhere
- ✅ **Single words**: emphasize (key colour, bigger, bold), colour, size, bold, italic
- ✅ Everything is in the render (layered: template → all captions → one caption → one word),
  live in the preview, and undoable; editing a caption's text keeps its look
- ✅ The Captions step has the same controls for all captions; picking a template resets the
  look (keeping where you dragged the captions)
- ✅ Hover a caption template to see it play on your own video (from Phase 5)
- ✅ Timeline extra: the playhead **stops at every cut** while you drag it (like CapCut),
  cut markers on the ruler, ↑ / ↓ jump to the previous / next cut

### Phase 9 — Effects & transitions pack ✅
- ✅ **Effects track**: 27 effects on any stretch of the video, across scene cuts:
  - Basic: fade in/out from black or white, flash, strobe
  - Retro: TV static, black noise, VHS, old film
  - Glitch: glitch, RGB split, pixelate
  - Motion: shake, zoom pulse, zoom in, zoom blur
  - Light: light leak, film burn, dream glow
  - Colour: black & white, sepia, invert, colour cycle, blur, vignette, mirror
- ✅ Each effect: move, trim, split, delete, change effect, intensity (0–100)
- ✅ 6 new transitions made by the app: flash, glitch, spin, pull in, pull out, zoom blur
  (65 transitions in total); Transitions tab applies to one scene or to every scene
- ✅ **Hover previews** for every effect and transition, rendered on your own pictures
  (2 seconds, cached); live quick versions in the editor's player
- ✅ Effects are rendered on the whole video's clock, so they line up exactly with
  captions and cross scene cuts; tests render every effect and check the pixels

### Phase 9b — Timeline freedom ✅ (added after Phase 9)
- ✅ 👁 hide / 🔊 mute buttons next to the lock on every track (left out of the export too;
  the Export step warns)
- ✅ Grab the playhead anywhere along its line
- ✅ The voiceover is a movable clip (its captions move with it)
- ✅ Lanes for text, effects, overlays, music and sound FX; drag clips between lanes and
  between Music and Sound FX; a thin "+ new lane" appears while dragging
- ✅ Resizable track heights; 21 more effects (48 in total)

### Phase 10 — Text & overlays ✅
- ✅ **Text track**: 12 templates (titles, neon, cinematic, comic, subtitle, quote,
  hand-written, lower-third, label, headline box, gaming); type multi-line text, full style
  controls, in / out / loop animations, drag it on the video; drawn exactly by libass
- ✅ **Stickers**: 67 emoji stickers (Twemoji, CC-BY 4.0, credit added automatically)
- ✅ **Logo watermark** in one click (corner, whole video, a little see-through)
- ✅ **Masks**: circle, rectangle (rounded), heart, star, split; size, feather, invert;
  with the chroma key; live in the player and exact in the render
- ✅ **Overlay animations**: fade, slide (4 ways), zoom, pop, with their lengths
- ✅ **Speed** for video clips and video scenes (0.25× – 4×)
- Later: keyframes (animate any setting over time), more sticker packs, GIF stickers

### Phase 11 — AI Script Writer ✅
- ✅ Provider layer: Claude first (structured output, adaptive thinking, refusal fallback),
  Gemini as backup when Claude isn't set up or fails
- ✅ Inputs: topic, a reference script or competitor transcript (pasted), length, format
  (Short / long), tone, language, audience, extra notes
- ✅ Output: scenes (narration + seconds + picture prompt), title, description, tags,
  thumbnail text; everything editable
- ✅ Topic ideas for a niche, scored; Viral Score from a fixed six-part rubric, rescore after edits
- ✅ One click turns the script into a project (scenes with prompts, cover text, publish info)
- ➡ Fetching a competitor's video transcript from a YouTube link moves to Phase 14

### Phase 12 — Image Studio (Whisk-style) ✅
- ✅ A library of reference pictures (characters, settings, art styles) with notes,
  shared by every project
- ✅ A project's "look": up to 3 characters + a setting + a style + the style in words;
  every scene is drawn with it by Gemini's image model (`gemini-3.1-flash-image`,
  falling back to `gemini-2.5-flash-image`), in the project's shape
- ✅ Per scene: edit the prompt, draw 1/2/4 candidates, pick one, restyle the current
  picture (AI stylize); "Draw all missing" / "Redraw every scene" in the background with
  progress and Stop; ZIP download
- ➡ AI expand (outpainting) and AI remove need a mask editor: moved to Phase 16
- ✅ "Instructions for every picture" box (consistency rules) and "Follow the voiceover":
  each picture is told what the narrator says before, during and after it
- ✅ Made elsewhere (Google Whisk…): "Match prompts to the voice" (the AI writer rewrites
  every prompt in story order with the same characters), copy one / all prompts or a
  .txt, and "Import pictures" puts them on the scenes in order (reorder before saving)

### Free mode ✅ (added after Phase 12)
- ✅ One switch on the Settings page: the AI tools only use free services, never paid ones
- ✅ Script Writer: Groq (free: gpt-oss-120b, then Llama 3.3 70B) → Gemini free tier;
  Claude only when free mode is off
- ✅ Image Studio: Cloudflare Workers AI (FLUX schnell, free daily allowance) →
  Pollinations (no account); Gemini's image model only when free mode is off
- ✅ Each service falls back to the next when busy, out of free quota or unreachable

### Phase 13 — Batch & Autopilot ✅
- ✅ Job queue stored in SQLite (`queue.db`): many videos lined up, live progress per step,
  Stop, Try again from the failed step (finished steps are never repeated), remove / clear
- ✅ Batch: one topic per line (the AI writes each script) or script files / pasted
  scripts (`---` between videos); one set of options for the whole batch (shape, length,
  language, voice, theme, art style, captions, music, where to save)
- ✅ Autopilot: script → voice → pictures → captions → music → render, on the free services
  (Groq / Gemini scripts, Cloudflare / Pollinations pictures, free music library)
- ✅ Checkpoints: optionally pause for your OK after the script or the pictures; the queue
  moves on to the next video meanwhile
- ✅ Resumes after the app closes or crashes; one video at a time; never overwrites
  an earlier video; no music found = a warning, not a failure
- **Done when:** you queue 10 topics at night and have 10 videos in the morning

### Phase 13b — Instructions, safety and Google Whisk ✅ (added after Phase 13)
- ✅ "Instructions for this video" box on every project (Script & voice step, Image Studio,
  and per batch); new projects start with your **house rules** (Settings)
- ✅ Safe-content rules always on (script writer, picture prompts, pictures, Pollinations'
  `safe` filter) + a block list of words that never reach a picture prompt
- ✅ Automatic videos stop for your OK on the pictures by default
- ✅ "Paste image prompts from another chat": numbered lists go on the scenes in order
- ✅ Google Whisk through a browser extension (`extension/whisk`): the user's own Whisk
  makes every picture (Image Studio, Draw all, Autopilot). Unofficial and untested against
  the live Whisk page: the selectors may need tuning

### Phase 13c — New look ✅ (added after Phase 13b)
- ✅ A glassy "aurora" design for the whole app: new deep-blue palette, drifting colour
  background, spotlight cards that glow under the mouse, animated gradient hero border,
  sliding menu / tab highlights, springy buttons, page transitions, scroll-reveal sections,
  counting numbers, a feature ribbon, 3D-tilt tool cards (Motion for React + Anime.js text
  animation); switched off for "reduced motion" and calmer in the timeline editor

### Phase 13d — AI gateway (OmniRoute) ✅
- ✅ Settings → "AI gateway": an address for any OpenAI-compatible gateway (OmniRoute at
  `http://localhost:20128/v1`, LiteLLM, OpenRouter…) + optional key + model. The Script
  Writer / prompt planner / Autopilot try it first (before Groq); pictures can go through its
  `/images/generations` too. A "Test the connection" button lists its models.

### Phase 14 — Competitor Intelligence ✅
- ✅ Follow channels by link, @handle or id (YouTube Data API through your connected channel; free quota)
- ✅ Snapshots at every refresh (last 30), growth since the last one, outlier videos
  (≥ 2× the channel's typical views; videos under 3 days old are left out)
- ✅ Topic ideas that learn the pattern of the outliers (never their wording)
- ➡ Competitor transcripts are still pasted by hand: YouTube only gives captions of your own
  videos through its official API, and we don't scrape (owner can decide to add a scraper later)
- Not verified live: written against YouTube's documented API, tested with a pretend YouTube

### Phase 15 — Publishing ✅
- ✅ Connect your own YouTube channel (Google OAuth "Desktop app" client, PKCE; the app keeps only
  a refresh token in `library/youtube-token.json`); step-by-step guide on the page
- ✅ Edit the title, description, tags, category, language (pre-filled by the Script Writer);
  music credits added to the description once; `#Shorts` for short vertical videos; checks of
  YouTube's limits before anything is sent
- ✅ Upload in resumable pieces with progress, resume after a dropped connection and Stop;
  Private / Unlisted / Public / Schedule (uploaded private, public at the chosen time);
  "AI-made content" and "made for kids" answers; the project's cover as the thumbnail
- ✅ "Copy title / description / tags" + thumbnail download for uploading by hand
- ✅ A history of what was uploaded; "Publish" links in the project and in finished Autopilot videos
- Not tested against the live Google (blocked in the build sandbox): built and tested against a
  pretend Google that follows the documented API

### Phase 16 — AI video tools
- Background removal without a green screen, retouch (face/body), relight, lip sync,
  AI movement (picture → moving clip), camera tracking, AI remix
- Each needs an AI model or service; we'll choose per feature (local model where the
  laptop can run it, otherwise a paid API) and show the cost before using it
- Until then these appear in the editor marked "Soon"

### Phase 17 — Reliability & packaging ✅ (installer .exe still to do)
- ✅ Automatic project versions (kept every few minutes while you edit, newest 30): "Versions"
  button in a project to go back; "Save a version now"; a restore keeps what it replaced
- ✅ Problems log (`logs/studio.log`, keys hidden) with Refresh / Copy / Download / Clear in Settings
- ✅ Storage card: where the space goes, "Free up" for previews, unused AI pictures and the cache
  (finished videos and your files are never touched); a warning below 3 GB free
- ✅ Update button (Settings → Updates): check, update now (git pull, packages and dashboard only
  when needed), then restart start.bat; refuses when you edited files by hand
- ✅ start.bat sets up Python by itself on first start and explains what is missing (Python, Node, FFmpeg)
- ➡ A one-click Windows installer (.exe, shortcut, uninstaller) needs a Windows build machine:
  moves to the desktop-app packaging step (with signing, for selling)

### Phase 18 — Going public (later)
- User accounts and sign-in, subscription plans and billing, usage limits per plan
- Hosting the app online (today it runs on your own computer)

### Phase 19 — Mobile app (after the desktop app sells)
- First: a phone "remote" for the desktop app (start Autopilot, follow progress,
  download videos) — about 1-2 weeks, almost free
- Then: a cloud version (the Python engine on a server) with an Android app built in
  React Native / Expo (one codebase for Android and iPhone), Play Store first ($25 once),
  App Store later ($99 a year, needs a Mac); about 2-3 months for the Shorts flow,
  2-3 more for a full touch editor
- Reuses the AI logic, caption styles, templates, effects, stickers and the timeline
  model; the screens are redesigned for touch

---

## 6. Ground rules

1. **The engine never depends on the UI.** Everything works from Python/CLI first; the UI calls the API.
2. **Secrets live in `.env`** (never committed). Ship `.env.example` instead.
3. **One small step at a time.** Write → run → confirm → commit.
4. **Tests for the tricky parts** (timecodes, timing math, FFmpeg command building).
5. **Official APIs only**: no scraping/automating websites behind a login.
6. **Respect content rights**: reference scripts are for structure analysis. Generated scripts must be original.
