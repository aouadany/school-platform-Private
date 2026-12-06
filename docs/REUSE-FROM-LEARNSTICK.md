# Reuse from LearnStick

Copy once, then each product evolves separately. Never share LearnStick's database.

## Copy (adapt, remove LearnStick-specific parts)
| From LearnStick | Into the new project |
| --- | --- |
| Accounts, sign-in, password rules, roles | Core accounts; add Parent role and parent-child links |
| Schools (institutions), memberships, coordinator | School tenants |
| Classes, rosters, Excel import, join codes | As is |
| Seats and licences (book entitlements) | Grants of content packs to schools |
| Assignments (dates, attempts, release of results) | Base, then conditions |
| Design system (Paper/Slate tokens, primitives, theme switch, fonts) | As is |
| Translations (EN/FR, Arabic prepared) | As is, strings reviewed |
| Release scripts (backup, check, rehearsal, rollback), pre-push scan | Adapted to new servers |

## Do NOT copy
Books, chapters/objectives pipeline, question generation, AI models, twins, misconceptions, reports
tied to the bank, production data, .env files, any book text.

## How to export (owner)
1. In LearnStick's Claude Code session (dev server), ask: "List the exact files and folders that make up
   accounts, institutions/memberships/roles, classes/rosters/import, entitlements, assignments,
   design system, translations, release scripts and the pre-push scan, with their dependencies.
   Make a tar.gz of only those files (no .env, no data, no book content) in /root/export-for-school-platform/."
2. Copy it to the PC: scp root@<dev server>:/root/export-for-school-platform/<file>.tar.gz .
3. Unpack OUTSIDE the new repo (e.g. C:\Users\User\Documents\learnstick-export\) and give the path to
   this project's Claude Code (FIRST-PROMPTS.md, prompt 3).

## Connection to LearnStick at run time
- API: search the bank by grade/subject/chapter/objective, draw questions, receive results as xAPI.
- LTI 1.3: LearnStick launched as a tool (also usable from Moodle, Canvas, Teams).
- Needs a small LearnStick API addition later (a separate LearnStick task, through its own release process).
