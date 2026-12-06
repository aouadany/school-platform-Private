# Group 4 plan: classes, rosters, Excel import, join codes, coordinator view and student resets

Status: APPROVED 2026-12-07 with the owner's answers (see "Approved answers" below and docs/DECISIONS.md). Build 4a first, stop for review. Branch when approved: `work/reuse-4-classes`.
Builds on group 3 (merged): schools, per-school roles, Parent role, `coordinator_teachers`, `can_manage_account`.
Source to reuse (read-only export, rewritten for our model): LearnStick `teacher_classes.py`, `imports/roster_v2.py`,
`0029_class_codes_and_redemption`, `0176_join_approval_password_events`.

## 1. Goal
A school has classes. A class has teachers and students. Students join by a teacher-approved code, or are loaded
from an Excel file. A coordinator sees the classes and students of the teachers assigned to them, and may reset those
students' passwords. Nothing from one school is ever visible in another.

## 2. Decisions I need from you (my recommendation first)
1. **Who creates a class?** Recommended: school admin creates any class and picks its teachers; a teacher creates a class
   for themself (they become its teacher). Coordinator: read-only on classes.
2. **Join code: signed-in students only.** The student already has an account (created by the school or the import) and
   enters the code. Codes never create accounts (students are minors; no open sign-up). Alternative later: a code that
   also creates the account.
3. **Who approves a join?** The class's teachers and the school admin. Not the coordinator (read-only).
4. **Can a teacher reset a student's password?** Not requested. Recommended: no; only school admin and the coordinator
   (for their teachers' students). Say if teachers should too.
5. **Import roles:** students and teachers only (plus the class). Admins and coordinators stay in the Users page.
   A "parent email" column is left for later.
6. **School year / archiving:** a class has an "archived" switch (no delete while it has students). Year rollover is a
   later group.

## 3. Data model: one migration, 0003 (offline SQL shown to you before release)
- `classes`: id, `school_id` (FK RESTRICT), name, `grade` (1-12 or text label, nullable), subject (nullable),
  `archived_at`, created_by, created_at. Unique (school_id, lower(name)) among non-archived. Unique (id, school_id)
  so children can point at the pair.
- `class_teachers`: class_id, school_id, teacher_id, `teacher_role` fixed `'teacher'`. Composite FKs: (class_id, school_id)
  -> classes, (teacher_id, school_id, teacher_role) -> memberships (CASCADE). The database itself refuses a teacher of
  another school; removing the Teacher role removes them from the class.
- `class_students`: class_id, school_id, student_id, `student_role` fixed `'student'`, `status`
  ('active' | 'pending' | 'refused' | 'left'), `requested_at`, `decided_by`, `decided_at`. Same composite FKs. Unique
  (class_id, student_id). A pending or refused student is not "in" the class anywhere in the app (every read filters
  `status='active'`).
- `class_codes`: id, class_id, school_id, `code` (8 characters, unambiguous alphabet, globally unique), `expires_at`,
  `max_uses` (nullable), `uses`, `status` ('active' | 'revoked'), created_by, created_at. Student codes only.
- `join_events` (audit): class_id, student_id, code_id, action (requested / approved / refused / withdrawn), actor_id, at.
- `password_events` already exists: coordinator resets are written there with the coordinator as actor.
- Dependency to add: **openpyxl** (MIT, maintained) for reading and writing .xlsx; recorded in DECISIONS.md first.

## 4. Who can see and do what
| Person | Classes | Students | Passwords |
|---|---|---|---|
| Owner | all, any school | all | any account except the owner |
| School admin | all classes of the school; create, edit, archive, assign teachers, approve | all students of the school; add and remove from classes; import | reset anyone who belongs only to this school (as today) |
| Teacher | own classes (create, edit, add and remove students, approve or refuse joins, make and revoke codes) | students of own classes | none |
| Coordinator | classes where one of THEIR assigned teachers teaches (read only) | students of those classes (read only) | reset, only for a student who is in one of those classes, holds only the Student role, and belongs to no other school |
| Student | "My classes" (active ones) and "Join a class" | themself | own change only |
| Parent | nothing new in this group | | |
- The coordinator rule is one new SQL-level helper (`coordinator_class_ids`) used by every coordinator read; a person who
  is not in the set is a 404, as for every other cross-boundary read.
- `can_manage_account` gets one new branch for the coordinator. Everything else in it is unchanged (nobody manages
  themself; nobody manages the owner; accounts in another school are owner-only).
- A student who left the class, or whose teacher was unassigned, stops being resettable by that coordinator at once.

## 5. Excel import (school admin and owner)
- Template download (xlsx, EN and FR headers accepted): role (student or teacher), first name, last name, email (optional
  for students), username (optional), class, grade.
- **Two steps, nothing written in the first.** Preview lists every row with its result and problems. Confirm re-reads the
  same file, checks again, and in ONE transaction creates the accounts, memberships and class places. All or nothing.
- Refused rows (the whole file waits until each is right): missing name, bad email, unknown role, email already used (in
  the file or by an existing account, including one in another school), student without a class, new class without
  grade, bad or duplicate username, more than 2,000 rows.
- Students without email get a generated username (existing rule). Each new person gets a temporary password (must
  be changed at first sign-in, 7 days). The list of logins is returned ONCE as a downloadable file and is never stored,
  logged or put in the audit trail.
- Safety: .xlsx and .csv only (macros .xlsm refused); file size cap 2 MB; cells are read as plain values and never
  evaluated; in the downloaded logins file any cell starting with `= + - @` is prefixed so Excel cannot run it; the file
  is processed in memory and not saved.
- Existing accounts are never changed by the import in this group (a row for an existing account is refused with a clear
  message). "Add existing students to a class" is a separate, safe screen (section 6).

## 6. Screens and API (EN/FR, Arabic falls back to English; every control labelled)
- All routes under `/api/schools/{school_id}/...` behind `school_actor(...)` (same door as group 3).
- **School admin / teacher:** Classes (list, search, create, edit, archive); Class page: Teachers, Students (add existing
  students by search, remove), Join requests (Approve / Refuse), Codes (create with expiry and max uses, copy, revoke).
- **Coordinator:** "My teachers" gains a link per teacher; new "Classes" page listing their teachers' classes; Class page
  read-only with the students and a **Reset password** button using the existing dialog (generate or type, shown once).
- **Student:** My classes; Join a class (code field, plain result: "Waiting for your teacher" / "You are in"); generic
  error for any bad code ("This code is not valid"), so a code's existence is not revealed.
- **Import page** (admin): download template, upload, preview table with row problems, confirm, download logins.
- Navigation per role in the selected school, route guards by that school's roles (as fixed in group 3).

## 7. Join-code rules
- A code works only for a signed-in person who holds the Student role in the class's school; anyone else gets the same
  generic message. Expired, revoked and used-up codes give the same message.
- Redeeming creates a `pending` place; the teacher or admin approves (`active`) or refuses. Repeating a code never
  creates a second row. A student already active gets "You are already in this class".
- Rate limit per account and per IP on the redeem route (reuse the sign-in limiter); the code is never written to logs
  (only the class id and result).
- A teacher sees only their own classes' requests; the admin sees the school's.

## 8. Tests (the important part)
- Isolation: every new school route called from the wrong school, from a coordinator, a teacher of another class and a
  student: 404 or 403 as appropriate. The route-walker test is extended so a new route without the school guard fails.
- Coordinator scope: sees exactly the classes of assigned teachers; unassign a teacher, remove a student, remove the
  Student role: reset becomes a 404 at once. Cannot reset a student who also belongs to another school, a teacher, or
  an admin. Reset writes `password_events` with the coordinator as actor; the temporary password is never returned in
  a list or logged.
- Database: a teacher or student of another school cannot be attached (composite FK); removing a role removes the place.
- Join codes: expired, revoked, max uses, wrong school, non-student, twice, race (two at once), rate limit, no code in
  logs; refused student is not in the roster.
- Import: each refusal row, atomic rollback when one row fails at confirm, duplicate file, 2,000+ rows, .xlsm, formula
  cells, French headers, no password in logs, logins file correct and not stored.
- Migration 0003 up and down on a copy with data; offline SQL regenerated into `docs/migrations-sql/`.
- Frontend: each page per role, keyboard use of dialogs, label test extended to the new pages, Arabic fallback.
- Dev seed extended: two classes in School A (one with a pending join request, one with a live code), a class in School B,
  an import sample with invented names; logins still only in `.local/dev-logins.txt`.

## 9. Build order inside the branch (three commits; I stop for your review after the last, or after each if you prefer)
1. **4a** classes, teachers, students, coordinator classes view and student reset, My classes. (migration 0003 part 1)
2. **4b** join codes, requests, approval. (part 2, same migration file while unmerged)
3. **4c** Excel import, template, logins file. (no new tables; openpyxl)

## 10. Not in this group (stays on the backlog)
Invite an existing account with acceptance; self-service account creation with a code; parent column in the import;
class-level content grants (group 5); assignments (group 6); year rollover; teacher password resets.

## Approved answers (2026-12-07), they override the recommendations above
1. Class creation: admin any class; teacher their own; coordinator read-only. 2. Join codes: signed-in students only.
3. Approvals: class teachers and school admin. 4. **Teachers MAY reset passwords** of students in their own active
classes (same limits as the coordinator rule; power ends at once when the student or the teacher leaves the class or
the class is archived; same dialog; password_events actor = the teacher). 5. Import: students and teachers; optional
"password" column (empty = generated; else 10+ characters, text, leading zeros kept, spaces trimmed, Excel dates
refused; amber non-blocking warning when rows share a password; logins file once, never stored). CSV UTF-8 only (BOM ok),
other encodings refused with "Save as CSV UTF-8, or use .xlsx"; test with French accents and Arabic names.
6. Archive only. Backlog: printable login cards (PDF). openpyxl is recorded in DECISIONS.md before use (added in 4c).
