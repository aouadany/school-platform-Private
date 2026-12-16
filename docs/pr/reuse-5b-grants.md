# PR: Group 5b, course page, versions, grants to schools, "Our content"

Branch: `work/reuse-5b-grants` (on top of `work/reuse-5-content`, 5a). Plan: docs/GROUP-5-PLAN.md (step 2 of section 9). **No migration**: the tables (content_courses, content_versions, content_grants, content_events) came with 0005.

## What it does
- **Owner, course page** (`/admin/content/<course>`, link from the Content list):
  - title and three free-text tags (subject, grade, chapter); an empty tag clears it;
  - **retire** a course (no school sees it, it cannot be granted, grants and versions are kept) and **make it active again**;
  - **versions**: publish a draft or a withdrawn version (the published one is withdrawn in the same transaction), withdraw the published one; each asks first and says how many schools use the course now;
  - **schools**: grant to a school (first day, optional last day), change the dates, revoke (the row stays as history; the course can be granted again); each grant shows its state in words: Available now / Starts <date> / Ended <date> / Revoked <date>, plus "School turned off" when the school is off;
  - **history** (the last 100 lines): uploaded, published, withdrawn, granted, dates changed, revoked, with who and when.
- **Content list**: titles link to the course page; new column "Schools" (how many schools may use the course now).
- **"Our content"** (`/our-content`, nav link for school admins and teachers, and the owner with a school chosen): the courses the school may use NOW, with tags, activity count and last day. Coordinators, students and parents: no link, "Not allowed", and the server answers 403.
- **One rule for "live"** (`app/content_grants.py`, `live_condition` in SQL and `is_live` in Python, tested to agree): active grant, started, not ended. A school also needs the course to be active and to have a published version. 5c will use the same function for every link.
- Server: owner routes under `/api/admin/content/...` (owner guard), one school route `GET /api/schools/{id}/content` (school door: school admin and teacher). A school never sees course ids (IRIs), versions, drafts or anything about other schools.
- Dev seed: `--reset` now removes the demo schools' grants and their history lines first (a grant blocks deleting a school). Courses are never touched by the seed.
- Lint: `.vite/` (the dev server's cache, git-ignored) is ignored by eslint; no rule added.

## Rules I applied (also in docs/DECISIONS.md, tell me if any should change)
1. A DRAFT can be published only if it keeps every activity id any version ever published (as at upload). A WITHDRAWN version was published before and may be published again without that check: that is "going back to the previous version" from the plan.
2. Withdrawing the published version hides the course from every school until a version is published again.
3. Retire can be undone ("Make it active again"). The plan only said "retire".
4. Dates are whole days on screen: the first day starts at midnight, the last day counts fully (it is stored as the next midnight). Times are in the owner's browser time zone.
5. A course can be granted to a school that is turned off; that school sees nothing while it is off (as for every school page).
6. Title/tag edits and retire/activate are NOT in the history: the history's list of actions is fixed by a CHECK in 0005, and changing it needs a migration change. Say if you want them; it is a small edit of 0005 while it is unmerged.

## Tests
- Backend: 248 pass (26 new in tests/test_content_grants.py: live rule at its edges and SQL = Python, nothing granted by default, one school only, who may read (teacher/admin yes; coordinator, student, parent 403; another school 404; signed out 401), school users never reach owner routes, one active grant per course and school (API and database), period rules (API and database CHECK, time zone required), future and ended grants hidden, revoke keeps history and allows a new grant, errors by code, switched-off school, drafts/retired hidden, edit title and tags, publish withdraws the other in one step, going back, draft must keep activity ids, withdraw hides, course detail with grants and history, upload to grant end to end, seed reset with grants).
- Frontend: 208 pass (13 new in src/admin/content-grants-ui.test.tsx: date conversion, course page in words, save tags, publish asks first, grant with whole days and the end-before-start message, server refusal in the dialog, change dates prefilled, revoke asks first, retired course, French, owner-only page, Our content for a teacher, empty list, coordinator and student not allowed). Every text key used by the content pages checked to exist in English and French. tsc, eslint, build clean.
- Checked on the running dev api: the new routes answer (401 without sign-in); api log clean. NOT clicked through in a browser by me: docs/test-lists/2026-12-16-content-grants.md.

## Not in this PR
Opening a course (preview, content server, signed links: 5c), the timed staging cleanup (5c), a demo course in the seed (comes with 5c, where the preview needs files), seats and class-level limits, the catalogue tree, tracking.
