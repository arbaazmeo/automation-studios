# Handoff

One entry per finished or blocked item: what was done, evidence (tests/screenshots), what is not verified live, what needs the owner.

## Phase 14 — Competitor Intelligence (pipeline run 1)
- Done: studio/competitors.py, API /api/competitors, Competitors page. Checks: pytest 579, ruff, vitest 52, build, Chromium screenshot with a pretend YouTube.
- Reviewer found 9 issues; fixed dotted handles, half-saved channel on failed first read, stray prompt text in titles, typical-views baseline, quota wording, growth baseline, odd files, UI loading state.
- NOT verified live: real YouTube Data API (needs the owner connected in Publishing; channels.list forHandle and playlistItems are documented but untested against Google).
- Needs owner: try Competitor Intel with one real channel and say what looks wrong.

## Intelligence Phase 1 — Foundation (pure refactor)
- Done: studio/intelligence (core, sources, storage, service), studio/contracts (TopicBrief), API at /api/intelligence + /api/competitors alias, tests/test_boundaries.py. Old studio/competitors.py removed (logic moved, behaviour identical, data file unchanged).
- Checks: pytest 586, ruff, vitest 52, build, Chromium screenshot (no console errors). Tests edited: tests/test_competitors.py only (how the clock and limits are injected).
- Backup: local git tag backup/before-intelligence-phase1 (commit 63658be); the remote refused the tag push, but the branch already had that commit.
- Next: Phase 2 (handoff to Script Writer) waits for owner approval.

## Intelligence Phase 2 — Handoff (TopicBrief -> Script Writer / Autopilot)
- Done: contract tightened (server id + time, strict fields, ids/urls/times validated), mapper (research -> reference only, escaped, never cut), POST /api/intelligence/{ch}/briefs, POST /api/handoff/script-writer and /autopilot (idempotent by content fingerprint + lock), Competitor Intel buttons, Script Writer banner with restorable copy, JobOptions.brief in Autopilot.
- Checks: pytest 617, ruff, vitest 59, build, Chromium flow (queue twice = 1 job, load with typed text keeps a copy, restore/swap keeps edits, damaged pending brief explained, plain visit unchanged). Independent reviewer: 7 findings, 5 fixed (restore clobber, unlisted overwritten fields, stale card results, fingerprint too coarse, line-separator handling).
- Not verified live: real YouTube + a real AI provider writing from a brief (all faked in tests).
- Follow-ups (documented in docs/INTELLIGENCE.md): Autopilot cuts house rules + notes at 2,000 chars silently (pre-existing); (fixed: POST /api/queue/batch now refuses `options.brief` with a 400; each video card in Batch & Autopilot shows "Research brief sent: Yes/No" with the brief id and length, never the text); `<` in titles shows as &lt; in job names.
- Next: Phase 3 (SQLite) waits for owner approval.

## Fix: Groq 404 / Gemini 404 (model ids retired by the providers)
- Cause: the Groq backup model (llama-3.3-70b-versatile) was hard-coded and the error shown was only the BACKUP's, so the main model's failure was hidden; Gemini's default (gemini-2.5-flash) is no longer offered to new accounts.
- Fix: model ids are settings only (STUDIO_GROQ_MODEL / _BACKUP_MODEL, STUDIO_GEMINI_MODEL / _BACKUP_MODEL, editable in Settings > AI models), every model's failure is reported, Gemini got a backup model, and Settings > AI models can TEST what a key can really use.
- Defaults chosen but NOT verified against the providers (docs hosts blocked in the sandbox): Groq openai/gpt-oss-120b + openai/gpt-oss-20b, Gemini gemini-3.8-flash + gemini-2.5-flash. Use the Test buttons on your PC.
- Not changed: Gemini image model ids (image_studio.py), Groq Whisper (captions.py).

## Fix: "Voice service error: No audio was received"
- Provider: Microsoft Edge voices through the free edge-tts package (no key). That sentence is edge-tts itself (NoAudioReceived): the service ended a turn with no audio. ElevenLabs (paid) is used only for voices named eleven:...
- Likely triggers (could not be reproduced here: the sandbox cannot reach Microsoft): a scene with nothing speakable (emoji/symbols only), a voice name Microsoft no longer serves, or a busy/throttled moment.
- Fix: emoji/Markdown marks are not sent to the voice (the script itself is unchanged); symbol-only scenes and malformed voice names are refused up front with a clear message; empty answers are retried 3 times; the audio must be real MP3 (size + header) or it is rejected and removed; errors name the scene, the voice and the reason; ElevenLabs answers without audio are errors.
- Not changed: Autopilot, Intelligence, TopicBrief, settings.
- Needs the owner: Voice Lab > preview a voice on the PC (that is the real provider test).

## Fix 2: "Scene 7 ... answered with no audio for en-AU-WilliamMultilingualNeural (894 characters)"
- The free Microsoft service is a WebSocket (no key, no region): the connection was accepted, then it ended the request with no audio. That is about the TEXT of that scene (or its length), not about login or the voice name. The exact sentence cannot be known without the scene text.
- Fix: a refused text is cut at sentence boundaries (halves, repeatedly) to find the sentence Microsoft refuses; the pieces are joined in order with measured offsets; one refused sentence gets a plain-punctuation second chance; invisible/invalid characters are removed before sending; hiccups (429/5xx/timeouts) are retried with 1s/2s/4s waits, refusals (400/401/403/404) are not; all failing scenes are reported once each.
- New: Settings > Voice check (paste a scene, see which sentence fails). API POST /api/voices/check.
- Real Microsoft test: NOT possible from the sandbox (no route to speech.platform.bing.com). Owner: use Settings > Voice check with the scene 7 text.

## /brag-slim installed and run
- Installed the single-file skill into .claude/skills/brag-slim (the full /brag needs Hyperframes and 17 MB of assets: not installed).
- First video: brag-output/brag.mp4 (22 s, 1920x1080, 30 fps; git-ignored), brag.jpg, share-copy.txt, brag-plan.md. Screens are the real app with demo data; claims shown: free voices, free AI tiers, YouTube upload (all true today). No price or web address (not on sale yet).
- Owner: watch it; say which scene/tone to change (e.g. "--tone polished", vertical for Shorts).

## Hyperframes + full /brag
- Hyperframes 0.10.10 used through npx (no install into the repo); telemetry disabled; its optional usage-note command was not run.
- Output (git-ignored): brag-output-2026-12-02-213544/brag.mp4 (22 s, 1920x1080, check passed with 0 errors and 0 warnings, rendered with --quality delivery), composition/, brag-plan.md, composition-brief.md, share-copy.txt (carries the CC BY music credit).
- The 17 MB bundled music/SFX of /brag are NOT committed to the repo.
