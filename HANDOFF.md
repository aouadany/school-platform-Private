# HANDOFF — School Learning Platform

Updated by Claude Code at the end of every task. Newest first inside each section.

## Current state
- Git repo created (main = "Starter kit"); core.hooksPath = .githooks; pre-push hook tested (blocks a .zip and a fake token, passes a clean push). No remote yet.
- Decisions of 2026-12-06 are on branch work/decisions-2026-12-06 (not merged yet): stack, LRS, parents, monorepo, reuse rules.
- Group 1 (design system + translations) built on branch work/reuse-1-design-translations, waiting for the owner's review: frontend/ scaffold, 44 tests, tsc/eslint/build clean on Node 26. Test list: docs/test-lists/2026-12-06-design-system-translations.md; PR text: docs/pr/reuse-1-design-translations.md.
- No backend code yet. Production: none. Online dev server: none yet (laptop only).
- This PC: Git, Node 26.14, npm 11, Python 3.12.10, Docker 29.10 installed. Claude's shell needs PATH additions for git/node (session started before install).
- LearnStick export (read-only reference): C:\Users\User\Documents\learnstick-export, commit e820849e.

## Decisions taken
- Separate product from LearnStick; LearnStick foundations copied once; question bank reached by API/LTI.
- xAPI first, launched with cmi5; SCORM 1.2/2004 supported as an import format.
- Content stays on the platform; protected content shared by LTI link, file export only for school-owned content.
- Themes and design system copied from LearnStick (Paper / Slate).

## Next steps
1. Owner: run the dev test list for group 1, review the branch, merge work/decisions-2026-12-06 then work/reuse-1-design-translations.
2. Group 2: accounts, sign-in, passwords, roles (plan first; needs backend scaffold + Docker, i.e. prompt 2 pieces).
3. Prompt 2 (local Docker environment) is still to do; groups 2-6 follow one at a time.
4. Before prompt 4: verify the Yet Analytics LRS supports xAPI 1.0.3, State API and a cmi5 token flow.

## Open questions for the owner
- Hosting provider and data location for the school.
- First integration: LTI with Moodle, Google Classroom, or Teams?
- Product name and domain.

## Backlog (not started)
- Content protection layer, LRS choice, H5P integration, live quiz, card quiz, exports.
