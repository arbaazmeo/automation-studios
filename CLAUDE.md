# Automation Studios: notes for every session

An all-in-one AI faceless-video tool (script → voice → pictures → captions → music → video) that the
owner will sell later. **FastAPI (Python 3.12+) backend in `studio/`, React + Vite + Tailwind 4
frontend in `frontend/`, FFmpeg for rendering.** Runs on the owner's Windows laptop
(`start.bat` → http://127.0.0.1:7870). `ROADMAP.md` lists the phases (0–13d, 14, 15, 17 done; next:
16 AI video tools, desktop-app packaging, 18 going public, 19 mobile app).

## The owner
- A beginner: explain steps simply, one step at a time. Updating = PowerShell in
  `C:\Users\Arbaa\automation-studios` → `git pull` → `.\start.bat` → Ctrl+F5 in the browser.
- **Security:** keys live only in `.env` (git-ignored). Never print, commit or screenshot keys.
  The health endpoint and settings API only say whether a key is set. Local-only endpoints (folder
  browser, reveal, gateway settings, Whisk bridge) use `local_only`. Voice cloning needs a consent box.
- Budget is tight: prefer free services (Groq, Cloudflare, Pollinations, free music library). "Free mode"
  (`STUDIO_FREE_ONLY`) never uses Claude or Gemini's paid image model.

## Git
- Develop and push on branch `claude/loving-johnson-cyj6ta`. No pull requests unless asked.
- Commit message ends with the trailer lines given in the session's attribution reminder
  (`Co-Authored-By: …` and `Claude-Session: …`). The stop hook needs a clean working tree.

## Run the checks (the Linux sandbox has no venv: make one)
```
python3 -m venv /home/user/as-venv && /home/user/as-venv/bin/pip install -r requirements.txt
/home/user/as-venv/bin/python -m pytest -q -p no:cacheprovider      # ~3 min, 550+ tests
/home/user/as-venv/bin/ruff check . && /home/user/as-venv/bin/ruff format --check .   # line length 100
cd frontend && npm ci && npx vitest run && npm run build
```
Browser checks: Chromium is at `/opt/pw-browsers/chromium` (Playwright is preinstalled; never run
`playwright install`). Servers for manual checks: `STUDIO_PROJECTS_DIR=… STUDIO_QUEUE_DB=… uvicorn studio.api.main:app`.
Note `start.bat` runs `npm install` every start, so new frontend packages reach the owner's PC.

## Where things are
- `studio/render.py`, `export.py`, `captions.py`, `fonts.py` (libass size fix), `cancel.py`: video engine.
- `studio/script_writer.py` (Claude / Gateway / Groq / Gemini), `image_studio.py` (Whisk / Gateway / Gemini /
  Cloudflare / Pollinations, safe rules, prompt list, import), `autopilot.py` (SQLite queue `queue.db`,
  steps script→voice→pictures→captions→music→render, checkpoints), `rules.py` (safe-content rules,
  house rules, block list), `whisk.py` + `extension/whisk/` (Google Whisk browser extension bridge),
  `youtube.py` + `publish.py` (OAuth + resumable upload), `backups.py` (project versions), `logs.py`,
  `maintenance.py` (storage), `updater.py` (git-based update button), `intelligence/` (YouTube Intelligence engine,
  separate from video production: see `docs/INTELLIGENCE.md`; boundaries enforced by `tests/test_boundaries.py`),
  `contracts/` (data shapes shared by both engines, e.g. `TopicBrief`).
- API routers in `studio/api/`; React pages in `frontend/src/pages/`, editor in `frontend/src/timeline/`,
  animation helpers in `frontend/src/fx/` (Motion for React + Anime.js; calm in the timeline editor).
- Transitions and motions start as "none": nothing is added unless the user picks it.
- Gotchas: Tailwind's `@keyframes spin` is reserved (use other names); don't put `filter`/`backdrop-filter`/
  `transform` on ancestors of pop-ups (breaks `position: fixed`); Cloudflare blocks the Python-urllib
  User-Agent (use `studio.net.USER_AGENT`); drawbox `t` is thickness, not time.

## Design work
Use the installed helpers: `.claude/skills/design-taste-frontend` (design rules; written for marketing
sites, so apply its system/motion/consistency rules to this tool UI, not its "one section per screen"),
`design/awesome-design-md/` (84 DESIGN.md references) and our own `/DESIGN.md` (the look that was chosen:
dark, hairline, one cyan accent, lucide icons, quiet motion: read it before touching UI),
`.claude/skills/playwright-cli` (browser checks; needs `npm i -g @playwright/cli` in a new sandbox and a
`.playwright/cli.config.json` pointing at `/opt/pw-browsers/chromium` with `--no-sandbox`).
The AI gateway (OmniRoute or any OpenAI-compatible address) is set in Settings; only official free
tiers and the user's own accounts.

## Launch video (`/brag-slim`)
`.claude/skills/brag-slim` (from github.com/latent-spaces/brag, MIT) makes a short launch video of the project:
ask "let's /brag". It writes to `brag-output/` (git-ignored). The first video (22 s, `brag-output/brag.mp4`) was made
from screenshots of the running app with made-up demo data (a fake YouTube channel, no keys) and a soundtrack
written as code. Only `/brag-slim` is installed in the repo (no bundled assets).
The full `/brag` (Hyperframes) run: video in `brag-output-<timestamp>/` (composition + brag.mp4), made with the
Hyperframes CLI (`npx hyperframes check` / `render`, Node 22.19+, FFmpeg, Chrome; nothing to install, telemetry
switched off with `npx hyperframes telemetry disable`) and the bundled CC BY music (credit in share-copy.txt).
On the owner's PC: `npx skills add https://github.com/latent-spaces/brag --skill brag`, then say "let's /brag --full".

## Looked at and not used
- `claude-mem` (memory plugin): this file is the project memory instead; it records everything (keys too).
- `headroom` (LLM context compression): tested, 0% saving on our prompts (prose) and a 370 MB install.
  Maybe revisit for Phase 14 (long competitor transcripts) or for the owner's own Claude Code on the PC
  (`headroom wrap claude`, run by the owner).

## Task observer (switched on by the owner)
The `task-observer` skill (`.claude/skills/task-observer`) is active in every session: a SessionStart hook
(`.claude/hooks/task-observer-start.sh`, registered in `.claude/settings.json`) and the block below.
Observations are kept in `skill-observations/` and committed with the work. To switch it off, delete the
hook entry in `.claude/settings.json` and this section.

```text
(task-observer activation block — template of v3.12.0)
Before the first tool call of any session, the first turn after a
compaction included, and before writing or proposing a plan, invoke the
task-observer skill AND run its Session Start Protocol: loading alone
activates nothing, and a harness note not to re-execute earlier skills does
not cover this protocol. The first call is one batch: an `ls` of the
workspace path below, the skill load and its per-skill lookup. A host that
requires its plan call first puts it in that batch, the protocol as its
first item, revised after the scan. Every turn with a tool call counts,
however simple it looks. Report a step you did not run in one line before
the answer when the user can act on it; every skipped step is recorded in
session-starts.log, which the user can read. If the skill does not resolve,
tell the user in your first reply, never only in a log, naming the probe
(the skill listing, or the directory on disk); re-check the listing on
every later turn with a tool call and run the protocol the first time it
resolves. On disk but unlisted, or refused ("Unknown skill"): read its
SKILL.md directly and run the protocol; that is the activation, said once.

After each task, list this session's observation records and append, in the
same turn, a one-line summary of that listing to checkpoints.log (ids and
titles, or "none logged" plus one line per user correction and per
incident, each with why it is not an observation), never from memory. The
reply names what was logged, or says nothing was logged, in one line;
details are in checkpoints.log. It catches a skill that never ran.

The task-observer workspace for this project is:
  /home/user/automation-studios/skill-observations
Every path the skill uses derives from that root, never from the working
directory. A subagent dispatched by a session that runs this protocol does
not run it and does not write to the log; it reports its findings to its
caller.
```
