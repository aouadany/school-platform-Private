# School Learning Platform — instructions for Claude Code

Read this file, HANDOFF.md and docs/ before any work. Update HANDOFF.md at the end of every task.

## What we are building
A learning platform for one school first (then other schools as separate tenants): school admin,
coordinators, teachers, students, parents; courses; protected content (HTML / cmi5 / SCORM / H5P);
real xAPI tracking in an LRS; a library + drag-and-drop builder for teachers; conditional assignments;
live quizzes with teams; card quizzes scanned by camera; serious games; import/export; LTI 1.3 with
Deep Linking, Google Classroom, Microsoft Teams. Full brief: docs/PRODUCT-BRIEF.md.

It is a SEPARATE product from LearnStick (the owner's question-bank platform). LearnStick foundations
are copied once (docs/REUSE-FROM-LEARNSTICK.md); LearnStick's question bank is reached live through its
API or LTI, never through its database.

## People and roles
- The owner decides scope and runs every production command. Ask before anything irreversible.
- You (Claude Code) build on the laptop (and later the online dev server), write tests, test lists,
  PR texts, and keep HANDOFF.md current.
- Explain in plain language; the owner is not a full-time developer. Short answers, numbered steps.

## Stack (confirm in docs/DECISIONS.md before changing)
- Backend: Python (same family as LearnStick), PostgreSQL, Alembic migrations, pytest.
- Frontend: React + TypeScript + Vite, vitest, eslint. RTL-safe CSS (logical properties).
- Redis for queues and live state. S3-compatible object storage for content. An LRS for xAPI.
- Local development: Docker Compose (docker-compose.dev.yml). Owner's PC: Windows, PowerShell 5.1.

## Rules (always)
1. Never put secrets (API keys, passwords, tokens) in code, chat, docs or commits. Only in .env files
   that are git-ignored. Never print a .env file; show only the one line needed.
2. Never commit content packages, book text, student data or real names. Test fixtures are invented.
3. Every change: branch -> code + tests -> run the test suites -> dev test list -> PR text -> owner merges.
   Skill: feature-workflow.
4. Database changes only through Alembic migrations; show the owner the offline SQL before release.
5. Production: the owner runs the commands; you write them (skill: release-process) and they are
   reviewed before running. Read-only checks unless the owner approved a write; write scripts are a
   ROLLBACK dry run first.
6. Commands for the owner must work in Windows PowerShell 5.1 (skill: windows-commands).
7. Languages: English, French, Arabic in the interface (Arabic right-to-left). No hard-coded UI text:
   every string goes through the translation files.
8. Accessibility: WCAG 2.2 AA contrast, keyboard use, focus handling in dialogs, never colour alone.
9. Security: no innerHTML / dangerouslySetInnerHTML for content; protected content runs on its own
   domain in a sandboxed frame, served by short-lived signed links.
10. Tracking: follow docs/TRACKING-SPEC.md and the xapi-cmi5 skill (stable IDs, verbs, context).
11. Open-source components: check licence and maintenance before adding; record it in docs/DECISIONS.md.
    Avoid GPL/AGPL unless the owner accepts it.
12. Privacy: students are minors. Collect only what teaching needs; camera images (card quiz) are never
    stored or sent; each school's data is separate.
13. Do not mention AI vendors by name inside the product UI.

## Where things are
- docs/PRODUCT-BRIEF.md      roles, features, phases
- docs/ARCHITECTURE.md       services, domains, data model, integrations
- docs/TRACKING-SPEC.md      xAPI / cmi5 statements and IDs
- docs/CONTENT-PACKAGE-FINDINGS.md  analysis of the first real content package
- docs/REUSE-FROM-LEARNSTICK.md     what to copy from LearnStick and how
- docs/DECISIONS.md          decision log (append, never rewrite history)
- HANDOFF.md                 current state, next steps, open questions (update every task)
- FIRST-PROMPTS.md           the owner's first prompts, in order
