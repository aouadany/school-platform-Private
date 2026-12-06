# Group 3: schools, roles per school, coordinator scope, Arabic per school, branding

Branch: `work/reuse-3-schools` (from main after group 2). Plan: docs/GROUP-3-PLAN.md. Migration: 0002 (SQL: docs/migrations-sql/0002_schools.sql, approved by the owner before it is applied).

## What it does
- Schools (tenants): owner creates, renames, turns off/on, sets an optional address name (slug, validated, reserved words refused; not used for routing yet).
- Memberships now belong to a school (foreign key, NOT NULL). A person may belong to several schools.
- One door: every `/api/schools/{school_id}/...` route uses `school_actor`. A school you have no role in is a 404; a person outside the school is a 404. The owner acts as school admin everywhere.
- School admin: creates every role (including appointing school admins), edits roles ("Edit roles", audited in `membership_events`), resets passwords, turns accounts on/off, links children, edits school settings and branding.
- Coordinator: creates teachers, students, parents; links children; resets passwords and turns off STUDENTS only; no roles, no settings.
- The last active school admin of a school can be neither removed nor turned off (owner included).
- An account is one thing across schools: a school may reset/turn off only people who belong to no other school; the owner can do the rest.
- Parent links stay inside one school (the child must be that school's student; the parent must be a person of that school).
- Per-school Arabic switch (default off); the language menu offers Arabic only if the master switch AND the school (or the owner) allow it.
- Branding: name, logo, browser icon, sign-in image (PNG/WebP only, size and dimension limits, type read from the file header), brand colour turned into accent tokens that pass 4.5:1 in both themes, live preview, header logo, tab title and icon.
- People table shows "Parent of" / "Parent" lines; the Create form empties after Create.
- Reset password dialog (generate or type a temporary password, same rules); rarer row actions under a keyboard-accessible More menu; a person created as a parent is remembered (users.parent_account) and shown as "Parent · no child linked yet".
- Frontend: Schools page (owner), School settings, People page that follows the school switcher (owner also has "All people"), Edit roles dialog, school switcher in the header when there is more than one school.

## Database change (0002)
New column `users.parent_account` (created-as-parent marker; backfilled for people with children). New tables `schools` (slug CHECK, colour CHECK), `school_assets` (CHECK image at most 2 MiB), `membership_events` (role CHECK); new column `users.home_school_id`; `memberships.school_id` becomes NOT NULL with a foreign key (ON DELETE RESTRICT: a school with memberships cannot be deleted). IT DELETES the group 2 school-less memberships (accounts stay). Down-migration provided.

## Tests
- Backend (pytest, Docker): 71 pass, including: every school route from the wrong school (404), every person route with another school's person (404 and nothing changes), coordinator limits, last-admin rule, parent links across schools, two-school person, school turned off, image limits and safe serving, a structural test that every school route goes through the school door.
- Frontend (vitest): 84 pass; tsc, eslint, build clean. New: brand colour AA for awkward colours in both themes, school switcher, People per staff kind, Edit roles.

## Not in this PR
Classes, rosters, join codes (group 4); SVG logos; branding in emails (no email sending yet); the sign-in page showing the school's branding before sign-in (needs the address work); two-step sign-in (backlog).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
