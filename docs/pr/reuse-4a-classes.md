# Group 4a: classes, rosters, coordinator view, student password resets by teachers and coordinators

Branch: `work/reuse-4-classes` (from main after group 3). Plan: docs/GROUP-4-PLAN.md (approved 2026-12-07 with the owner's answers). Migration: 0003 (SQL: docs/migrations-sql/0003_classes.sql, shown to the owner before it is applied). Steps 4b (join codes) and 4c (Excel import) follow after the owner's review of 4a.

## What it does
- Classes belong to one school: name (unique per school among live classes, capitals ignored), grade, subject, archived (never deleted; a class with students cannot be deleted even in SQL).
- School admin creates any class and sets its teachers; a teacher creates their own class (becomes its teacher); a coordinator is read only. Archive and bring back.
- Teachers and students are attached through composite foreign keys onto `memberships` with a fixed role: the database itself refuses a person of another school, and removing the Teacher or Student role removes the person from the class.
- Who sees a class: admin all; teacher their own; coordinator the classes of THEIR assigned teachers; student their active, non-archived classes (teachers shown, other students never).
- Roster: admin or the class's teacher adds students (by a name search that needs two letters, shows at most 20, name and username only, never email, never another school) and removes them (the row stays as history, status "left"). Archived classes accept no new students.
- Password reset for a student of a class (teacher, coordinator, admin), same dialog as People (generate or type), recorded in `password_events` with the actor. Teacher/coordinator limits: the student is ACTIVE in the class, the class is not archived, the person holds only the Student role in this school, belongs to no other school, and is not the actor. Recomputed on every request: it ends at once when the student leaves, the class is archived, or the teacher is unassigned or removed from the class.
- Screens: Classes (admin, teacher, coordinator), one class page, My classes (student), "Classes" link per teacher on My teachers; navigation per role; route guards by the selected school's roles.
- Owner rule: Edit roles asks before removing the Student role from someone with class places (any status), in our Modal, with the count; leaving the school means turning the account off (keeps history). New `class-places` count routes.
- Dev seed now also makes four classes (three in School A, one in B).
- Tester round 2: every school-scoped page refreshes when the header school changes (keyed by school; "Choose a school" under All people); the interface language is saved on the account (PATCH /api/auth/me/language), applied at sign-in and reload, remembered per device, with browser/English defaults before sign-in and an Arabic fallback to English where the school does not offer it.
- Tester round 1: the back link of a student's class page goes to My classes (also while loading or on "not found"); each roster row carries `can_reset` (the same rule the reset route enforces) and People rows carry `can_manage` (`can_manage_account`), so the buttons show only where the server would accept them; a search of fewer than 2 letters says "Type at least 2 letters" (EN/FR).

## Database change (0003, additive)
New tables `classes`, `class_teachers`, `class_students`, plus one nullable column `users.language` with `CHECK (language IS NULL OR language IN ('en','fr','ar'))` (SQL lines: `ALTER TABLE users ADD COLUMN language TEXT;` and `ALTER TABLE users ADD CONSTRAINT ck_users_language CHECK (...)`). Down drops the column and the tables.

## Tests
- Backend: 102 pass (25 new in tests/test_classes.py): creation rules, name uniqueness and archiving, who sees what, coordinator scope and read-only, roster add/remove/re-add, the picker's limits, role removal removes the person from classes, every route from the wrong school (404), database-level isolation, reset rules (teacher, coordinator, limits, power ends at once, recorded actor, password never listed or logged).
- Frontend: 156 pass; tsc, eslint clean. New: classes list per role, class page per role, add student, reset dialog (generate and type), My classes, navigation and guards, labels on the new pages.

## Not in this PR
Join codes and approval (4b), Excel import (4c), assignments and content grants (later groups).

## Tester round 3
- Closing a dialog opened from a row's "More" menu returns focus to that row's More button (Assign teachers, Edit roles, Link a child, Password history); a test per dialog.
- People, More, "Password history": date, kind and who, never a password; EN/FR. School admins see it only for people they may manage in their school, the owner for anyone. New kind `staff_reset` (reset by a teacher or coordinator from a class roster) is added to 0003 (the CHECK on password_events.kind; SQL lines 73-75 of docs/migrations-sql/0003_classes.sql, downgrade maps it back to admin_reset).
