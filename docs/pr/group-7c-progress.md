# PR: Group 7c, rules, locks and the students' progress grid

Branch: `work/group-7c-progress` (on top of main after 7b, PR 16). **No migration**: the columns came with 0009 and 0010. No new package, no new service, no new `.env` line.

## What it does
- **Rules** (More > Rules on each section and item of the builder):
  - when an item counts as done: page, file, link = opened (default), marked done by the student, or not counted; lesson = its own cmi5 rule (default), completed, passed, or a minimum score;
  - conditions to open: another item done / passed / not passed / score at least or at most X (lessons), or a whole section done; ALL or ANY; "do this section in order";
  - **only for** groups and / or students (the others never see it);
  - "hide it while it is locked".
  Each row shows its rules in words. Conditions that make items wait for each other are refused with the titles; an item or section a condition uses cannot be deleted (the titles are listed).
- **Students**: a locked section or item shows a padlock AND "Locked" with the reason in a sentence ("Opens after “Lesson 2” is done", "Opens on 12 January"), and cannot be opened. "Mark as done" shows only where the rule asks for it. An item already done stays open. Nothing is stored as "unlocked": locks are computed from the records every time.
- **Students' progress** (button on the course page): one class at a time, filter by group, students x published items, each cell an icon and a word (Done, Excused, Not passed, Locked, Started, Not started, Not for them), totals; click a cell for "why is this locked for Sam?". An editor who teaches the class, or a school admin, can **mark as done**, **excuse**, or remove that change; others (co-teachers, coordinator) only look. Overrides are kept when a rule changes.

## Code
- Backend: `app/item_rules.py` (checks, loop finder, the evaluation for any number of students), `app/teaching_grid.py` (grid, overrides); `app/teaching.py` (saving rules, refusing loops and deletes in use, copy keeps the conditions), `app/my_teaching.py` (the student's page follows the rules, locked items refused with 409 `locked`); routes `PATCH .../sections|items` (new fields), `GET /courses/{id}/grid`, `PUT /courses/{id}/grid/override`. `CodedError` can carry a few plain fields (`titles`).
- Frontend: `teaching/RulesDialog.tsx`, `teaching/Reasons.tsx` (reasons in words, shared by the student page, the grid and the builder), `teaching/ProgressGridPage.tsx` (route `/courses/:id/progress`), builder rows show their rules, `student/MyTeachingCoursePage.tsx` padlocks; EN/FR `rules`, `grid`.

## Checked
- Backend: **401 passed**, 1 skipped (real-LRS run, on demand). New tests/test_rules.py (6): rules checked when saved (every refusal code, loops, read-only people), locks and their reasons with Mark as done, "only for" groups and students, the grid with why-locked and overrides (kept after a rule change; coordinator reads only; another class's student refused), delete refused while a condition uses it and copies keep the rules, the lesson conditions and scores (at least / at most include X, ANY, excused).
- Frontend: **268 passed** (teaching/rules-ui.test.tsx, 4 new); tsc and eslint clean.
- Manual test (2026-12-19): owner items 1-2 OK; tester items 3-20 OK except 14 "Partly", which was a mistake in the test list (Tom teaches only 7A, so the grid rightly lists only 7A); list corrected. Phone width (375 px): owner OK, the grid scrolls sideways.
- Rules I chose: DECISIONS "7c rules, locks, the grid". Test list: docs/test-lists/2026-12-19-rules-progress.md. TRACKING-SPEC: overrides are not sent to the LRS.

## Not in this PR
- Quizzes and homework to hand in (group 8), nested AND / OR in the editor, per-student date changes, certificates.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
