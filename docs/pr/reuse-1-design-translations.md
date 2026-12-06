# PR: Group 1 — design system + translations (frontend scaffold)

Base: main. Includes the earlier docs commits from work/decisions-2026-12-06 (merge that branch first, or this one carries them).

## What changed
- New `frontend/` (React 18, TypeScript 5.6, Vite 5.4, vitest 2.1, eslint 9: same versions as LearnStick).
- Design system brought over from LearnStick e820849e and renamed `sp-*`: Paper/Slate tokens, 11 primitives, Modal,
  theme and language switchers, self-hosted fonts with their OFL licences.
- Stylesheets pruned from ~7,500 lines to ~870: only rules for classes the kept components use.
- Clean EN / FR / AR string files (about 25 keys). Arabic is on; the Arabic bundle is a stub pending native review.
- A style-guide page is the only screen. docs/DESIGN-SYSTEM.md, reuse log, decisions and a dev test list added.
- Contrast: two Paper failures found and fixed (SCHOOL PLATFORM eyebrow 3.94 -> 5+, info chip 3.61 -> 5+) with a new `--sp-teal-ink` token.

## Why
First group of the LearnStick reuse plan (docs/DECISIONS.md). Nothing here touches accounts, data or the backend.

## Tests
`npm test` 44 passed (11 files); `tsc -b`, `eslint .` and `vite build` clean on Node 26.14; brand scan for Habib / Scientifica /
CRDP / LearnStick / LS- / Ls* empty. Checked by eye in the browser: Paper, Slate, Arabic RTL, 375 px. Not run: the dev test list
(owner), a real-device check, Firefox/Safari.

## Migration: no. Known limits
- Arabic strings are few and unreviewed; the rest falls back to English.
- Several old LearnStick styles were dropped on purpose; later groups add what they need.
- Node 26 hides jsdom's localStorage; test-setup.ts adds an in-memory one for tests.
- npm reported install scripts for esbuild were not approved; the build and tests work without them.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
