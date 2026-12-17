# PR: Group 6b, students' My courses

Branch: `work/group-6b-students` (on top of main after 6a, PR 12). Plan: docs/GROUP-6-PLAN.md (6b, decision 5, screens). **No migration**, no new service, no new `.env` line, no new dependency.

## What it does
- **My courses** for every person with the Student role in the chosen school (also one who teaches elsewhere): one card per course they hold a licence for, with their OWN real progress only. Never a test, never seats, never other students.
- **States**:
  - open: a live licence, the grant is live now and the course has a published version;
  - not available: the grant has not started, has ended, or the course is retired ("available from <date>" when it has not started);
  - waiting: their number in the line;
  - ended: the licence ended; the work is kept and shown, with no button.
  - One card per course: an open licence wins over ended ones.
- **Open / Continue / Open again**: a REAL cmi5 launch (the 6a launch, `is_test = false`), counted in progress. It opens the first activity not yet done (all done: the first); a course with several activities lists each with its status and its own Open. The real registration is one per student and course and continues across licences (GROUP-6-PLAN decision 8).
- The lesson runs in the same sandboxed window as Preview, without the version number or the word "test", and closes itself when the lesson ends (6a `/done` page). Its error words are the student's own.
- A student's launch adds no line to the course history (that is the owner's record of content actions).

## Code
- Backend:
  - `app/my_courses.py`: the list and `open_course`.
  - `app/api/my_courses.py`: `GET /api/schools/{id}/my-courses` and `POST /api/schools/{id}/my-courses/{course}/open?au=`. Students only; the owner, school admins, teachers and coordinators get 403 `students_only`.
  - New schemas `MyCourseOut`, `MyCourseAuOut`.
- Frontend:
  - `student/MyCoursesPage.tsx`; route `/my-courses` (students only) and a nav link.
  - `shared/ProgressBadge.tsx`: the status word + an icon, the colour only repeats them. The 6a "Your test" line uses it too.
  - New icons `CircleIcon`, `ClockIcon`.
  - `PreviewDialog` `student` mode.
  - EN/FR `myCourses` texts (French uses "vous", like the rest of the app).

## Checked
- Backend: **343 passed**, 1 skipped (the real-LRS run, on demand). New tests/test_my_courses.py (5):
  - only students, only their licensed courses;
  - Open counts, Continue keeps the registration and abandons the old launch, never a test, no history line, the admin's own test does not touch the student's progress;
  - two activities: the next not done opens first, and each can be chosen;
  - waiting / ended / not available (grant ended, course retired) cannot be opened;
  - an ended then given-again licence continues the same work.
- Frontend: **243 passed** (student/my-courses-ui.test.tsx, 5 new); tsc and eslint clean.
- Real check on the laptop: Sam Student got a licence on School A's live Capacitors grant. His real launch of the real package (started through `open_course`, opened in the browser, completion and exit by the lesson's own calls) gave a real registration, progress Completed 1 of 1, **0 new refusals** and no test mark in the LRS.
- Rules I chose: DECISIONS "6b".

## Fixed after the tester's run (2026-12-17)
- A student who never opened a course saw "You no longer have this course. Your work is kept." because of an ended licence on an OLD, revoked grant. An ended licence is now listed only when the student opened that course (DECISIONS "6b FIX"). Tested; the tester's other items passed (phone width not reached: tool limit).

## Not in this PR
- The teacher's Progress tab on the class page, "rebuild progress from the LRS", and the official cmi5 test run (CATAPULT) are 6c.
- A student "start over" is not in group 6 (plan decision 8).
- An activity marked OwnWindow still opens in the window (6a limit).

## Test list
docs/test-lists/2026-12-17-my-courses.md

🤖 Generated with [Claude Code](https://claude.com/claude-code)
