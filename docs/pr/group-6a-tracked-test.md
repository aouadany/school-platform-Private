# PR: Group 6a, LRS and tracked test launch

Branch: `work/group-6a-launch` (on top of main with 5a-5d; it also carries the group 6 plan commit). Plan: docs/GROUP-6-PLAN.md, approved 2026-12-17, all decisions as recommended. **Migration 0007** (offline SQL: docs/migrations-sql/0007_tracking.sql; applied on the dev database 2026-12-17 with the owner's OK). New service **lrs** (SQL LRS), five new `.env` lines (LRS_DB_PASSWORD, LRS_API_KEY, LRS_API_SECRET, LRS_ADMIN_USER, LRS_ADMIN_PASSWORD; names in .env.example). No new Python or npm dependency.

## What it does
- **The LRS**: Yet Analytics SQL LRS `v0.9.13` (Apache 2.0, pinned) in Docker, with its own database `lrs` and user on the same PostgreSQL, reachable only by the api (port published on 127.0.0.1 only). The official ADL LRS conformance suite (MIT) passed **1365 of 1365** (xAPI 1.0.3); its test data was wiped afterwards.
- **Tracked test launch (cmi5)** for the owner (any version), school admins and licensed teachers (the course their school may use now). The platform makes the registration, writes `LMS.LaunchData`, sends `launched`, and hands out the one-time content link with the five cmi5 parameters. The lesson trades a one-time fetch secret for its token (second use refused, cmi5 error codes).
- **The xAPI gateway**: the lesson's endpoint is `<content origin>/xapi/`; the content server forwards to the api (proved by `X-Gateway-Key`), which checks every call and passes it to the LRS with the platform's key. The lesson's protection is unchanged (`connect-src 'self'`).
  - Statements: 20 cmi5 rules (right person, registration, session, activity of this course, order initialized ... terminated, completed / passed once, pass mark, Normal mode, duration, no voiding, no platform verbs). One broken rule refuses the whole request (403) and is counted per version and activity for the owner.
  - State API: only the launch's own documents; `LMS.LaunchData` read-only. Agent / activity profile: read only. Reading statements: refused.
- **Progress** per registration (person + course, never class or licence): per AU completed / passed / failed, best score for graded AUs, time, satisfied by moveOn; per course Not started / In progress / Completed / Passed / Failed, "x of y". The platform sends `satisfied` for the course and `abandoned` for launches left open (a new launch, or every hour after the 3 hours).
- **Privacy**: the LRS knows a person only as `{homePage, random tracking id}`; never a name, email, username or database id (tested). Only hashes of the fetch secret and the token are stored.
- **Test launches** are marked test (context extension), have their own registrations, and never count in progress. "Start my test again" ends the test registration (kept as history).

## Migration 0007
- `users.tracking_id` (uuid, unique, a random one per existing person).
- `content_events`: new action `test_launched` (the CHECK is replaced; the downgrade deletes those lines first).
- New tables: `cmi5_registrations` (one real per person + course, one OPEN test per person + course; a real one never ends), `cmi5_launches` (hashes only; CHECKs on the order fetch, initialized, terminated / abandoned), `progress_aus`, `progress_courses`, `cmi5_refusals` (counts only). All point at people and courses with RESTRICT: tracking history is never deleted with a person (tested).

## Screens
- Our content: **Test (tracked)** next to Preview; a **Your test** column (the person's own open test only: status in words, "x of y done", minutes) with **Start my test again**.
- Owner course page: Test (tracked) per version (drafts too), "your test" line, and the card **Records the platform refused** (version, activity, problem in plain words, times, last time).
- The test opens in the same sandboxed dialog as Preview. When the lesson exits, its cmi5 returnURL is the content server's `/done` page, which tells the dialog (message accepted from the content origin only) and the dialog closes itself and refreshes.
- History: "Tracked test opened (School A)" / "(no school)". Clear message when the LRS is down. EN and FR (Arabic falls back to English).

## Checked
- Backend: **338 passed**, 1 skipped (the real-LRS run, on demand with `LRS_INTEGRATION=1`: passed separately). New: tests/test_tracking_schema.py (7), tests/test_tracking.py (rules, launch, fetch, gateway through the content server, progress, abandon, privacy, my test, refusals).
- Frontend: **238 passed** (tracking-ui.test.tsx 6 new); tsc and eslint clean.
- **Capacitors v1** (the real package) as a tracked owner test: 0 records refused; initialized, 7 progressed, 12 experienced, 7 played, 1 interacted, completed (no score), terminated; progress Completed. Completion and exit were triggered through the lesson's own SCORM calls (each section needs its narration to finish, about 40 minutes).
- Rules I chose: DECISIONS "6a step 2", "6a step 3", "6a step 4".

## Fixed after the tester's run (2026-12-17)
- **Reopening a tracked test** gave "Recording is not available" (503), and the lesson's resume saves after the first were refused (409): the LRS needs If-Match / If-None-Match to replace a state document. The platform now sends "create only", then "replace" (`lrs.put_document`). The fake LRS in the tests is now as strict as the real one.
- **Audio clips played to the end**: Capacitors sends "completed" about each clip; it was refused, taking its whole batch with it. cmi5 rules and progress now apply only to cmi5 defined statements (about the AU, or with the cmi5 category); the rest are stored and never counted (`cmi5.defined_name`). Retested by the tester: no new refusals.
- **Late batch after the lesson ends** (a race in the lesson's adapter): section / audio records arriving up to 60 s after terminated are accepted; results never. Note for the content developer: docs/content-packages/2026-12-17-capacitors-adapter-fix.md.
- Item 15 (no names or emails in the LRS) was checked by Claude in the LRS database, so the LRS admin password is not given to a tester: 0 of 71 names / emails found.
- Rules: DECISIONS "6a FIX", "6a FIX 2", "6a FIX 3".

## Limits (known, planned)
- An AU marked OwnWindow still opens in the dialog (no new tab yet).
- No block-level `satisfied` (the 5a import does not keep cmi5 blocks); before CATAPULT in 6c if it needs it.
- `XAPI_ACCOUNT_HOMEPAGE` is the laptop address; it must be set once for production and never changed.
- The dev LRS holds test data: the owner's Capacitors test and one invented test from the real-LRS run.

## Test list
docs/test-lists/2026-12-17-tracked-test.md

🤖 Generated with [Claude Code](https://claude.com/claude-code)
