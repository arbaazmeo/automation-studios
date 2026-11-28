# Multi-agent build system for Automation Studios

Goal: finish the roadmap (Phases 14, 16, packaging, 18, 19) with as little hand-holding as
possible. This is a plan for Claude Code sessions and sub-agents that work on this repo.
It does not change the product.

## Honest limits (read first)
No system can promise "no mistakes" or "done by morning". What this design guarantees is that
every change is checked by tests, by a second reviewer agent and in a real browser before it is
pushed, and that anything the agents cannot prove is reported rather than hidden.
Some work cannot be done unattended, whatever the agents are:
- **Real-service checks** (real Whisk, a real YouTube upload, Google sign-in): need the owner's
  accounts and browser. Agents test against fakes and mark these "not verified live".
- **Windows `.exe` installer and code signing**: needs a Windows machine and a paid certificate.
- **Paid APIs and billing (Phases 16, 18)**: need the owner's decision on cost and keys.
- **App Store / Play Store accounts (Phase 19)**: need the owner's identity and fees.
Agents stop at these gates and write them into `HANDOFF.md`; they never guess.

## The team (one job each, one-way hand-off)
| # | Agent | Receives | Decides | Passes on |
|---|-------|----------|---------|-----------|
| 1 | **Conductor** | `ROADMAP.md`, `CLAUDE.md`, `HANDOFF.md`, last run log | Which single phase item is next; whether a gate (see limits) blocks it | A one-page **Task Card** (goal, files, done-test, risks) |
| 2 | **Architect** | Task Card, existing code | The smallest design that fits the current modules (FastAPI `studio/`, React `frontend/`); which free service to use (Free mode rules) | **Design Note** (API shape, data, UI sketch, test list) |
| 3 | **Builder: backend** | Design Note | Code in `studio/`, tests first | Branch diff + failing-then-passing tests |
| 4 | **Builder: frontend** | Design Note, `DESIGN.md`, `design-taste-frontend` skill | Pages/components in `frontend/src/`, calm motion, lucide icons | Branch diff + vitest tests |
| 5 | **Verifier** | Both diffs | Runs `pytest`, `ruff check`, `ruff format --check`, `vitest`, `npm run build`; drives the UI with the `playwright-cli` skill (Chromium) and takes screenshots | Pass/fail report with evidence |
| 6 | **Reviewer** (fresh context, never saw the build) | Diff + Task Card + `CLAUDE.md` | Correctness bugs, security (keys, `local_only`, consent box), scope creep, owner-beginner clarity | Findings list; blocking ones go back to step 3/4 |
| 7 | **Scribe** | Approved diff | Updates `ROADMAP.md`, `CLAUDE.md` gotchas, `DESIGN.md` if the look changed | Doc commit |
| 8 | **Releaser** | Everything above green | Commits with the required trailers, pushes only `claude/loving-johnson-cyj6ta`, no PRs unless asked | Commit hash + `HANDOFF.md` entry |
| 9 | **Observer** | Run log, user corrections, errors | Which lessons are real (evidence needed) | Observation records via the `task-observer` skill, staged for approval |

Flow: 1 → 2 → (3 ∥ 4) → 5 → 6 → (fix loop) → 7 → 8 → 9 → back to 1.
Only one phase item is in flight at a time, so the working tree is always understandable.

## Rules every agent follows
- Keys live only in `.env`; never print, log, commit or screenshot them (logs already redact).
- Free services first; Free mode never calls Claude or Gemini's paid image model.
- Local-only endpoints use `local_only`; voice cloning keeps its consent box.
- Transitions/motions default to "none". UI follows `DESIGN.md` (dark, hairline, one cyan accent).
- Explain results to the owner in plain words, one step at a time.
- Nothing is called "done" without evidence: a test run, a screenshot, or "not verified live".

## Error handling
| Failure | Response |
|---------|----------|
| Test or lint fails | Builder fixes root cause, max 3 rounds; never skip, delete or loosen a test |
| Same failure 3 times | Stop that item, write the cause and what was tried to `HANDOFF.md`, move to the next item |
| Reviewer blocking finding | Back to Builder with the finding quoted; Reviewer re-reads the new diff |
| Network host blocked in sandbox | Test against a fake; mark "not verified live"; never fake a pass |
| Push rejected | `git fetch` + merge (no force, no rebase), re-run checks, push again |
| Context runs out | Conductor restarts from `HANDOFF.md` + git log; state is in files, not memory |
| Dirty tree at stop | Releaser commits or reverts own work; never leaves half-done changes |
| A task needs a gate (see limits) | Skip it, record it, continue with the next item |

## Self-improvement loop
1. After each item the Observer lists real events: user corrections, repeated errors, review
   findings that came up twice.
2. Each becomes an observation record (`skill-observations/`) with its evidence.
3. Repeated findings become a one-line rule in `CLAUDE.md` or a new test, so the same mistake
   is caught automatically next time. Changes to skills are staged and need owner approval.
4. Once a week the Conductor reads the observations and the `HANDOFF.md` failures and reorders
   the roadmap (what keeps failing gets smaller tasks).

## Suggested order
1. Phase 14 Competitor Intelligence (free: public transcripts, local analysis).
2. Phone "remote" first step of Phase 19 (cheap, reuses the API).
3. Phase 16 tools that run locally on the laptop, one at a time, with the cost shown first.
4. Desktop-app packaging (gate: Windows machine).
5. Phase 18 going public (gate: owner decisions on plans and billing).

## How to run it
- In Claude Code, start the Conductor: "Read `docs/MULTI-AGENT.md`, `ROADMAP.md`, `HANDOFF.md`
  and do the next item through the full pipeline."
- Roles 2–9 run as sub-agents (Agent tool) with a prompt that carries only the hand-off for
  their step, so the Reviewer sees the work fresh.
- To run unattended on a schedule, a scheduled task can start the Conductor each night; it
  must stop at gates and leave a `HANDOFF.md` entry for the morning.
