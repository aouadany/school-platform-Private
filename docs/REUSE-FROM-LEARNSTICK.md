# Reuse from LearnStick

Copy once, then each product evolves separately. Never share LearnStick's database.

## Copy (adapt, remove LearnStick-specific parts)
| From LearnStick | Into the new project |
| --- | --- |
| Accounts, sign-in, password rules, roles | Core accounts; add Parent role and parent-child links |
| Schools (institutions), memberships, coordinator | School tenants |
| Classes, rosters, Excel import, join codes | As is |
| Seats and licences (book entitlements) | Grants of content packs to schools |
| Assignments (dates, attempts, release of results) | Base, then conditions |
| Design system (Paper/Slate tokens, primitives, theme switch, fonts) | As is |
| Translations (EN/FR, Arabic prepared) | As is, strings reviewed |
| Release scripts (backup, check, rehearsal, rollback), pre-push scan | Adapted to new servers |

## Do NOT copy
Books, chapters/objectives pipeline, question generation, AI models, twins, misconceptions, reports
tied to the bank, production data, .env files, any book text.

## How to export (owner)
1. In LearnStick's Claude Code session (dev server), ask: "List the exact files and folders that make up
   accounts, institutions/memberships/roles, classes/rosters/import, entitlements, assignments,
   design system, translations, release scripts and the pre-push scan, with their dependencies.
   Make a tar.gz of only those files (no .env, no data, no book content) in /root/export-for-school-platform/."
2. Copy it to the PC: scp root@<dev server>:/root/export-for-school-platform/<file>.tar.gz .
3. Unpack OUTSIDE the new repo (e.g. C:\Users\User\Documents\learnstick-export\) and give the path to
   this project's Claude Code (FIRST-PROMPTS.md, prompt 3).

## Connection to LearnStick at run time
- API: search the bank by grade/subject/chapter/objective, draw questions, receive results as xAPI.
- LTI 1.3: LearnStick launched as a tool (also usable from Moodle, Canvas, Teams).
- Needs a small LearnStick API addition later (a separate LearnStick task, through its own release process).

## Reuse log (source = learnstick e820849e; paths relative to learnstick-export-e820849e/)

### Group 1 — design system + translations (branch work/reuse-1-design-translations)
Renames applied to everything below: prefix `ls-`/`--ls-`/`Ls*` -> `sp-`/`--sp-`/`Sp*`; storage key `ls-theme` -> `sp-theme`;
brand text removed. Scan for "Habib", "Scientifica", "CRDP", "LearnStick", "Learn Stick", `LS-`, `ls-`, `Ls[A-Z]` in frontend/ is empty.

| Brought into | Source (learnstick e820849e) | What changed |
| --- | --- | --- |
| frontend/vite.config.ts, tsconfig.json, vitest.config.ts, eslint.config.js | frontend/ same names | none, except the API proxy is unused until the API exists |
| frontend/src/test-setup.ts | frontend/src/test-setup.ts | added an in-memory localStorage when Node 26 hides jsdom's |
| frontend/package.json | frontend/package.json | new name; katex, mathlive, react-router-dom, @types/katex removed |
| frontend/public/theme-init.js | frontend/public/theme-init.js | key `sp-theme` |
| frontend/public/fonts/* (13 woff2, arabic.css, 5 OFL texts) | frontend/public/fonts/* | none. NOT taken: ls-bullets.woff2 + its licence (book passages) |
| src/shared/theme.css | src/shared/theme.css | 5,581 -> ~545 lines: only rules for classes used by kept components; renamed; added `--sp-teal-ink` |
| src/shared/design-system.css | src/shared/design-system.css | 1,955 -> ~325 lines, same pruning |
| src/shared/primitives/primitives.css | same | renamed; info chip and eyebrow use `--sp-teal-ink` (contrast) |
| src/shared/primitives/SpBadge, SpButton, SpCard, SpChip, SpCode, SpEyebrow, SpField, SpProgressBar, SpSegmented, SpToggle, Sparkline .tsx | same, `Ls*` names | renamed |
| src/shared/primitives/index.ts | same | filter chips and "not enough history" removed |
| src/shared/primitives/StyleGuide.tsx | same | rewritten (the original was built on the filter chips); neutral content, all text via i18n |
| src/shared/Modal.tsx, useDialog.ts, icons.tsx | same | none |
| src/shared/ThemeSwitcher.tsx, theme.ts | same | key `sp-theme` |
| src/shared/LanguageSwitcher.tsx, bidi.tsx, arabicFonts.ts | same | `data-sp-arabic-fonts` attribute |
| src/shared/features.ts | same | PRACTICE_ENABLED removed; ARABIC_ENABLED = true |
| src/shared/i18n.ts | same | only the i18next setup kept; strings moved to locales/en.ts, fr.ts, ar.ts (new, ~25 keys each) |
| src/shared/locales/ar.ts | same | rewritten: only the keys this project has, pending native review |
| tests: ThemeSwitcher, LanguageSwitcher, arabic-fonts, bidi, modal-a11y, i18n-dir, primitives, primitives-v3, sparkline, round-clickables, token-coverage | same names (under src/shared/) | adapted: Arabic is on, math/figure tests removed, round-clickables and token-coverage rewritten for the pruned CSS; token-coverage gained a "logical properties only" check |

Not taken in group 1: `LsFilterChips`, `LsNotEnoughHistory` (and tests), `bullets.css`, `LEARN_STICK_DESIGN_SYSTEM.md`
(replaced by a short new docs/DESIGN-SYSTEM.md), the 11,153-line i18n.ts strings (this project starts a clean key set),
`PasswordField`, `AppShell` and everything else in the manifest's group 1 that belongs to accounts (group 2 of our order).
