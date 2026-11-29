# YouTube Intelligence Platform: architecture and decisions

Two independent engines, one small shared interface.

```
Video Production Engine (existing, untouched)      Intelligence Engine (studio/intelligence/)
script_writer, image_studio, voiceover,            core/      pure research maths (no I/O)
captions, render, autopilot, publish, projects     sources/   YouTube Data API (more can follow)
            \                                      storage.py repository interface (+ JSON today)
             \   studio/contracts (TopicBrief)     service.py use-cases (follow, refresh, ...)
              \________ shared data shapes ________/
                          studio/api/intelligence_api.py  (the only place both are wired together)
```

## Rules (enforced by `tests/test_boundaries.py`)
- `studio/intelligence/` may import only `studio.config`, `studio.youtube` (the signed-in
  YouTube connection, through `api_get`), `studio.contracts` and itself.
- `studio/intelligence/core/` imports nothing from the app.
- `studio/contracts/` imports nothing from the app.
- No production module imports `studio.intelligence`. Only the API layer wires the two.
- Every number is measured data from an official source, with `fetched_at`. AI interpretation
  is always labelled as such (`Evidence.kind`). Unavailable data is shown as unavailable.

## Decisions (approved by the owner)
1. Intelligence research data, history and saved topics go to SQLite (Phase 3). Project JSON
   files and the Autopilot queue stay as they are.
2. `/api/competitors` stays as an alias of `/api/intelligence`.
3. Trends start with YouTube's official `mostPopular` chart; paid trend providers can be added
   later behind a `Source`-style interface.
4. Thumbnail analysis uses an optional, provider-independent vision model; the core engine
   never requires it.
5. Monitoring runs while the desktop app is open; the job interface allows a background
   service later.
6. YouTube quota is tracked, guarded and shown; the engine never exceeds it silently.

## Phases
1. Foundation: package, contract, repository interface, API alias, boundary tests. (done)
2. Handoff: "send to Script Writer" using `TopicBrief`.
3. SQLite storage with a `user_id` column, history and saved topics.
4. Measured analysis: pillars, title patterns, cadence, channel comparison.
5. AI interpretation (labelled), topic generation and originality check.
6. Opportunity scoring with documented factors.
7. Monitoring, alerts and the quota counter.
8. Optional thumbnail analysis.
9. SaaS readiness (auth interface, per-user storage, job queue, quotas).
