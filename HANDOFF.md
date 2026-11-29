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
