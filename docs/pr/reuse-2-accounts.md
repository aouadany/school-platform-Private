# Group 2 — accounts, sign-in, passwords, roles

## What it does
- Backend + Docker scaffold: PostgreSQL 17, Redis 7, FastAPI 0.115 (Python 3.12), Alembic with ONE fresh initial migration.
- Accounts for any person; the platform level is owner or user, school roles (school admin, coordinator, teacher, student; several per person) are memberships (school-less until group 3), parent comes from parent links. Created by the owner (no self sign-up; join codes in group 4).
- Sign-in with short-lived access token + rotating refresh cookie; reuse detection; attempt throttle; temporary passwords (7 days) with a forced change; password history; students may have a generated username instead of an email.
- Owner-only admin API and Users page; parent-child links (a parent sees only their own children).
- Frontend: sign-in, welcome, My account, Change password, Users (owner). EN/FR/AR strings.
- Seed owner command reads OWNER_EMAIL / OWNER_PASSWORD from .env; never prints the password.
- Decisions recorded: per-school branding and address (plan only), SCORM postponed, two-step sign-in backlog.

## Tests
- Backend: 50 passed (docker compose -f docker-compose.dev.yml run --rm api pytest -q), against a throw-away database.
- Frontend: tsc, eslint, build clean; vitest 62 tests.

## For the owner
- Review docs/migrations-sql/0001_initial_accounts_schema.sql BEFORE the api service is started on the dev database.
- Dev test list: docs/test-lists/2026-12-06-accounts-sign-in.md.
- Reuse log: docs/REUSE-FROM-LEARNSTICK.md (Group 2).

🤖 Generated with [Claude Code](https://claude.com/claude-code)

## Changes after the owner's SQL review (2026-12-06)
- users.email is nullable with CHECK (email or username); no placeholder addresses; constraint renamed uq_parent_links_parent_child; index ix_sessions_expires_at.
- Roles: users.role = owner | user; new `memberships` table (school_id empty until group 3); parent from parent_links; guards and sessions read them (app/roles.py).
- Users page: owner-only "Link a child" / Unlink on each person's row (same rules as the API); new owner-only GET /api/admin/parent-links?parent_id=.
