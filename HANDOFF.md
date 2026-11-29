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
- Follow-ups (documented in docs/INTELLIGENCE.md): Autopilot cuts house rules + notes at 2,000 chars silently (pre-existing); POST /api/queue/batch can still enqueue a brief without the duplicate check; `<` in titles shows as &lt; in job names.
- Next: Phase 3 (SQLite) waits for owner approval.
