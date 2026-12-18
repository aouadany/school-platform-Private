# PR: Group 6c, class Progress, rebuild progress, cmi5 conformance (ADL test suite)

Branch: `work/group-6c-progress` (on top of main after 6b, PR 13). Plan: docs/GROUP-6-PLAN.md (6c). **Migration 0008** (additive, SQL below). No new service, no new `.env` line, no new dependency in the product (the ADL test suite stays on the laptop in `.local/`, git-ignored).

## What it does
- **Class Progress** (step 1): a "Progress" page for each class (link on the class page): one row per student, one column per course the class uses (class licences, or licences its students hold in this school). Each cell: status (icon + word), "x of y done · minutes", last opened; or "Waiting for a place" / "Licence ended" / "No licence". Real progress only, never a staff test. Who sees it: the owner, the school admin, the class's teachers, the coordinators of those teachers. Other teachers: not found; students: not allowed.
- **Rebuild progress** (step 2): `python -m app.rebuild_progress [--course <id>] [--registration <id>] [--apply]` rereads every record of a registration from the LRS and recomputes the progress tables. Dry run (rolled back) unless `--apply`; prints ids, never names; writes nothing to the LRS; LRS down: "Nothing changed".
- **cmi5 conformance** (step 3), found by running ADL's official cmi5 test suite (CATAPULT) against the platform:
  - **Platform-made activity ids** (cmi5 8.1.5, 9.3.9, 9.6.2.3): the launch's `activityId`, the State API and all cmi5 statements use the platform's own id for the AU; course and block "satisfied" use the platform's course / block ids. The publisher's ids go in `grouping`. Inside the platform the publisher's AU id stays the key.
  - **Blocks**: kept at upload (nested too); "satisfied" is sent for each block when all its AUs are, before the course's.
  - **moveOn NotApplicable** is satisfied when the registration starts ("satisfied" before "launched").
  - **Lessons built on the usual cmi5 library could not start**: they call `/xapi//...` (double slash). Fixed.
  - **The AU's own query string** (index.html?a=1) was dropped at upload. Kept now.
  - **Package checks**: block / objective ids must be IRIs and unique; a launch address must not use the cmi5 parameter names.
  - **Statement rules** the spec says the platform must enforce (statement id, UTC timestamp, session id on every statement, result fields only where allowed, the moveOn category on exactly the right statements, learner preferences read before "initialized", one passed / failed per session, the right pass mark with a score). A score is now optional on passed / failed, as cmi5 says.
  - fetch errors answer 200 with the error JSON; a profile request without `agent` answers 400.
  - **Deadlock fixed** (from 6a): a lesson's last batch arriving while the same person reopens the course could be cancelled, losing its "terminated" from progress. The gateway now takes its locks in the same order as a launch.
  - All new refusal codes have EN/FR words on the owner's "Records the platform refused" card and in the upload report.

## ADL test suite result (CATAPULT, run on the laptop 2026-12-17)
| Suite | First run | Now |
| --- | --- | --- |
| Packages (import / refuse) | 20 of 21 | **20 of 21** (and every refusal now for the RIGHT reason) |
| Lessons (runtime) | 18 of 50 | **46 of 50** (+16 waive tests skipped: optional, no waive) |

Still failing, by choice (**owner decided 2026-12-17: keep all four**, DECISIONS "6c step 3, OWNER DECISION"):
1. A cmi5.xml on its own whose lessons live on other sites: refused (our content runs on our content domain).
2. The launch URL in "launched" leaves out our per-session access part (the token is never written into the LRS).
3. Browse / Review launch modes: not offered (Normal only).
4. A section / audio record within 60 seconds after "terminated" is still accepted (6a FIX 3, for Capacitors' late batch); the spec says refuse. The developer note now explains this and two other adapter points.

## Code
- Backend:
  - `app/class_progress.py`, route `GET /api/schools/{id}/classes/{class_id}/progress`, schemas `ClassProgressOut` and friends.
  - `app/rebuild_progress.py` (reads both the new and the old AU ids).
  - `app/cmi5.py`: `platform_iri`, the new rules, `platform_statement(grouping=[...])`.
  - `app/cmi5_launch.py`: platform ids at launch, `satisfied_statements` / `send_satisfied` (blocks + course), masteryScore in "launched", fetch errors 200.
  - `app/progress.py`: `recompute` returns the newly satisfied blocks and whether the course is.
  - `app/xapi_gateway.py`: platform ids, learner preferences remembered, verbs per session, lock order.
  - `app/package_check.py`: blocks, objectives, reserved names, the AU's query string kept.
  - `content_server/main.py`: `/xapi//...` accepted.
  - Models + `migrations/versions/0008_cmi5_conformance.py`.
- Frontend: `admin/ClassProgressPage.tsx` + route + link; texts for the new upload and refusal codes (EN/FR); the upload report passes the clashing names.
- Docs: TRACKING-SPEC (what the platform gives the lesson, the statement rules it enforces), DECISIONS ("6c steps 1-2", "6c CATAPULT", "6c step 3"), the content developer note (Capacitors adapter), HANDOFF.

## Migration 0008 (offline SQL)
```sql
BEGIN;
ALTER TABLE content_versions ADD COLUMN blocks JSONB DEFAULT '[]'::jsonb NOT NULL;
ALTER TABLE cmi5_launches ADD COLUMN prefs_read_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE cmi5_launches ADD COLUMN defined_verbs TEXT[] DEFAULT '{}'::text[] NOT NULL;
ALTER TABLE progress_courses ADD COLUMN blocks_satisfied TEXT[] DEFAULT '{}'::text[] NOT NULL;
UPDATE alembic_version SET version_num='0008' WHERE alembic_version.version_num = '0007';
COMMIT;
```
Down: drops the four columns. No existing value changes.

## Checked
- Backend: **379 passed**, including the real-LRS run. New: tests/test_class_progress.py (3), tests/test_rebuild_progress.py (3); in tests/test_tracking.py the statement-shape rules (18 cases), block and course "satisfied" with the platform ids, NotApplicable at registration, learner preferences first, one passed / failed per session, `/xapi//`; in tests/test_content_upload.py blocks kept inner first and 5 new refusal cases. The test lesson now behaves like a conformant one (reads its activityId from the link, reads preferences first).
- Frontend: **246 passed**; tsc and eslint clean.
- Capacitors on the laptop with the new rules: starts, saves its place, 0 refusals.
- Rebuild dry run on the laptop: 140 registrations, 1 would change. That one is an ADL test registration hit by the deadlock before the fix (its "terminated" reached the LRS, not the progress): the tool shows exactly the case it is for.

## Fixed after the tester's run (2026-12-18)
- The lesson's last save of its place, sent on Close, could arrive just after "terminated" and was refused. Now a place save is accepted for 60 seconds after the end (the same minute as late section records, 6a FIX 3). Test added.
- Item 14 "never Completed" was not a platform bug: sections 2-6 were skipped (about 0.1 s each); the lesson counts a section only when its narration ends. The test step now says how to see that a section is done.
- Owner checks on the laptop: branch, migration 0008, rebuild dry run (141 registrations, 1 would change, the known test one): OK.

## Not in this PR
- Waive, Browse / Review modes, external-site lessons (see above).
- Laptop data from before keeps the old activity ids; a lesson's saved place from before starts over once (no production yet, nothing to convert).

## Test list
docs/test-lists/2026-12-17-class-progress.md

🤖 Generated with [Claude Code](https://claude.com/claude-code)
