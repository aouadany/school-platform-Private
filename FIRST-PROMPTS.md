# First prompts for Claude Code (paste one at a time, wait for the answer)

## Prompt 1 — understand and plan
Read CLAUDE.md, HANDOFF.md, README.md and every file in docs/ and .claude/skills/. Then give me, in
plain language: (1) your understanding of the product in 10 lines, (2) the repository layout you
propose (backend/, frontend/, deploy/, docs/, tests), (3) the exact stack and versions you propose,
matching LearnStick where possible, (4) the list of open decisions you need from me. Do not write code
yet. Record the proposal in docs/DECISIONS.md once I approve it.

## Prompt 2 — local environment
Create the local development setup: docker-compose.dev.yml with PostgreSQL, Redis, the API (hello
endpoint + health check), the web app (a hello page with the Paper/Slate theme switch), and Alembic
initialised. One command to start everything on Windows (PowerShell). Add tests that run in Docker.
Update README.md "Run it" section, HANDOFF.md, and give me a short test list to check it works.

## Prompt 3 — copy LearnStick foundations
Follow docs/REUSE-FROM-LEARNSTICK.md. First give me the exact list of LearnStick files/folders you
need (I will copy them from the LearnStick dev server into a folder outside this repo, e.g.
C:\Users\User\Documents\learnstick-export\), then adapt them here: accounts and sign-in, schools,
memberships and roles (+ parent role), classes and rosters, Excel import, seats/licences, the design
system, translations (EN/FR, Arabic prepared). Remove everything LearnStick-specific (books,
objectives, questions, AI). Tests, test list, PR text.

## Prompt 4 — content and tracking core (phase 2)
Build the activity framework (an activity type = launch + track + export), the content upload of a
cmi5 / SCORM zip (validated, stored in object storage, never executed on the server), the protected
content domain (signed short-lived links, sandboxed frame), a cmi5 launcher and an LRS connection
(choose the LRS with me first). Use docs/CONTENT-PACKAGE-FINDINGS.md: the sample Capacitors package
must launch and send its statements. Tests, test list, PR text.

## Later prompts
One phase at a time from docs/PRODUCT-BRIEF.md (library and builder, live and card quizzes, games,
LTI/Google/Teams, exports). Always: plan first, I approve, then build.
