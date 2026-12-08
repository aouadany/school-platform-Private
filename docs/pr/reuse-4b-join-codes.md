# PR: Group 4b, join codes, requests and approval

Branch: `work/reuse-4b-join-codes` (from main after 4a). Plan: docs/GROUP-4-PLAN.md section 7. Migration: **0004** (new file, 0003 is merged): docs/migrations-sql/0004_join_codes.sql. Applied to the dev DB (owner approved the SQL with two changes, both made).

## What it does
- A teacher of a class (or a school admin) makes join codes for the class: 8 characters from an alphabet without 0, O, 1, I, L; valid 1 to 90 days (default 7); an optional number of uses (1 to 1000). Codes can be copied and revoked. The state (active, expired, used up, revoked) is written in words.
- A signed-in student types the code on "Join a class" (`POST /api/join`, not school-scoped): **the code decides the school**. If the student holds the Student role in the code's school the request is made there, whatever school the header shows; otherwise "This code is not valid". It makes a **waiting** place; the teacher or school admin approves (the student is then in the class) or refuses. The coordinator has no part (read only).
- Every bad code (unknown, wrong length, expired, revoked, used up, archived class, another school, not a student, or a refusal that stands) gives the SAME answer: "This code is not valid". A person who is not a student of the school gets the same answer. The code is only sent in the request body, never in an address, and is never logged.
- Repeating a code never makes a second row or a second use; a student already in the class is told so; a student who withdrew or was removed can ask again; a refusal stands (the teacher can still add the student by hand).
- Throttle: failed tries are counted per account and per IP in their own buckets (`join:account`, `join:ip`, same limits as sign-in, 429 with Retry-After); a good code gives its slot back. Wrong codes never use up anyone's password attempts and the reverse.
- Two students racing for the last use: the code row is locked, exactly one wins (tested).
- Messages are exact: "Request sent" only when a new request was made; a student already waiting gets "You have already asked to join X. Waiting for your teacher." and one already in gets "You are already in X.", whatever the code's state now. A refused request that the teacher later adds by hand reads "Added by your teacher" (not "Approved"). A student counts ONCE per code: withdrawing and asking again with the same code is not counted again (read from `join_events`, no new column).
- Students see their own requests on "Join a class" with the state in words: Waiting (Withdraw), Refused, Approved (opens the class; switches school if needed). The teacher can still add a refused student by hand.
- Audit: `join_events` (requested, approved, refused, withdrawn) with who did it.
- Screens (EN/FR): class page gets "Join requests" and "Join codes" for people who may decide; Classes list shows "n waiting"; students get "Join a class" (with Withdraw). Dev seed: a live code JNQP9C22 on 9C History and a waiting request from Sam on 8B Science.

## Database change (0004, additive)
Two new tables, nothing existing is changed: `class_codes` (code unique and stored in capitals: CHECK `code ~ '^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{8}$'`; composite FK to (class, school); CHECKs on status, uses) and `join_events` (indexes on (class_id) and (school_id, student_id)). Applied to the dev DB. Down drops both. Offline SQL: docs/migrations-sql/0004_join_codes.sql.

## Tests
- Backend: 124 pass (20 new in tests/test_join_codes.py: who may make codes, pending flow and approval, repeats, refusal, every bad code identical, only students, two racing for the last use, same student at once, throttle in its own bucket, slot given back, code never logged, withdraw, who may decide, archived class, role removal, composite FK). The route-walker test still proves every school route has the school door.
- Frontend: 173 pass (17 new in src/admin/joins-ui.test.tsx); tsc and eslint clean.
- Dev test list: docs/test-lists/2026-12-08-join-codes.md.

## Not in this PR
Excel/CSV import (4c). Join codes that create accounts (not allowed: students are minors, no open sign-up).
