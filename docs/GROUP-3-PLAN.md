# Group 3 plan: schools, memberships, coordinator, branding

> **Superseded in part (owner, 2026-12-06):** Parent is now an explicit membership role, and the coordinator has no people powers (only "My teachers", with teachers assigned by a school admin). See the last entry of docs/DECISIONS.md. The tables below describe the first plan.

Status: PLAN ONLY, for the owner's review. Nothing here is built. Branch when approved: `work/reuse-3-schools`.

## Goal
Turn the school-less memberships of group 2 into real schools (tenants). A school admin manages only their own school.
Several roles per person, per school, stay supported. The owner can fix a wrong role.

## 1. Data model (one new migration, 0002; offline SQL shown to the owner before it is applied)
- `schools`: id, name, `slug` (nullable, unique, lower-case; reserved for the later address work, not used for routing yet),
  `active`, `arabic_enabled` (default false), branding columns (below), created_at.
- `memberships.school_id`: add the foreign key to `schools` (ON DELETE CASCADE) and make it NOT NULL after the
  school-less rows are handled (pre-production: the owner assigns or deletes them in the Users page before the migration;
  the migration refuses to run if any remain, with a clear message).
- Unique (user_id, school_id, role) stays. Index on school_id.
- No data of one school is ever returned by a query that does not filter on `school_id` (see section 4).

## 2. Roles and who can do what
| Role | Scope |
|---|---|
| Owner | All schools. Creates schools, appoints the first school admin, edits roles anywhere. |
| School admin | Own school only: people, roles inside the school, branding, Arabic setting. |
| Coordinator | Own school, read plus limited write: sees people and (later) classes; can create teachers and students; cannot change roles of admins, branding or settings. |
| Teacher, student | No admin screens in this group. |
| Parent | Not a role; still comes from parent links. A parent link is only allowed between people of the same school. |
- A person may be in several schools (for example a teacher in two). Sign-in stays one account; the school is chosen
  after sign-in when there is more than one (a small "Choose your school" screen). The chosen school goes in the session, not the token.
- The one-live-session rule for students stays: it applies to a person whose only role in ANY school is student.

## 3. Screens and API (all strings in EN/FR; Arabic falls back to English)
- Owner: Schools list, Create school, Edit school (name, slug, active), "Appoint school admin" (pick or create a person).
- School admin and coordinator: the existing Users page, now school-scoped (same component, API filters by the signed-in
  person's school). Coordinator sees it without role editing and without reset for admins.
- **Edit roles (owner's request):** on each person's row, "Edit roles" opens a dialog listing that person's memberships
  per school with Remove, and "Add role" (school + role). Rules: cannot remove the last school admin of a school; a
  school admin edits only their own school; every change is written to an audit row (who, whom, what, when). Fixes the
  "created with the wrong role" case without deleting the account.
- Create user: the role is chosen first (already so); the school is taken from the creator's school, or picked by the owner.
- API under `/api/admin/...` becomes `/api/schools/{school_id}/...` for school-scoped calls; the owner-only calls stay
  under `/api/admin/schools`. One dependency `require_school_role(school_id, *roles)` is the only door; every route uses it.

## 4. Tests that prove the limit (the most important part)
- School admin of A cannot list, read, create, edit, reset the password of, deactivate or change roles of a person who
  is only in school B (404, not 403, so existence is not revealed).
- A coordinator cannot do what only a school admin can; cannot edit an admin.
- Parent link across two schools is refused.
- The last school admin cannot be removed; the owner can always fix it.
- A person in two schools sees only the chosen school's people.
- A test that walks every route in the app and fails if a school-scoped route does not use the school guard.
- Migration test: 0002 up and down on a copy with data.

## 5. Per-school Arabic setting
- `schools.arabic_enabled`, default OFF. The language switcher shows Arabic only when the master switch
  (ARABIC_ENABLED) is on AND the school setting is on. Owner and school admin can turn it on. Shown as "(preview)" until the Arabic is reviewed.

## 6. Per-school branding (from the 2026-12-06 decision)
- Settings page for school admin: display name, logo, favicon, sign-in page image, brand colour.
- Uploads: PNG, JPEG, WebP and SVG only; size and dimension limits; SVG is sanitised (no scripts, no external
  references) or converted to PNG; stored in object storage under the school, served with safe headers. No innerHTML.
- Brand colour is turned into the accent tokens (primary, hover, focus) and checked for WCAG 2.2 AA contrast against the
  light and dark themes; a colour that fails is adjusted or refused with a clear message. A live preview shows the sign-in page and a header before saving.
- Branding applies to: header, sign-in page, browser tab (title and favicon), and system emails.
- The sign-in page shows the school's branding only when the school is known (after the address work; until then it is
  the platform default, and branding appears after sign-in).

## 7. The slug (address groundwork only)
- A nullable unique `slug` on schools, validated (a-z, 0-9, hyphen, 3-30 characters, a reserved-word list such as www, api, admin).
- Not used for routing in group 3. At going live: subdomain per slug, optional own domain by CNAME, Host-based
  school resolution, and OIDC/LTI redirect URIs per school domain (see DECISIONS.md).

## 8. Out of scope here
Classes, rosters, join codes (group 4); content grants (group 5); assignments (group 6); two-step sign-in (backlog,
before the first real school); Google/Microsoft sign-in.

## 9. Order of work inside the group (small, reviewable commits)
1. Migration 0002 + models; offline SQL for the owner's approval. STOP for approval.
2. School guard, owner Schools API, tests that prove the limit.
3. Scope the Users API to a school; "Edit roles" with audit and last-admin rule.
4. Frontend: Schools (owner), scoped Users, Edit roles dialog, school chooser.
5. Per-school Arabic setting.
6. Branding (settings, uploads, colour checks, preview, emails).
7. Test list, PR text, HANDOFF.

## 10. Questions for the owner
1. Should a coordinator be able to reset student passwords? (Proposed: yes for students and teachers, not for admins.)
2. May one person belong to several schools from the start, or only one school per person for now? (Proposed: several, with the chooser.)
3. First school admin: appointed by you only, or can a school admin appoint another? (Proposed: both, never removing the last.)
4. Branding: is SVG upload wanted for the logo, or PNG only to keep it simpler and safer? (Proposed: PNG, JPEG, WebP now; SVG after the sanitiser review.)
