# HANDOFF — School Learning Platform

Updated by Claude Code at the end of every task. Newest first inside each section.

## 5b status (2026-12-16) — READ FIRST
- Owner: 5a test PASSED (2026-12-16; real course published as version 1 on dev). 5a is ready to push and merge (work/reuse-5-content).
- 5b (course page, versions, grants, "Our content") is BUILT on branch **work/reuse-5b-grants** (from work/reuse-5-content, NOT pushed), awaiting the owner's review. **No migration.** Backend: app/content_grants.py (rules, ONE live-now function `live_condition` / `is_live`), owner routes added to api/admin_content.py (course detail, edit, publish/withdraw version, grant, change dates, revoke), new api/school_content.py (`GET /api/schools/{id}/content`, school admin + teacher). Frontend: admin/CoursePage.tsx (`/admin/content/:id`), admin/OurContentPage.tsx (`/our-content`, nav "Our content"), admin/contentDates.ts, Content list links + "Schools" column; EN/FR strings. Seed --reset removes demo schools' grants first. eslint ignores `.vite/`. Tests: backend 248 (26 new), frontend 208 (13 new); tsc, eslint, build clean; dev api serves the new routes (log clean). NOT clicked through in a browser by me. Test list docs/test-lists/2026-12-16-content-grants.md, PR text docs/pr/reuse-5b-grants.md, rules I applied: DECISIONS entry "5b content grants" (owner decided 2026-12-16: history stays without title/tag edits and retire; 0005 unchanged).
- Merge order: 5a first (work/reuse-5-content), then 5b. The PR for 5b should be opened after 5a is merged so it shows only 5b's changes.

## 2026-12-16 status
- Dev stack checked: Docker up, migration **0005 IS APPLIED** on the dev DB (alembic 0005, five content_* tables, content_aus has launch_parameters and entitlement_key with their length CHECKs), api healthy, web app started with `npm run dev`. The owner is testing 5a with a real package.
- CLEANUP done on its own branch **work/cleanup-reset-dialog** (from main, NOT pushed), made in a separate git worktree (`..\school-platform-cleanup`, its frontend\node_modules is a junction to this folder's) so the running web app was not touched: one `ResetPasswordDialog` (and `TempPasswordDialog`) for People and class pages, old `ResetStudentPassword.tsx` removed; typed temporary password trimmed on both pages (People did not trim before). Frontend 191 tests (4 new), tsc, eslint, build clean. No backend change, no migration. PR text docs/pr/cleanup-reset-dialog.md, test list docs/test-lists/2026-12-16-reset-dialog.md (both on that branch). After merge, FIRST unlink the junction (`cmd /c rmdir ..\school-platform-cleanup\frontend\node_modules`, removes only the link), THEN `git worktree remove ..\school-platform-cleanup`; never delete that folder while the junction is in it.
- Owner answers 2026-12-16 (DECISIONS.md): first integration = LTI 1.3 + Deep Linking as a generic tool for ANY LTI 1.3 LMS, not only Moodle; product name not decided yet.

## 5a status (2026-12-09)
- 5a (owner uploads and checks a cmi5 package) is BUILT on branch work/reuse-5-content (NOT pushed), awaiting the owner's review. New migration **0005** (docs/migrations-sql/0005_content.sql: content_courses, content_versions, content_aus, content_grants, content_events; EDITED after the owner's review of 2026-12-09) is APPLIED to the dev DB (checked 2026-12-16). Backend: package_check.py, content_store.py, content_packages.py, api/admin_content.py, models/content.py. Frontend: admin/ContentPage.tsx, route /admin/content, owner nav "Content". Tests: backend 213, frontend 195. Test list docs/test-lists/2026-12-09-content-upload.md, PR text docs/pr/reuse-5a-content-upload.md. Next: owner review, then 5b (grants, "Our content"), then 5c (content server, signed links, preview).

## Group 5 plan (2026-12-09)
- 4c is MERGED (PR 7): phase 1 is complete. The plan for group 5 (content: owner uploads a cmi5 package, validation, storage, grants to schools, protected serving) is written in docs/GROUP-5-PLAN.md on branch work/reuse-5-content (plan only, NOT pushed, nothing built). It has 12 questions for the owner (section 2); build starts only after the answers. Suggested: 5a upload/validation/storage, 5b grants and "Our content", 5c content server and signed links; tracking (LRS, cmi5 launch) becomes its own group before assignments.

## 4c status (2026-12-08) (merged)

- 4b is MERGED (PR 6, tester round 2 passed). 4c (Excel / CSV import of students and teachers) is BUILT on branch work/reuse-4c-import (NOT pushed), awaiting the owner's review. NO migration, no new table. New: backend/app/roster_import.py (read file, check rows, create in one transaction, template and logins files), backend/app/api/school_import.py (GET /api/schools/{id}/import/template, POST .../preview, POST .../confirm; school admin and owner only), frontend/src/admin/ImportPage.tsx (+ importErrors.ts), nav "Import", EN/FR strings. Dependencies added: openpyxl 3.1.5 (MIT), defusedxml 0.7.1 (PSF); rules and the one difference from the plan (logins file uses explicit text cells instead of an apostrophe prefix) are the last entry in docs/DECISIONS.md. Backend 153, frontend 187 tests pass; tester round 1 fixes done (possible-duplicate warning with a required tick, Latin usernames from Arabic/accents, preview shows the username); review round 1 done (same wording for taken email/username for school admins, detail for the owner; logins file test: xlsx only, all cells text); tsc and eslint clean. PR text: docs/pr/reuse-4c-import.md; test list: docs/test-lists/2026-12-08-import.md; sample files: docs/samples/. Dev api rebuilt and restarted on the new build (old api log scanned first: clean); not clicked through in a browser by me. NEXT after the owner's OK: owner pushes and merges 4c; then group 5 (content grants) per the reuse order, after a plan for the owner.

## 4b status (2026-12-08) — earlier
- 4a is merged (PR 5). 4b (join codes, requests, approval) is BUILT on branch work/reuse-4b-join-codes (NOT pushed), awaiting the owner's review. New migration **0004** (docs/migrations-sql/0004_join_codes.sql: class_codes, join_events). APPLIED to the dev DB (owner approved the SQL with two changes: exact-alphabet CHECK, index on (school_id, student_id)); re-seeded (code JNQP9C22 on 9C History, waiting request from Sam on 8B Science). The code decides the school (POST /api/join). Backend 124, frontend 173 tests pass. 4b tester round 1 (all items pass) fixes done 2026-12-08: exact "already asked / already in" messages, "Added by your teacher" status, one use per student per code (no migration change). PR text: docs/pr/reuse-4b-join-codes.md; test list: docs/test-lists/2026-12-08-join-codes.md; rules I chose: last entry in docs/DECISIONS.md. NEXT after the owner's OK: owner pushes and merges 4b, then 4c (Excel/CSV import, openpyxl).

## Current state
- GitHub: private repo aouadany/school-platform-Private (origin). main contains the decisions and group 1 (design system + translations), merged by the owner.
- Group 2 (accounts, sign-in, passwords, roles) is merged into main (PR 3). Owner tested it; four small fixes were done.
- Group 3 (schools, roles per school, coordinator scope, Arabic per school, branding) is built on branch work/reuse-3-schools, NOT pushed. PR text: docs/pr/reuse-3-schools.md. Plan (approved with the owner's answers): docs/GROUP-3-PLAN.md. Dev test list: docs/test-lists/2026-12-06-schools.md.
  - Backend: 76 tests pass in Docker. Migration 0002 (docs/migrations-sql/0002_schools.sql) was edited again on the owner's decisions (Parent role in both CHECK lists, new table coordinator_teachers, users.parent_account removed) and the dev DB was downgraded to 0001 and re-applied cleanly from the file (one note: a one-off `UPDATE memberships SET school_id = NULL` was needed first, because the OLD downgrade left orphan school ids; the downgrade is fixed so this will not recur). Demo data: `python -m app.seed_dev --reset`, logins in .local/dev-logins.txt (git-ignored). NEXT: owner runs the test list.
  - Frontend: Schools (owner), School settings, Users (school admin and owner only; follows the header school switcher; owner also has All people), Edit roles, Assign teachers, My teachers (coordinator's only page), branding preview and uploads. tsc, eslint clean; 102 vitest tests pass.
  - Rules built: Parent is an explicit role (Link a child only on parents; removing Parent needs children unlinked first); a coordinator has no people powers, only My teachers (assigned by a school admin; student resets move to group 4); a school keeps at least one active school admin; a school may reset/turn off only people who belong to no other school (owner does the rest); parent links stay inside one school; logos PNG/WebP only.
  - Group 3 design choices are logged in docs/DECISIONS.md (entries "GROUP 3 design choices").
- Group 3 is merged into main (PR 4). GROUP 4 is split in three steps on branch work/reuse-4-classes (NOT pushed): 4a classes, rosters, coordinator view, resets by teachers and coordinators (BUILT, awaiting owner review); 4b join codes with approval; 4c Excel import (openpyxl, recorded in DECISIONS.md first). Plan: docs/GROUP-4-PLAN.md; PR text: docs/pr/reuse-4a-classes.md; test list: docs/test-lists/2026-12-07-classes.md.
  - 4a: migration 0003 (docs/migrations-sql/0003_classes.sql: classes, class_teachers, class_students; additive). APPLIED to the dev DB (owner approved the SQL 2026-12-07), dev data re-seeded. Backend 95 tests, frontend 122 pass. Owner rule added: removing the Student role asks first (class places count); a leaving student is turned off instead.
  - Rules: teacher creates own class; admin any; coordinator read-only on classes of THEIR teachers; teacher and coordinator may reset passwords of students ACTIVE in a class they reach (class not archived, Student role only, no other school); power recomputed per request. Student picker needs 2 letters, max 20, no email.
  - 4a tester round 1 (all items passed) fixes done 2026-12-07: student's back link -> My classes; `can_reset` per roster row and `can_manage` per People row (server decides, button hidden otherwise); "Type at least 2 letters" message. Backend 97, frontend 126 tests (before round 2). Log scan clean, dev data re-seeded. Items 29-33 added to the test list. Round 2 (owner's two fixes, resent) done: every school-scoped page keyed by the selected school + tests; users.language added to 0003 (re-applied on dev: down to 0002, up, re-seeded), saved/applied/remembered with Arabic fallback. Backend 102, frontend 147. Test list items 34-45. Round 3 (2026-12-08, tester: all pass except two): focus returns to the row's More button after a More dialog (test per dialog); People, More, Password history (date, kind, who; EN/FR; new kind staff_reset in 0003, re-applied on dev, SQL regenerated); dev re-seeded; log scan clean. Backend 104, frontend 156. Test list items 46-49. After the owner's OK: owner pushes and merges 4a, then 4b.
  - Known cleanup (reset dialog duplicated): DONE on branch work/cleanup-reset-dialog (2026-12-16), awaiting merge.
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
1. Owner: test 5a with a real package (docs/test-lists/2026-12-09-content-upload.md), then push and merge work/reuse-5-content.
2. Owner: run docs/test-lists/2026-12-16-reset-dialog.md on work/cleanup-reset-dialog, push and merge it (independent of 5a; it touches UsersPage.tsx, which 5a also changes by 2 lines: whichever merges second may need a small conflict fix).
3. Owner: review and test 5b (docs/test-lists/2026-12-16-content-grants.md), then merge after 5a. Then 5c (content server, signed links, preview, staging cleanup timer, a demo course in the seed).
4. Group 6: LRS + cmi5 launch + progress (choose the LRS with the owner first; check xAPI 1.0.3, State API, cmi5 token flow). Group 7: assignments.
5. At going live: subdomains, optional own domains, Host-based tenant resolution (see ARCHITECTURE.md).

## Open questions for the owner
- Hosting provider and data location for the school.
- Product name and domain (not decided, 2026-12-16).
- Which LMSs to test LTI 1.3 with in phase 5 (the tool is generic; at least two different ones is a good check).

## Backlog (not started)
- Staging cleanup on a timer (5c): abandoned checked uploads are only purged by the next upload today; add an hourly purge and one at api start.
- Content protection layer, LRS choice, H5P integration, live quiz, card quiz, exports.

## Group 3, tester round 1 fixes (2026-12-06, work/reuse-3-schools)
- Turning off the only admin (even yourself) now says "keep at least one active school admin" (the check runs before the manage-account rule).
- Route guards judge the SELECTED school's roles (`RequireRole inSchool`); a page that is not allowed never mounts, so no API call.
- School settings is keyed by school and loads the saved values; saving or uploading re-reads the account (`SchoolContext.reload`), so Arabic switch, logo and tab icon update at once.
- Brand colour now also sets the primary button tokens (`--sp-btn-primary-bg/fg`); text on it is checked at 4.5:1 in Paper and Slate; the preview shows a button.
- All form controls have explicit labels; `labels.test.tsx` fails if one loses its label. Tests: 77 backend, 102 frontend. Dev data re-seeded; api log scan clean (logs cover only the time since the api restart for this build).
