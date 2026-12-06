# HANDOFF — School Learning Platform

Updated by Claude Code at the end of every task. Newest first inside each section.

## Current state
- GitHub: private repo aouadany/school-platform-Private (origin). main contains the decisions and group 1 (design system + translations), merged by the owner.
- Group 2 (accounts, sign-in, passwords, roles) is merged into main (PR 3). Owner tested it; four small fixes were done.
- Group 3 (schools, roles per school, coordinator scope, Arabic per school, branding) is built on branch work/reuse-3-schools, NOT pushed. PR text: docs/pr/reuse-3-schools.md. Plan (approved with the owner's answers): docs/GROUP-3-PLAN.md. Dev test list: docs/test-lists/2026-12-06-schools.md.
  - Backend: 69 tests pass in Docker. Migration 0002 (docs/migrations-sql/0002_schools.sql) approved by the owner with 3 extra CHECKs and memberships.school_id FK ON DELETE RESTRICT, and APPLIED to the dev database (version 0002); it deleted the group 2 school-less memberships (accounts stay, no schools yet). The api was rebuilt and restarted. NEXT: owner runs the test list.
  - Frontend: Schools (owner), School settings, People (follows the header school switcher; owner also has All people), Edit roles, branding preview and uploads. tsc, eslint, build clean; 79 vitest tests pass.
  - Rules built: coordinator resets/turns off students only; a school keeps at least one active school admin; a school may reset/turn off only people who belong to no other school (owner does the rest); parent links stay inside one school; logos PNG/WebP only.
  - Group 3 design choices are logged in docs/DECISIONS.md (entries "GROUP 3 design choices").
- Use http://127.0.0.1:5173 (an older Vite on localhost/IPv6 has no API proxy).
- Owner must fill SECRET_KEY, OWNER_EMAIL, OWNER_PASSWORD in the git-ignored .env; seed with `python -m app.seed_owner` (never prints the password). Owner is seeded in the dev DB.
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
1. Owner: review docs/migrations-sql/0002_schools.sql and approve it; then Claude applies it to the dev DB, restarts the api and the owner runs docs/test-lists/2026-12-06-schools.md.
2. Owner: push work/reuse-3-schools and merge on GitHub after the test list.
3. Group 4 (classes, rosters, join codes) next, one group at a time; then 5 (content grants) and 6 (assignments).
4. Before prompt 4: verify the Yet Analytics LRS supports xAPI 1.0.3, State API and a cmi5 token flow. FIRST-PROMPTS prompt 4 still mentions a SCORM zip: adjust it to cmi5 first.
5. At going live: subdomains, optional own domains, Host-based tenant resolution (see ARCHITECTURE.md).

## Open questions for the owner
- Hosting provider and data location for the school.
- First integration: LTI with Moodle, Google Classroom, or Teams?
- Product name and domain.

## Backlog (not started)
- Content protection layer, LRS choice, H5P integration, live quiz, card quiz, exports.
