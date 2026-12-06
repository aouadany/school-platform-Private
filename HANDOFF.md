# HANDOFF — School Learning Platform

Updated by Claude Code at the end of every task. Newest first inside each section.

## Current state
- Starter kit committed. No application code yet.
- Production: none. Online dev server: none yet (laptop only).

## Decisions taken
- Separate product from LearnStick; LearnStick foundations copied once; question bank reached by API/LTI.
- xAPI first, launched with cmi5; SCORM 1.2/2004 supported as an import format.
- Content stays on the platform; protected content shared by LTI link, file export only for school-owned content.
- Themes and design system copied from LearnStick (Paper / Slate).

## Next steps
1. FIRST-PROMPTS.md, prompt 1: read everything, propose the stack confirmation and the repo layout.
2. Prompt 2: local Docker setup running (database, Redis, API hello, web hello).
3. Prompt 3: copy LearnStick foundations (see docs/REUSE-FROM-LEARNSTICK.md).

## Open questions for the owner
- Backend framework exactly as LearnStick? (confirm from LearnStick's repo)
- Hosting provider and data location for the school.
- Parents in the first version?
- First integration: LTI with Moodle, Google Classroom, or Teams?
- Product name and domain.

## Backlog (not started)
- Content protection layer, LRS choice, H5P integration, live quiz, card quiz, exports.
