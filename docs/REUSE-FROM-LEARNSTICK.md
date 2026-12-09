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

### Group 2 — accounts, sign-in, passwords, roles (branch work/reuse-2-accounts)
Source = learnstick e820849e. Roles are owner, school_admin, coordinator, teacher, student, parent (no publisher). One fresh migration (0001), not LearnStick's 79.

| Brought into | Source (learnstick e820849e) | What changed |
| --- | --- | --- |
| backend/app/sessions.py | backend/app/sessions.py | single-session roles now include parent; brand words removed |
| backend/app/auth_throttle.py | backend/app/auth_throttle.py | brand words removed |
| backend/app/password_history.py | backend/app/password_history.py | brand words removed |
| backend/app/usernames.py | backend/app/usernames.py | placeholder email domain `no-email.invalid` |
| backend/app/accounts.py | backend/app/accounts.py | rewritten smaller: no publisher, no book/licence parts |
| backend/app/models/sessions.py | backend/app/models/sessions.py | adapted to the new base; other models (users, password_events, auth_rate_limits, parent_links) written new |
| backend/app/api/security.py | backend/app/api/security.py | new role set; owner-only guard; parent guard |
| backend/app/api/auth.py | backend/app/api/auth.py | trimmed to login, refresh, logout, me, name, change-password |
| backend/app/api/admin.py | backend/app/api/admin.py | owner-only user admin plus parent links (new); school scoping comes in group 3 |
| backend/app/seed_owner.py, main.py, db.py, api/schemas.py, errors.py, request_meta.py, session_cookie.py | none | written new |
| backend/migrations/versions/0001_initial_accounts_schema.py | none | written new; offline SQL in docs/migrations-sql/ |
| backend/tests/* (36 tests) | none | written new |
| frontend/src/shared/api.ts, auth/*, account/*, admin/UsersPage.tsx, shared/PasswordField.tsx | same-named LearnStick files (idea only) | rewritten much smaller; no demo credentials; all text through i18n |
| frontend/src/auth/auth-flow.test.tsx | none | written new (10 tests) |

Not taken: publisher role, book-keyed licences/seats, institution joins, demo accounts.

Group 2, change of 2026-12-06: LearnStick keeps one role per user (users.role); this project does not. backend/app/models/users.py now holds only owner | user; backend/app/models/memberships.py and backend/app/roles.py are new (no LearnStick source); backend/app/api/security.py guards and backend/app/sessions.py single-session rule were adapted to read memberships.

### Group 3 - schools, roles per school, branding (branch work/reuse-3-schools)
No LearnStick source was copied for group 3. LearnStick scopes people by institution inside one shared router; this project uses one dependency (backend/app/school_access.py, school_actor) in front of every /api/schools/{school_id} route instead, plus a test that fails if a route forgets it. Image header parsing (backend/app/branding.py), brand colour to accent tokens (frontend/src/shared/branding.ts) and the audit trail of roles are new.

## Provenance table (added 2026-12-09 for the 5a review)
Code comments no longer name the source: they say "adapted from the reuse source" and point here. Every file below was adapted
or rewritten from the source file shown, at source commit **e820849e** (paths relative to learnstick-export-e820849e/).

| Our file | Source file | Source commit | How |
| --- | --- | --- | --- |
| backend/app/accounts.py | backend/app/accounts.py | e820849e | rewritten smaller |
| backend/app/api/admin.py | backend/app/api/admin.py | e820849e | reset-password and password-history parts only |
| backend/app/api/auth.py | backend/app/api/auth.py | e820849e | adapted (no SSO, no role switching) |
| backend/app/api/schemas.py | backend/app/api/schemas.py | e820849e | auth and user shapes only; the rest is new |
| backend/app/api/security.py | backend/app/api/security.py | e820849e | our six roles, SECRET_KEY |
| backend/app/db.py | backend/app/db.py | e820849e | simplified |
| backend/app/main.py | backend/app/main.py | e820849e | our routers only |
| backend/app/models/auth_rate_limits.py | backend/app/models/auth_rate_limits.py | e820849e | adapted |
| backend/app/models/password_events.py | backend/app/models/password_events.py | e820849e | adapted |
| backend/app/models/sessions.py | backend/app/models/sessions.py | e820849e | adapted |
| backend/app/models/users.py | backend/app/models/users.py | e820849e | roles per school, no publisher |
| backend/app/roster_import.py | imports/roster_v2.py | e820849e | rewritten for memberships, classes, temporary passwords |
| backend/tests/conftest.py | backend/tests/conftest.py | e820849e | rewritten |
| backend/tests/test_admin.py | tests: test_admin_users, test_accounts_fix_2026_12_04, test_must_change_password_mint_sites | e820849e | rewritten |
| backend/tests/test_auth.py | tests: test_auth_sessions, test_change_password, test_password_change_gate, test_single_active_session, test_auth_rate_limits, test_empty_password_guard | e820849e | rewritten |
| backend/tests/test_structure.py | tests: test_migration_single_head, test_route_guard_coverage, test_permission_matrix, test_seed_production_guard | e820849e | rewritten |
| frontend/src/account/ChangePasswordPage.tsx | frontend/src/account/ChangePasswordPage.tsx | e820849e | rewritten (idea only) |
| frontend/src/account/MyAccountPage.tsx | frontend/src/account/MyAccountPage.tsx | e820849e | rewritten (idea only) |
| frontend/src/admin/UsersPage.tsx | frontend/src/admin/UsersPage.tsx + ResetPasswordModal.tsx | e820849e | rewritten, much smaller |
| frontend/src/auth/AuthContext.tsx | frontend/src/auth/AuthContext.tsx | e820849e | rewritten |
| frontend/src/auth/errors.ts | frontend/src/auth/joinErrors.ts | e820849e | same idea |
| frontend/src/auth/LoginPage.tsx | frontend/src/auth/LoginPage.tsx | e820849e | rewritten |
| frontend/src/auth/RequireRole.tsx | frontend/src/auth/RequireRole.tsx | e820849e | rewritten |
| frontend/src/shared/api.ts | frontend/src/shared/api.ts | e820849e | rewritten, accounts then school endpoints |
| frontend/src/shared/PasswordField.tsx | frontend/src/shared/PasswordField.tsx | e820849e | rewritten |

The brand scan test (backend/tests/test_structure.py) now has no exemption: a comment naming the source would fail it. The test
file itself holds the banned words in its pattern and is the only file under backend/ or frontend/src/ that does.
