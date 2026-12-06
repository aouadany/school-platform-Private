# HANDOFF — School Learning Platform

Updated by Claude Code at the end of every task. Newest first inside each section.

## Current state
- GitHub: private repo aouadany/school-platform-Private (origin). main contains the decisions and group 1 (design system + translations), merged by the owner.
- Group 2 (accounts, sign-in, passwords, roles) is built on branch work/reuse-2-accounts (several commits), NOT pushed to GitHub yet; waiting for the owner's review.
  - Backend (backend/): FastAPI 0.115, SQLAlchemy async, Alembic, ONE migration 0001. 50 tests pass in Docker.
  - Frontend: sign-in, welcome, My account, Change password, Users (owner only). tsc and eslint clean; 64 vitest tests pass.
  - Migration 0001 was approved by the owner (2026-12-06) with edits (email nullable + check, renames, index) and is regenerated in docs/migrations-sql/. APPLIED to the dev database `school_platform` (version 0001, 7 tables); owner seeded. Browser check done up to the sign-in page and a wrong-password message; the signed-in steps need the owner's own password (owner runs docs/test-lists/2026-12-06-accounts-sign-in.md). Use http://127.0.0.1:5173 (an older Vite on localhost/IPv6 has no API proxy).
  - Roles model (decided and built): users.role = owner | user; memberships table (school_id empty until group 3); parent from parent_links; student-only people have one live session, everyone else several.

  - Owner tested group 2 (all fine) and asked 4 small fixes, done: role select starts on "Choose a role" (Create disabled), email hint only for Student, aligned Users table and My account values, no "Link a child" on student-only rows. 64 vitest tests pass. Log scan (item 16) clean.
  - Group 3 note from owner: add "Edit roles" per user (add/remove memberships per school) so a wrong role can be fixed.
  - Dev test list: docs/test-lists/2026-12-06-accounts-sign-in.md. PR text: docs/pr/reuse-2-accounts.md. Reuse log: docs/REUSE-FROM-LEARNSTICK.md (Group 2).
  - Admin API is owner-only until group 3 (no schools yet, so a school admin cannot be scoped).
  - Owner must fill SECRET_KEY, OWNER_EMAIL, OWNER_PASSWORD in the git-ignored .env; seed with `python -m app.seed_owner` (never prints the password).
- Production: none. Online dev server: none yet (laptop only).
- This PC: Git, Node 26.14, npm 11, Python 3.12.10, Docker 29.10 installed. Claude's shell needs PATH additions for git/node/docker.
- LearnStick export (read-only reference): C:\Users\User\Documents\learnstick-export, commit e820849e.

## Decisions taken (full log: docs/DECISIONS.md)
- Separate product from LearnStick; LearnStick foundations copied once; question bank reached by API/LTI.
- xAPI first, launched with cmi5. SCORM playback and SCORM-only import are POSTPONED: upload accepts dual packages (cmi5 + SCORM), uses the cmi5 part, keeps the SCORM files; a package without cmi5.xml is refused for now.
- Content stays on the platform; protected content on its own domain.
- Themes and design system copied from LearnStick (Paper / Slate).
- Arabic shown as "(preview)"; per-school setting in group 3, OFF by default in production.
- Per-school branding (group 3) and per-school address (at going live): recorded in DECISIONS.md and ARCHITECTURE.md, plan only.
- Backlog: two-step sign-in for owner and school admins before the first real school; Google/Microsoft sign-in with the Classroom/Teams phase.

## Next steps
1. Owner: review docs/migrations-sql/0001_initial_accounts_schema.sql and approve it; then Claude applies it to the dev DB and runs the end-to-end check in the browser.
2. Owner: run the group 2 dev test list, push work/reuse-2-accounts, merge on GitHub, pull main.
3. Group 3 plan written: docs/GROUP-3-PLAN.md (owner to review, answer its 4 questions). Scope: add school-scoped admin API with tests proving the limit, the per-school Arabic setting, and per-school branding (settings, logo/favicon/sign-in image upload with sanitized SVG, brand colour to accent tokens with AA checks, preview, emails).
4. Groups 4-6 follow one at a time (classes/rosters/join codes, content grants, assignments).
5. Before prompt 4: verify the Yet Analytics LRS supports xAPI 1.0.3, State API and a cmi5 token flow. FIRST-PROMPTS prompt 4 still mentions a SCORM zip: adjust it to cmi5 first.
6. At going live: subdomains, optional own domains, Host-based tenant resolution (see ARCHITECTURE.md).

## Open questions for the owner
- Hosting provider and data location for the school.
- First integration: LTI with Moodle, Google Classroom, or Teams?
- Product name and domain.

## Backlog (not started)
- Content protection layer, LRS choice, H5P integration, live quiz, card quiz, exports.
