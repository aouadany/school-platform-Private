# PR: Group 5d, seats and licences

Branch: `work/reuse-5d-seats` (on top of 5c; merge order 5a, 5b, 5c, then 5d). Plan: docs/GROUP-5-PLAN.md section 12 with the owner's answers A-D. **Migration 0006** (offline SQL: docs/migrations-sql/0006_seats_licences.sql; applied on the dev database 2026-12-17 with the owner's OK). No new dependency, no new `.env` line.

## What it does
- **Seats on a grant** (owner): student seats and teacher seats, each optional (empty = unlimited, 0 to 100000). Set when granting, changed with "Change seats". The owner sees numbers only (used / bought / waiting), never names (answer D).
- **Licences** (school admin): one licence = one seat for one person on one course. Given by hand to a student or a teacher (search by name), or to a whole class. States: live (has a seat), waiting, ended (with the reason, kept as history).
- **Whole classes**: every student of a licensed class gets a licence; students added later get one, students who leave lose it. A student who moves between two licensed classes keeps ONE licence with the same start, no gap and no extra seat. Every class change goes through the licence rules: add / remove a student, join request approved, Excel/CSV import, class archived, role removed.
- **Waiting line** (answer B): when seats are full, a class student waits; the first in line gets the next free seat automatically. A licence given by hand is refused when seats are full ("No seat is free").
- **Fewer seats** (answer A): the newest licences end at once (latest started first); class students who lost theirs go to the end of the waiting line; the school admin gets a notice with the names, shown until dismissed; no e-mail.
- **Teachers** (answer C): a teacher sees and previews a course only with a teacher licence given by hand. A teacher who is also a school admin sees every course.
- **Revoking a grant** ends every licence of that grant.
- **Concurrency**: every licence change locks the grant row (`SELECT ... FOR UPDATE`), so two admins at the same moment can never pass the limit (tested).

## Migration 0006
- `content_grants`: `student_seats`, `teacher_seats` (NULL = unlimited, CHECK 0..100000), `UNIQUE (id, school_id)` for the composite keys below.
- `content_events`: two new history actions `seats_changed`, `licences_changed` (the CHECK is replaced; the downgrade deletes those lines first).
- New tables: `content_class_licences` (one ON licence per grant + class, partial unique index), `content_licence_notices` (open notices index), `content_licences` (role, source person/class, state, ended reason, who and when; CHECKs tie the fields to the state; ONE open licence per grant + person, partial unique index; tied to the person's membership by a composite foreign key `(user_id, school_id, role)` ON DELETE CASCADE, so removing the role removes the licence rows).
- Additive for 5c code (only new columns and tables), so 5c still runs on a database at 0006.

## Screens
- Owner, course page: Seats fields in "Grant to a school"; "Change seats" dialog that says before saving how many newest licences will end; Seats column per school.
- Our content: seat numbers for school admins and the owner; a **Licences** link for school admins only; the seat-reduction notices with Dismiss. A teacher without a licence reads how to get one.
- New **Licences** page (`/our-content/:courseId/licences`, school admins only): counters, Students / Teachers / Classes tabs, give by search, end a by-hand licence (confirm), license a class / turn it off (confirm), waiting numbers, the last 100 ended licences with the reason.
- Class page: "Licensed for: <course> (N students waiting for a seat)" for the people who see the class's students; adding a student to a full licensed class says they wait.
- EN/FR. Arabic falls back to English, as for all content screens.

## API
- Owner: `POST /api/admin/content/courses/{id}/grants` and `PATCH /api/admin/content/grants/{id}` take `student_seats` / `teacher_seats`; grants carry `students_used`, `students_waiting`, `teachers_used`.
- School admin (`/api/schools/{id}/...`; the owner is refused with `owner_numbers_only`; another school gets 404): `GET|POST content/{course}/licences`, `POST licences/{id}/end`, `POST content/{course}/class-licences`, `POST class-licences/{id}/end`, `GET licence-notices`, `POST licence-notices/{id}/dismiss`.
- `GET /api/schools/{id}/content` carries the seat numbers and, for a teacher, lists only courses with their teacher licence. Class detail carries `licensed_for` (null for a student).

## Rules I applied (also in docs/DECISIONS.md, "5d step 2" and "5d steps 3-4")
1. A licence that came from a class is not ended one by one: the admin removes the student from the class or turns the class licence off.
2. A by-hand licence stays whatever the classes do; giving by hand to a waiting student gives them the seat now.
3. A turned-off account keeps its seat until the admin ends the licence; removing the role frees it.
4. Un-archiving a class does not turn its class licences back on.
5. Dates and seats are changed separately by the owner.
6. LIMIT: Our content lists only courses available now, so a course whose grant has not started yet cannot be prepared from the screen (the server allows it).
7. Dev: the api container mounts `backend/migrations` (0006 had been invisible to it).

## Tests
- Backend: 292 pass (22 new: 6 database-rule tests on 0006, 16 licence tests: by hand to the limit and end, unlimited, two admins at once, class licence with waiting line and seat freeing, class off keeps by-hand licences, no one-by-one end of class licences, moving 7A to 7B and back, join approve and archive, role removal frees the seat, seat reduction with notice and waiting line, owner seat numbers checked, grant revoke, who may see, teacher licence for list and preview, import into a licensed class, class page line).
- Frontend: 232 pass (18 new: owner seat numbers, grant with seats and refusal of a bad number, Change seats warning and body, owner in a school sees numbers without the link, admin notices and dismiss, teacher views, Licences page counters / sources / waiting, give by search with waiting message, end with confirm, teachers tab, class on/off, ended reasons, "no seat" in words, teacher not allowed, French, class page line and waiting message). tsc, eslint clean.
- NOT clicked through in a browser by me (the seed admin password no longer signed in): test list docs/test-lists/2026-12-17-seats-licences.md.

## Not in this PR
Tracking and progress (group 6), students opening content (group 6/7), e-mails, a screen to prepare licences before a grant starts, Arabic strings.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
