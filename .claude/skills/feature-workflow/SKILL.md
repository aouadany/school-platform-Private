---
name: feature-workflow
description: How to build any feature or fix in this project, from plan to PR. Use for every code change.
---
# Feature workflow

1. Plan first: restate the request in plain words, list files to change, data/migration impact, risks,
   and how it will be tested. Wait for the owner's OK when the change is more than a small fix.
2. Branch: `work/<short-name>` from main. Never commit to main directly.
3. Build with tests: backend (pytest) and frontend (vitest) tests for the new behaviour, including the
   edge cases the owner mentioned. Run the FULL suites, plus type check, lint and build.
4. Migrations: one Alembic revision per change; generate the offline SQL and show it to the owner.
5. Scan before push: the pre-push hook must pass (no secrets, no content packages). Never use --no-verify.
6. Run it locally (docker compose) and write a dev test list (skill: dev-test-list).
7. PR text: title + description (what changed, why, tests, migration yes/no, known limits). Base: main.
8. Update HANDOFF.md (state, next steps, open questions) and DECISIONS.md if a decision was taken.
9. Report to the owner in short: what is done, where the test list and PR text are, what needs a decision.
Never claim something works without having run it. If a test fails, say so.
