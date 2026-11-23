# Automation Studios: design system

A calm, dark, tool-first interface for making videos. Reference points: Linear's density and hairlines,
Runway's cinematic darkness. Built with the taste-skill rules (one system, restrained motion, no gimmicks)
and `design/awesome-design-md/` as the source of patterns. The code is the source of truth:
tokens live in `frontend/src/index.css` (`@theme`), shared parts in `frontend/src/components/ui.jsx`,
motion helpers in `frontend/src/fx/`.

## Principles
1. **One accent.** Cyan/sky is the only brand colour; everything else is neutral. No violet, lavender or pink
   in the app's own UI (Tailwind's indigo/violet/purple map to a cobalt blue, fuchsia/pink/rose to teal, so old
   class names stay on-palette). Caption and theme previews may show any colour: they are content.
2. **Near-black canvas, hairline borders.** Depth comes from 1px `white/8-14%` borders and translucent
   surfaces, never from heavy shadows. Pop-ups never sit inside an element with `filter`, `backdrop-filter` or
   `transform` (it breaks `position: fixed`).
3. **Icons are lucide line icons (1.75 stroke), never emoji.** Typographic marks (✓ ✕ ⚠ → ↻) are fine inline.
4. **Motion is quiet and short.** Cards lift 2px on hover; a soft light follows the mouse on cards; buttons
   press (scale .96); menu/tab highlights slide with a spring; pages ease in once; the hero text rises once.
   No tilt, no parallax, nothing moves because the page scrolled except the one-time reveal of sections.
   `prefers-reduced-motion` switches it all off; the timeline editor keeps a still background.
5. **Plain words.** Buttons are a verb and an object; headings name things. The owner is a beginner.

## Tokens
| Role | Value |
|---|---|
| Canvas (`slate-950`) | `#05070b` |
| Surface (`slate-900`, used at 55-60% alpha) | `#0b1018` |
| Hairline (`slate-800`) / strong (`slate-700`) | `#182030` / `#2a3445` |
| Text: primary / secondary / muted | `slate-100` / `slate-400 #94a0b3` / `slate-500 #748196` (all ≥ 4.5:1 on the canvas) |
| Accent | `sky-400 #38bdf8` (hover `sky-300`), text on it `slate-950` |
| Success / warning / error | emerald / amber / red, as 10-15% tinted notices |
| Fonts | Geist Variable (UI), Geist Mono Variable (timecodes, code); bundled with the app (no CDN) |
| Radius | 8px controls, 16px cards, 24px hero |
| Background | `fx/AuroraBackground`: three drifting blurred clouds at 9-14% (blue, teal, sky), 44px grid, mouse light |

## Components (`components/ui.jsx`)
- **Button**: `primary` (sky-400, dark text, light sweep on hover), `ghost` (hairline), `danger`, `success`;
  disabled = flat `white/7%` with muted text. Raw `bg-sky-600/500` buttons are restyled to match by `index.css`.
- **Card / SpotlightCard**: `rounded-2xl`, hairline border, `bg-slate-900/55`, hover glow and lit edge.
- **PageHeader**: eyebrow with a rule, gradient-white title (`text-4xl`), muted subtitle, enters once.
- **Tabs**: sliding pill (`layoutId`). **Chip / Badge / Notice**: small tinted pills and bars.
- **Modal**: centred, hairline, `max-h-[90vh]`; closes with Esc or a click outside.
- **Inputs**: `bg-slate-950/70`, hairline, `focus:ring-sky-400/15`; native selects/scrollbars/audio use `color-scheme: dark`.

## Layout
Fixed 240px glass sidebar (lucide icons, sliding active pill) + content `max-w-6xl`; the timeline editor
uses the full width. Phones get a sticky top bar and a drawer. Equal left/right edges everywhere.

## Checking a change
`cd frontend && npm run build && npx vitest run`, then look at it in a real browser (Playwright / `playwright-cli`)
at 1440 and 390 wide: dashboard, a project's six steps, Image Studio, Batch & Autopilot, Voice Lab, Settings.
