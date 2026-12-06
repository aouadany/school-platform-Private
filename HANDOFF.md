# HANDOFF — School Learning Platform

Updated by Claude Code at the end of every task. Newest first inside each section.

## Current state
- Git repo created (main = "Starter kit"); core.hooksPath = .githooks; pre-push hook tested (blocks a .zip and a fake token, passes a clean push). No remote yet.
- Decisions of 2026-12-06 are on branch work/decisions-2026-12-06 (not merged yet): stack, LRS, parents, monorepo, reuse rules.
- No application code yet. Production: none. Online dev server: none yet (laptop only).
- This PC: Git works. Node, Docker and Python 3.12 were NOT found by Claude Code (may be a stale PATH; owner to confirm) - needed before any build or test run.
- LearnStick export (read-only reference): C:\Users\User\Documents\learnstick-export, commit e820849e.

## Decisions taken
- Separate product from LearnStick; LearnStick foundations copied once; question bank reached by API/LTI.
- xAPI first, launched with cmi5; SCORM 1.2/2004 supported as an import format.
- Content stays on the platform; protected content shared by LTI link, file export only for school-owned content.
- Themes and design system copied from LearnStick (Paper / Slate).

## Next steps
1. Owner reviews the plan for reuse group 1 (design system + translations), then merges work/decisions-2026-12-06.
2. Install/confirm Node LTS, Docker Desktop, Python 3.12 on the PC.
3. Group 1 on its own branch, then stop for review; groups 2-6 follow one at a time (order in docs/DECISIONS.md).
4. Prompt 2 (local Docker environment) is still to do; group 1 needs at least a minimal frontend scaffold.

## Open questions for the owner
- Backend framework exactly as LearnStick? (confirm from LearnStick's repo)
- Hosting provider and data location for the school.
- Parents in the first version?
- First integration: LTI with Moodle, Google Classroom, or Teams?
- Product name and domain.

## Backlog (not started)
- Content protection layer, LRS choice, H5P integration, live quiz, card quiz, exports.
