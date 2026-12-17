# School Learning Platform — starter kit

This folder is the starting point of the new project. Claude Code reads CLAUDE.md and the docs/ folder
and follows the skills in .claude/skills/.

## 1. Install on your Windows PC (once)
1. Git for Windows — https://git-scm.com (keep the default options; it includes Git Bash).
2. Docker Desktop — https://www.docker.com/products/docker-desktop (enable WSL 2 when asked). Give it
   about 8 GB of RAM in Settings > Resources (your 32 GB laptop has room).
3. Node.js LTS — https://nodejs.org
4. Python 3.12 — https://www.python.org (tick "Add python.exe to PATH").
5. The Claude desktop app, signed in, with Claude Code available.

## 2. Create the project
1. Make a folder, e.g. C:\Users\User\Documents\school-platform, and unzip this kit into it.
2. On GitHub, create a NEW PRIVATE repository (e.g. learnstick/school-platform). Do not reuse the
   LearnStick repository.
3. In PowerShell, inside the folder:
   git init
   git config core.hooksPath .githooks
   git add .
   git commit -m "Starter kit"
   git branch -M main
   git remote add origin https://github.com/<owner>/school-platform.git
   git push -u origin main
4. Open the folder in the Claude desktop app (Claude Code), and paste the prompts from FIRST-PROMPTS.md
   one at a time.

## 3. What is in the kit
- CLAUDE.md — the rules Claude Code follows in this project.
- HANDOFF.md — the project's running state; Claude Code updates it after every task.
- docs/ — product brief, architecture, tracking spec, content-package findings, reuse plan, decisions.
- .claude/skills/ — project skills: feature workflow, dev test lists, release process, xAPI/cmi5,
  content-package check, Windows-safe commands.
- .githooks/pre-push — blocks pushes that contain secrets or content packages.
- docker-compose.dev.yml — local database, Redis (more services are added by Claude Code).
- .env.example — the settings names, without values. Copy to .env and fill locally; never commit .env.

## 4. Laptop first, online later
Build phases 1-3 on the laptop. When you start LTI, Google Classroom, Teams, the card quiz on phones,
or live sessions with real phones, create an online dev server with a domain and HTTPS
(see docs/ARCHITECTURE.md, "Environments").

## 5. Run group 2 (accounts) on your laptop
1. Copy .env.example to .env (once) and fill SECRET_KEY, OWNER_EMAIL, OWNER_PASSWORD yourself. Never share .env.
2. Review docs/migrations-sql/0001_initial_accounts_schema.sql, then tell Claude Code to apply it.
3. Start the database and API: `docker compose -f docker-compose.dev.yml up -d db redis api`
4. Create the owner once: `docker compose -f docker-compose.dev.yml run --rm api python -m app.seed_owner`
5. Backend tests: `docker compose -f docker-compose.dev.yml run --rm api pytest -q`
6. Web app: in the frontend folder, `npm run dev`, then open http://127.0.0.1:5173/login

## 6. The LRS (group 6, tracking)
1. .env needs five lines: LRS_DB_PASSWORD, LRS_API_KEY, LRS_API_SECRET, LRS_ADMIN_USER, LRS_ADMIN_PASSWORD (long random
   values; Claude Code makes them without showing them).
2. Once: `docker compose -f docker-compose.dev.yml --profile setup run --rm lrs-db-setup` (creates the `lrs` database and user).
3. Start it: `docker compose -f docker-compose.dev.yml up -d lrs`. Check: http://127.0.0.1:8080/xapi/about shows the versions.
4. Its admin page (this laptop only): http://127.0.0.1:8080/admin, user and password are the LRS_ADMIN_* lines of .env.
5. Official conformance check (optional, about 1 minute): `docker compose -f docker-compose.dev.yml --profile tools run --rm lrs-conformance`
   (needs the ADL suite cloned in .local/tools/lrs-conformance-test-suite). It writes test data into the LRS.
