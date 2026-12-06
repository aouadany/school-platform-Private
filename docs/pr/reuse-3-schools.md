# Group 3: schools, roles per school, coordinator scope, Arabic per school, branding

Branch: `work/reuse-3-schools` (from main after group 2). Plan: docs/GROUP-3-PLAN.md. Migration: 0002 (SQL: docs/migrations-sql/0002_schools.sql, approved by the owner before it is applied).

## What it does
- Schools (tenants): owner creates, renames, turns off/on, sets an optional address name (slug, validated, reserved words refused; not used for routing yet).
- Memberships now belong to a school (foreign key, NOT NULL). A person may belong to several schools.
- One door: every `/api/schools/{school_id}/...` route uses `school_actor`. A school you have no role in is a 404; a person outside the school is a 404. The owner acts as school admin everywhere.
- School admin: creates every role (including appointing school admins), edits roles ("Edit roles", audited in `membership_events`), resets passwords, turns accounts on/off, links children, edits school settings and branding.
- Coordinator (owner decision 2026-12-06, replaces the earlier "coordinator manages students"): no People page, no account creation, no Edit roles, no resets. A school admin (or the owner) assigns teachers to a coordinator (`coordinator_teachers`; "Assign teachers"); the coordinator has one page, "My teachers" (assigned teachers: name, email). Their classes and students, and the coordinator's student password resets, move to group 4.
- Parent is an explicit role (a membership in a school, like the others). "Link a child" only on people with the Parent role; the child must be a student of the same school. Removing Parent while children are linked is refused ("Unlink the children first"). The "created as parent" idea and the derived-parent logic are gone.
- Several roles per person (admin + teacher, coordinator + teacher, teacher + parent) work and are tested.
- The last active school admin of a school can be neither removed nor turned off (owner included).
- An account is one thing across schools: a school may reset/turn off only people who belong to no other school; the owner can do the rest.
- Parent links stay inside one school (the child must be that school's student; the parent must hold the Parent role in that school).
- Per-school Arabic switch (default off); the language menu offers Arabic only if the master switch AND the school (or the owner) allow it.
- Branding: name, logo, browser icon, sign-in image (PNG/WebP only, size and dimension limits, type read from the file header), brand colour turned into accent tokens that pass 4.5:1 in both themes, live preview, header logo, tab title and icon.
- People table shows "Parent of" / "Parent" lines; the Create form empties after Create.
- Reset password dialog (generate or type a temporary password, same rules); rarer row actions under a keyboard-accessible More menu.
- Dev seed command `python -m app.seed_dev [--reset]`: recreates School A and B with an admin, a coordinator (with assigned teachers), teachers, students (with and without email), a parent with a child and a person in both schools. Temporary passwords go only to the git-ignored `.local/dev-logins.txt`; development only.
- Frontend: Schools page (owner), School settings, People page that follows the school switcher (owner also has "All people"), Edit roles dialog, school switcher in the header when there is more than one school.

## Database change (0002)
`parent` is added to the memberships.role and membership_events.role CHECK lists. New table `coordinator_teachers` (school, coordinator, teacher, created_by; unique per pair; two composite foreign keys onto `memberships` make the database itself require the Coordinator and Teacher roles in that school, and removing either role removes the assignment). New tables `schools` (slug CHECK, colour CHECK), `school_assets` (CHECK image at most 2 MiB), `membership_events` (role CHECK); new column `users.home_school_id`; `memberships.school_id` becomes NOT NULL with a foreign key (ON DELETE RESTRICT: a school with memberships cannot be deleted). IT DELETES the group 2 school-less memberships (accounts stay). Down-migration provided.

## Tests
- Backend (pytest, Docker): 77 pass, including: every school route from the wrong school (404), every person route with another school's person (404 and nothing changes), the coordinator has no people powers (403 on every people route), teacher assignment rules and the database-level role checks, Parent as a role (link rules, removal needs children unlinked), several roles in one school, last-admin rule, parent links across schools, two-school person, school turned off, image limits and safe serving, a structural test that every school route goes through the school door.
- Frontend (vitest): 102 pass; tsc, eslint, build clean. Includes: brand colour AA in both themes, school switcher, More menu items per role, Assign teachers dialog, My teachers page, navigation per role, Edit roles, reset dialog.

## Not in this PR
Classes, rosters, join codes (group 4); SVG logos; branding in emails (no email sending yet); the sign-in page showing the school's branding before sign-in (needs the address work); two-step sign-in (backlog).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
