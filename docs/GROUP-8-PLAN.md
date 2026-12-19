# Group 8 plan: assignments (quizzes, homework to hand in, due dates and marks)

Status (2026-12-19): DRAFT, waiting for the owner's decisions (section 2) and answers (section 8).
Asked by the owner on 2026-12-19: "proceed with group 8 plan". Builds on group 7: the course builder (7a), groups and
"Give to" (7b), completion rules, conditions, the grid and overrides (7c). The brief's "Advanced assignments: open / due
dates, schedules, prerequisites, per-student or per-group release, attempts, late rules" is what is left of phase 3
(the library, H5P blocks and LearnStick questions come after, section 7).

## 1. Goal
A teacher adds a **quiz** or a **homework** to a course, like a page or a link today. Students take the quiz (marked
by the platform) or hand in their work (text and / or files) before a **due date**. The teacher sees who has not handed
in, marks the work, writes feedback and returns it. Students see their marks and feedback; the teacher sees a **marks
book** per class. Quiz and homework results can open other items with the 7c conditions ("score at least 70 %").

## 2. Decisions I need from you (my recommendation first)
1. **How big is group 8? Recommended: three steps, you review after each.**
   - **8a Quizzes.** A new item kind "Quiz": questions, settings, the student takes it, automatic marking, results in
     the 7c grid and conditions.
   - **8b Homework.** A new item kind "Homework": instructions, the student hands in text and / or files, the teacher
     marks, writes feedback and returns it.
   - **8c Due dates and marks.** Due date and late rules on quizzes and homework, more time for one student, the
     student's "To do" list, the teacher's "To mark" list, the marks book per class with a CSV download.
   - Alternative: one big step (slower to review, harder to test).
2. **Question types in 8a.** Recommended five, each marked by the platform:
   - **One answer** (choose one of 2-8 options), **several answers** (tick all that are right; part marks: right ticks
     minus wrong ticks, never below 0), **true / false**, **short answer** (a list of accepted answers; capitals, extra
     spaces and Arabic letter forms ignored), **number** (with an allowed margin, e.g. 9.8 ± 0.1).
   - Each question: text written with the 7a page editor (bold, lists, images of the course, page language for Arabic),
     points (default 1), and optional feedback shown with the correction.
   - Later (section 7): matching, ordering, fill the gaps, maths formulas, questions from LearnStick's bank, a shared
     question bank of the school.
3. **Quiz settings.** Recommended defaults in brackets:
   - Attempts: 1, 2, 3 … or unlimited [1]. Which attempt counts: best or last [best].
   - Time limit: none or N minutes [none]. The clock is kept on the server: closing the tab does not stop it; when the
     time is up, what was saved is handed in automatically.
   - Mix the order of questions and of options [off].
   - Pass mark in % [none]; when set, the quiz can be "passed" / "not passed" for the 7c rules.
   - **When students see the right answers:** right after their attempt / after the due date / never [after the due
     date, so friends who have not taken it yet cannot be told]. Their own score: right after each attempt [on].
   - Answers are saved as the student goes (a lost connection loses nothing). **The right answers never reach the
     student's browser before they are allowed to see them** (checked by a test).
4. **Homework (8b).** Recommended:
   - The teacher writes instructions (page editor) and chooses what the student hands in: **text** (page editor,
     without images from outside), **files** (up to 5, 20 MB each: PDF, pictures, Word / PowerPoint / Excel /
     OpenDocument, sound, video), or both.
   - The student can change what they handed in until the teacher marks it or the due date passes (whichever comes
     first); each hand-in is kept (the teacher sees the latest, with the time).
   - Files the student hands in are never run: PDF and pictures open in the protected viewer of 7a (content domain,
     short links); the others are downloaded. Only the student, the class's teachers who may mark, and the school admin
     can open them.
   - Group homework (one hand-in for a team): later (section 7).
5. **Marking (8a short answers, 8b homework).** Recommended:
   - Homework: a mark out of N points (the teacher chooses N), or "Done / Not yet", or no mark; written feedback; then
     **Return** (one by one, or "Return all marked"). The student sees the mark and feedback only once it is returned.
   - "Not yet" sends the work back: the student can hand in again, even after the due date.
   - Quiz: the teacher can change the points of one answer (for example a short answer spelled another right way) and
     the score is recomputed; "accept this answer for everyone" adds it to the accepted list and re-marks all attempts.
   - Who marks: the same people who can change results in the 7c grid (an editor of the course who teaches the class,
     or a school admin). Coordinators and co-teachers: read only.
6. **Due dates and late work (8c).** Recommended:
   - A quiz or homework has a **due date** (optional) in addition to the 7a "available from / until" dates.
   - After the due date: **accepted and marked "Late"** [default], or refused. "Until" still closes it for good.
   - **More time for one student** ("extension"): a new due date and / or until date for that student on that item
     (the 7c grid cell gets "Give more time"). Kept when the item's own dates change.
   - Excused (7c) also works here: the item no longer counts for that student, nothing is "missing".
7. **What the student sees.** Recommended:
   - On the course page: the quiz / homework with its due date, status (Not started / Started / Handed in / Late /
     Marked / Returned / Missing) as icon + word, and the score once allowed.
   - A **To do** list on My courses: what is due in the next 14 days and what is late, oldest first.
   - The marks and feedback page for each quiz and homework.
8. **What the teacher sees.** Recommended:
   - On each quiz / homework: the list of students with status, score and time; "Not handed in" filter; open one
     student's work to mark it; a simple per-question summary for a quiz (how many got each question right).
   - The 7c grid shows scores and "Late" / "Missing" in its cells.
   - A **To mark** list across their courses (handed in, not marked, oldest first).
   - A **marks book** per class: students x quizzes and homework, marks and percentages, filters by group, a **CSV
     download** (names and marks only; opened in Excel). No averages across courses (school report cards are later).
9. **7c rules and conditions.** Recommended: a quiz behaves like a lesson for the rules (completed = handed in,
   passed / not passed by the pass mark, score at least / at most X %). A homework is "done" when handed in, or (a
   choice in its Rules) when marked "Done" / at least X %. Nothing new to learn in the Rules window.
10. **Tracking.** Recommended (documented in TRACKING-SPEC before code):
    - Quiz: the platform sends `attempted`, then one `answered` per question with success and score, then
      `completed` with the score and `passed` / `failed` when there is a pass mark. The activity ids follow 7b:
      `<home>/xapi/activities/tcourse/<course>/item/<item>` and `…/item/<item>/question/<question>`. Actor = the
      student's random tracking id, as always.
    - **What the student typed is NOT sent to the LRS** for short answers and homework (minors' own words stay in our
      database only); choices (option ids) and numbers are sent, as they say nothing about the student.
    - Homework: "submitted" (exact verb chosen in TRACKING-SPEC) and "scored" when returned. Files never go to the LRS.
    - A teacher's change of points is a new platform statement with the new score (the LRS keeps the history).

## 3. Data model: one migration per step (offline SQL shown to you before each)
- **8a (0011)** `quiz_questions`: item, position, kind, text (page JSON), options (JSON), accepted answer (JSON,
  never sent to the student before allowed), points, feedback. `quiz_attempts`: student, item, number, started, ends
  (time limit), handed in, score, max, passed. `quiz_answers`: attempt, question, answer (JSON), points, teacher's
  points, changed by / at. Quiz settings go in the item's `payload`, as for other kinds.
- **8b (0012)** `homework_submissions`: student, item, version, text (page JSON), handed in, late, state.
  `homework_files`: submission, storage key, name, type, size. `homework_marks`: student, item, points / done-not-yet,
  feedback (page JSON), marked by / at, returned at.
- **8c (0013)** `due_dates` on items (or in payload, decided at the start of 8c), `item_extensions`: item, student,
  due, until, given by / at.
- Every row carries the school; the database refuses rows mixing two schools (as in groups 4 and 7). Student files are
  stored under `schools/<school>/tcourses/<course>/handins/<student>/...`, never shared between schools.

## 4. Screens
- **8a** Builder: "Add > Quiz"; the quiz editor (questions list, add / edit / reorder by drag and keyboard, settings,
  "Try it as a student" that records nothing). Student: start page (number of questions, time, attempts left), one
  question per screen or all on one page (teacher's choice), "Save and hand in" with a check of unanswered
  questions, the result page. Teacher: results list and per-question summary.
- **8b** Builder: "Add > Homework" (instructions, what to hand in, points). Student: hand-in page (text editor, file
  picker with drag and drop AND a normal button), "Hand in", history. Teacher: list of hand-ins, the marking page
  (work on one side, mark and feedback on the other; "Next student"), Return.
- **8c** Due dates in the item dialogs; "Give more time" in the grid; the student's To do; the teacher's To mark; the
  marks book with CSV.
- All strings EN / FR (Arabic screens fall back to English as before; quiz text and homework can be Arabic and show
  right to left). Keyboard for everything, focus handling in dialogs, never colour alone, phone width (taking a quiz
  and handing in must work well on a phone), both themes.

## 5. Tests
- Backend: who can see / take / hand in / mark / return (author, co-editor, other teacher, coordinator, school admin,
  student of the class, student of another class, parent, another school); every question type and its marking
  (spaces, capitals, Arabic forms, number margins, part marks); attempts and "best / last"; time limit on the server
  (late hand-in refused, auto hand-in); **right answers absent from every student answer before allowed**; due date,
  late, refused, extension, excused; homework versions, file types and sizes, file access; marks hidden until
  returned; re-marking; 7c conditions on quiz and homework results; CSV content; school separation; route walker.
- Frontend: quiz editor, taking a quiz (keyboard only too), hand-in page, marking page, To do, To mark, marks book;
  EN / FR; vitest, tsc, eslint.
- A dev test list per step, as before.

## 6. Privacy and safety
- Students are minors: their typed answers and hand-ins stay in our database (not in the LRS); only the people who
  teach them (and the school admin) can open them; the CSV holds names and marks only.
- The students are told on the hand-in page not to upload photos of people or personal documents.
- Files are checked by name AND content, never run, served from the content domain only.
- The right answers are kept on the server until the student may see them; time limits are checked on the server.

## 7. Not in group 8
Live quizzes with teams and the card quiz (phase 4); LearnStick questions and a shared question bank (library group,
needs a LearnStick API task); matching / ordering / gaps / maths questions; group homework; peer marking; rubrics;
plagiarism checks; parents' view of assignments and marks (reports group); report cards and averages across courses;
sending marks to Google Classroom / Teams / LTI (phase 5); e-mail or phone reminders (notifications group).

## 8. Questions only you can answer
1. How long do we keep the files students hand in? (Recommended: as long as the course exists; the school admin can
   delete a course's hand-ins at the end of the year. A fixed automatic deletion can come later.)
2. Can a student see their homework mark before the teacher presses "Return"? (Recommended: no.)
3. Should coordinators see students' marks and hand-ins, or only the marks? (Recommended: marks and hand-ins, read
   only, as in the 7c grid: the brief says they "see class and grade results".)
