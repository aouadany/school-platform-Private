# Group 2 — accounts, sign-in, passwords, roles

## What it does
- Backend + Docker scaffold: PostgreSQL 17, Redis 7, FastAPI 0.115 (Python 3.12), Alembic with ONE fresh initial migration.
- Accounts for owner, school admin, coordinator, teacher, student, parent. Created by the owner (no self sign-up; join codes in group 4).
- Sign-in with short-lived access token + rotating refresh cookie; reuse detection; attempt throttle; temporary passwords (7 days) with a forced change; password history; students may have a generated username instead of an email.
- Owner-only admin API and Users page; parent-child links (a parent sees only their own children).
- Frontend: sign-in, welcome, My account, Change password, Users (owner). EN/FR/AR strings.
- Seed owner command reads OWNER_EMAIL / OWNER_PASSWORD from .env; never prints the password.
- Decisions recorded: per-school branding and address (plan only), SCORM postponed, two-step sign-in backlog.

## Tests
- Backend: 36 passed (docker compose -f docker-compose.dev.yml run --rm api pytest -q), against a throw-away database.
- Frontend: tsc, eslint, build clean; vitest 55 tests.

## For the owner
- Review docs/migrations-sql/0001_initial_accounts_schema.sql BEFORE the api service is started on the dev database.
- Dev test list: docs/test-lists/2026-12-06-accounts-sign-in.md.
- Reuse log: docs/REUSE-FROM-LEARNSTICK.md (Group 2).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
