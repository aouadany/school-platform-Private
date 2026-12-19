# Group 8 plan: assignments (questions, hand-ins, groups, rubrics, marks)

Status (2026-12-19): APPROVED (owner: "All as recommended"), all decisions of section 3 and the 5 questions of section 9 as recommended (DECISIONS 2026-12-19).
- Draft 1 (same day) split the work into "quiz" and "homework".
- The owner then asked for:
  - one assignment that is either instructions only or questions;
  - late work accepted with a "Late" label by default, or not accepted (the teacher's choice);
  - an "upload documents" switch;
  - group hand-ins with one group mark that the teacher can change per member;
  - rubrics, per question or for the whole assignment;
  - a rich "document" editor for teacher and student (like Blackboard's), with HTML, links, embedded video, attached
    documents and maths as in LearnStick;
  - formative / summative (formative is not counted in the overall grade).
- The owner also asked for research on the best way to do each.

Builds on group 7: the course builder (7a), groups and "Give to" (7b), rules, conditions, the grid and overrides (7c).

## 1. Goal
A teacher adds an **Assignment** to a course, like a page or a link today. It is either:
- **instructions only**: the student answers in one answer box and / or attaches files; or
- **questions**, like an exam: question 1 with its own answer box, then question 2, and so on.

Each question has its points and, if the teacher wants, a rubric. Questions with choices or numbers are marked by the
platform; written answers are marked by the teacher.

Students work alone or as a **group** (one hand-in, one group mark, which the teacher can change for each member).

There is a **due date**. Late work is accepted and labelled "Late" by default, or refused if the teacher says so.

The teacher marks (with or without a rubric), writes feedback and returns the work.

Each assignment is **formative** (practice, not counted in the overall grade) or **summative** (counted).

Students see their marks and feedback; the teacher has a **marks book** per class.

## 2. What the research shows (the best of each, and what to avoid)

| Topic | Who does it well | What we take |
| --- | --- | --- |
| One editor everywhere | Blackboard Ultra: the same editor in documents, questions, answers and feedback; a maths tool; attachments; video by pasting its link. Raw HTML is NOT typed in the text: it goes in a separate **HTML block**. | The same editor for the teacher's instructions and questions, the student's answers and the teacher's feedback. HTML only in its own block, shown in a sealed frame. |
| Assignment with questions | Blackboard Ultra "assessments": instructions plus questions; an assignment with only instructions is the same thing with no questions. | One kind "Assignment", with or without questions. No separate "quiz" and "homework" to learn. |
| Late work | Blackboard Ultra: accepted and marked late by default; the teacher can "prohibit submissions after due date". Work in progress is then handed in automatically at the due date, and students given more time are not affected. Teams flags late work in a Status column. | The same: "Late" by default, a switch to refuse; automatic hand-in of work in progress; "more time" per student. |
| Group hand-in | Canvas: one group mark copied to every member, with "grade each student individually" and a comment for one student only. Moodle: one member hands in for the group; "every member must confirm" exists but causes blocked hand-ins, and universities advise turning it off. | One member hands in for the group, everyone sees it. The group mark goes to every member; the teacher can change one member's mark and write to one member. No "everyone must confirm". |
| Rubrics | Google Classroom: up to 50 criteria and 10 levels, "Reuse rubric" makes a copy (editing it does not change the original), points optional. Teams: rubrics saved to a personal list, points optional. | Criteria x levels, points optional, a "My rubrics" list, reuse = copy. One for the whole assignment and / or one per question. |
| Formative | Blackboard Ultra: a "Formative" switch shows a label to students and teachers and adds a filter in the gradebook. Canvas: "do not count towards the final grade", but students see a confusing "!" next to the mark. | A "Practice (not counted)" label in words on every screen. Formative marks are shown and filterable, never in the overall grade. |
| Maths | LearnStick uses **MathLive** (MIT, maths keyboard, screen-reader speech, MathML output) to write maths and **KaTeX** (MIT) to show it. | MathLive to write maths, same as LearnStick, with a palette of ready expressions. Shown in a way that obeys rule 9 (decision 2). |

Sources:
- Blackboard Ultra editor: [Blackboard help, Work with text](https://help.blackboard.com/Learn/Instructor/Ultra/Course_Content/Create_Content/Create_Course_Materials/Work_With_Text), [Reading TEL, Ultra text editor](https://sites.reading.ac.uk/TEL-Support-Staff/ultra-text-editor/), [UQ, HTML block](https://elearning.uq.edu.au/node/15758).
- Blackboard Ultra late work and formative: [Lesley, Ultra assignments](https://support.lesley.edu/support/solutions/articles/4000209060), [Rochester, Ultra assessments](https://tech.rochester.edu/wp-content/uploads/Assessment_Dec25.pdf), [Southampton, formative](https://elearn.soton.ac.uk/knowledge-base/bb-no-marks).
- Canvas group marks: [UMN, grade group assignments individually](https://it.umn.edu/services-technologies/how-tos/canvas-grade-group-assignments).
- Canvas "do not count": [KSU, exclude from final grade](https://support.ksu.edu/TDClient/30/Portal/KB/Article/134/Excluding-an-assignment-from-the-final-course-grade-in-Canvas), [Canvas idea, truly ungraded](https://community.canvaslms.com/ideas/5546).
- Moodle group hand-in: [Monash](https://www.monash.edu/student-academic-success/moodle/moodle-assignments/submit-a-group-assignment), [Moodle MDL-53780](https://tracker-old.moodle.org/browse/MDL-53780).
- Rubrics: [Google Classroom, rubrics](https://support.google.com/edu/classroom/answer/9335069), [Teams, rubrics](https://support.microsoft.com/en-us/education/create-and-manage-grading-rubrics-in-microsoft-teams), [Teams, grade and return](https://support.microsoft.com/topic/63e5efdd-be09-47f0-87ea-e8e4bcb45aa4).
- MathLive: [MathLive README](https://raw.githubusercontent.com/arnog/mathlive/master/README.md).

## 3. Decisions I need from you (my recommendation first)

### 1. Steps. Recommended: four steps, you review after each.
- **8a The document editor.** The 7a page editor grows into the "document" editor:
  - maths;
  - embedded video;
  - attached documents;
  - the HTML block;
  - callout boxes.
  It is used in pages now, and in assignments from 8b. You can test it on pages straight away.
- **8b Assignments.** The new item kind:
  - instructions only or questions, with the question types;
  - points;
  - due date and late rules;
  - the "students can attach files" switch;
  - formative / summative;
  - attempts and time limit;
  - the student's answer page and hand-in;
  - automatic marking.
- **8c Marking.** Rubrics (whole assignment and per question), the marking page, feedback, Return, changing a mark,
  the "To mark" list.
- **8d Groups and the marks book.**
  - Group hand-ins with the group mark and per-member changes.
  - More time for one student.
  - The student's "To do".
  - The marks book with the overall grade (summative only) and a CSV download.
- Alternative: fewer, bigger steps (slower to review, harder to test).

### 2. The document editor (8a)
Recommended: one editor for every rich text in the product: pages, instructions, questions, the student's answers
and the teacher's feedback. It is built on the 7a editor (TipTap, MIT), stored as JSON, never as HTML.

What a document can hold:
- **Text**: headings, bold / italic / underline, lists, quotes, tables, links (https or mailto), text direction per
  paragraph (Arabic right to left).
- **Maths**:
  - A maths button opens the MathLive keyboard (the same as LearnStick), with a palette of ready expressions:
    fraction, power, square root, index, ± , ×, ÷, ≤ ≥ ≠, π, angle, vector, units (m/s, m/s², N, J, Ω), sums,
    integrals, and chemistry formulas (H₂O, arrows).
  - Stored as LaTeX inside the JSON.
  - Shown as MathML that our code builds piece by piece from an allowed list of maths tags. Modern browsers draw
    MathML themselves, and screen readers read it.
  - We do not use KaTeX's HTML string, because it would need innerHTML (rule 9). I check this at the start of 8a.
- **Video**:
  - The teacher pastes a YouTube or Vimeo link and it plays inside the page.
  - It uses the privacy mode (youtube-nocookie.com, Vimeo's do-not-track) in a sealed frame.
  - Other video sites: a link card that opens in a new tab.
  - Uploaded video files: the 7a protected viewer.
- **Attached document**: a file card (PDF, pictures, Office, sound, video) that opens in the 7a protected viewer or
  downloads. Pictures can also sit inside the text.
- **Callout box**: "Note / Tip / Warning", each with an icon AND a word.
- **HTML block (teachers only)**:
  - For embed codes from other sites (a GeoGebra applet, a Google Form, a PhET simulation).
  - It is NOT mixed into the page: it is shown in a **sealed frame served from the content domain**, with no access to
    the app, its cookies or the student's account (rule 9). The teacher is warned that the site they embed sees the
    student's visit.
  - Students cannot add HTML.
  - The school admin can turn HTML blocks off for the school (on by default? see question 4).
- What a **student** can use in their answers: text, tables, maths, links, pictures and attached files (when the
  teacher allows files). No video embeds, no HTML.
- Limits: 5 MB of text and structure per document, attachments as in 7a (50 MB, pictures 10 MB).

### 3. The assignment (8b)
Recommended: one item kind **"Assignment"**.
- **Instructions** (document editor), then either:
  - **No questions**: the student has one answer box (a document) and / or attaches files; or
  - **Questions**: "Add a question" as often as needed; each question has its text (document), its points, an
    optional rubric, and its own answer area for the student.
- **Question types**:
  - **Written answer**: an answer box (document, with maths), plus files if allowed. Marked by the teacher.
  - **One answer**, **several answers**, **true / false**: marked by the platform. Several answers gets part marks:
    right ticks minus wrong ticks, never below 0.
  - **Short answer**: a list of accepted answers; capitals, spaces and Arabic letter forms ignored. Marked by the
    platform; the teacher can accept another answer.
  - **Number**: with an allowed margin, e.g. 9.8 ± 0.1, and an optional unit. Marked by the platform.
  - **File only**: the student uploads files for this question, e.g. a photo of a drawing. Marked by the teacher.
  - Later (section 8): matching, ordering, fill the gaps, maths expression answers marked automatically, questions
    from LearnStick's bank.
- **Organising questions**:
  - Drag and drop AND keyboard / "Move up / down".
  - Optional headings ("Part A") between questions.
  - "Copy questions from another assignment".
- **Settings**, with recommended defaults in brackets:
  - **Formative / summative** [summative]. Formative shows "Practice (not counted)" on every screen, as an icon and
    words.
  - **Students can attach files** [off]: a switch for the whole assignment, and one per written question.
  - **Points**: the sum of the questions' points, or a total the teacher types when there are no questions [10].
  - **Due date** [none]. Late work: **accepted and labelled "Late"** [default], or **"Do not accept work after the due
    date"**. When it is refused, work in progress is handed in automatically at the due date.
  - The 7a dates "available from / until" still work: "until" closes the assignment for good.
  - **Attempts**: 1, 2, 3 … or unlimited [1]. Which counts: last or best [last, so that a teacher's feedback leads to a
    better new version].
  - **Time limit** (exam mode) [none]:
    - The clock runs on the server, so closing the tab does not stop it.
    - When time is up, what was saved is handed in.
    - A "time left" bar is shown in words and numbers, never colour alone.
  - Mix the order of questions / options [off].
  - **Show the right answers** for the platform-marked questions: after hand-in / after the due date / when the
    teacher returns the work / never [when returned].
- **Answers are saved as the student types** ("Saved 10:42" in words), so a lost connection loses nothing.
- **The right answers never reach the student's browser** before the chosen moment. This is checked by a test.

### 4. Groups (8d)
Recommended:
- In the assignment's settings, **"Hand in as groups"** and choose the class's groups (from 7b, e.g. Team 1-3).
- A student can be in only one of the chosen groups; the screen refuses overlaps. Students in none of them are listed
  ("3 students are in no group") and hand in alone.
- **One member hands in for the group**:
  - Every member sees the same work and can edit it until it is handed in.
  - Each change is signed ("Sally changed question 2, 10:42"), so the teacher sees who did what.
  - One "Hand in" for the group. No "every member must confirm": it blocks groups, as the research above shows.
- **The group mark** goes to every member.
- The teacher can **change one member's mark** (shown as "Changed for this student") and write feedback to that
  member only, next to the group's feedback.
- A student who leaves the group or the class after hand-in keeps the group's work and mark.
- More time for a group = more time for each of its members.

### 5. Rubrics (8c)
Recommended:
- A rubric is a table: **criteria** (rows, up to 20) x **levels** (columns, up to 10). Each level has a short name,
  a description and points (points optional: a rubric can be words only for formative work).
- It is attached to **the whole assignment** and / or **to each question**. With points, the question's or the
  assignment's mark is the sum of the levels chosen. The teacher can still adjust it, and the change is shown.
- The **student sees the rubric** before handing in [on], so they know what is expected.
- **"My rubrics"**: every rubric the teacher makes is kept there; "reuse" makes a copy, and editing the copy never
  changes the original. School-wide shared rubrics come later.
- Marking with a rubric: click a level in each row (keyboard: arrows and Enter); the total updates; a comment per row
  is optional.

### 6. Marking, feedback and Return (8c)
Recommended:
- **Marking page**:
  - The student's (or group's) work on one side, marks / rubric / feedback on the other side (stacked on a phone).
  - "Next student" and "Previous".
  - A filter "Not marked / Late / Missing".
- Platform-marked questions arrive already marked. The teacher can change the points of one answer, or "accept this
  answer for everyone", which re-marks all hand-ins.
- **Feedback**: a document (text, maths, pictures, a file, e.g. the corrected PDF) for the whole work and one per
  question.
- **Return**: one by one, or "Return all marked". The student sees marks and feedback only once returned (question 2).
- **"Not yet, try again"** sends the work back for a new attempt, even after the due date.
- Marks can be points, or "Done / Not yet" (useful for formative work), or no mark.
- Who marks: as in the 7c grid, an editor of the course who teaches the class, or a school admin.
- Co-teachers and coordinators: read only (question 3).

### 7. Marks book and overall grade (8d)
Recommended:
- Per class: students x assignments. Each cell shows the mark, "Late", "Missing", "Excused" and "Not marked" as icon
  and word.
- Filters by group and by **formative / summative**.
- **Overall grade per course** = summative points earned / summative points possible, as a %.
  - Excused items are left out.
  - Missing work counts as 0 only once the due date has passed and the teacher has chosen "count missing as 0"
    [off: missing is shown, not counted].
  - Formative work is never counted.
  - Weights by category ("tests 60 %, homework 40 %") come later (question 5).
- **CSV download** (names and marks only), opens in Excel.

### 8. What the student sees
- **On the course page**: each assignment with:
  - its due date;
  - formative / summative;
  - its status as icon + word: Not started / Started / Handed in / Late / Returned / Missing / Excused;
  - the mark once returned.
- **"To do" on My courses**: what is due in the next 14 days and what is late, oldest first.
- **The answer page**:
  - Instructions at the top.
  - Question 1 with its answer box, question 2 …
  - A side list "Questions: 1 ✓ 2 ✓ 3 —" to jump between questions.
  - "Saved" in words.
  - "Hand in", with a check of unanswered questions.
  - A phone-friendly layout.
- **The returned work**: their answers, the marks per question, the rubric with the chosen levels, and the feedback.

### 9. 7c rules and conditions
- An assignment counts as "done" when handed in.
- Its Rules can instead ask for "marked at least X %" or "passed" (a pass mark).
- Conditions can use passed / not passed / score at least / at most, exactly like lessons.
- Nothing new to learn in the Rules window.

### 10. Tracking (written in TRACKING-SPEC before code)
- The platform sends:
  - `attempted`;
  - one `answered` per platform-marked question, with success and score;
  - a hand-in statement (verb chosen in TRACKING-SPEC);
  - `scored` with the mark when the work is returned;
  - `passed` / `failed` when there is a pass mark.
- Ids follow 7b: `<home>/xapi/activities/tcourse/<course>/item/<item>` and `…/question/<question>`. The context says
  formative or summative. The actor is the student's random tracking id.
- **What students write, their files, rubric comments and feedback are NOT sent to the LRS.** Minors' own words stay in
  our database. Option ids, numbers and scores are sent.
- A changed mark is a new statement; the LRS keeps the history.

## 4. Data model: one migration per step (offline SQL shown to you before each)
- **8a**: none expected (documents stay JSON in the existing columns). If the HTML block needs its own stored file on
  the content domain, it is a small table `doc_embeds`.
- **8b**:
  - `assignment_questions`: item, position, kind, text, options, accepted answers (never sent early), points, allow
    files.
  - `assignment_attempts`: item, student or group, number, started, ends, handed in, late, state.
  - `assignment_answers`: attempt, question, answer (JSON), files, auto points, edited by / at.
  - Settings in the item's payload.
- **8c**:
  - `rubrics`: owner, title, criteria and levels as JSON.
  - `item_rubrics`: item or question → a copy of the rubric.
  - `assignment_marks`: attempt, per-question points, rubric levels, feedback (JSON), marked by / at, returned at.
- **8d**:
  - `assignment_groups`: item → chosen class groups, with the members frozen at hand-in.
  - `member_marks`: a changed mark and feedback for one member.
  - `item_extensions`: item, student, due, until.
- Every row carries the school; the database refuses rows that mix two schools.
- Students' files go under `schools/<school>/tcourses/<course>/handins/...`.

## 5. Screens (best UX, in short)
```
Builder > Add > Assignment
┌ Assignment: Forces worksheet ─────────────── [Practice (not counted) ○ / Counted ●] ┐
│ Instructions  [document editor: B I U • ∑ maths ▶ video 📎 file ⟨/⟩ HTML ⓘ callout] │
│ Questions                                                       Total: 20 points     │
│  1 Written answer  "Explain Newton's 2nd law…"        5 pts  Rubric: Explanation ✎  │
│  2 Number          "a = ? m/s²"   9.8 ± 0.1           2 pts                          │
│  + Add a question ▾        Copy questions from…                                      │
│ Settings: Due 12 Jan 08:00 · Late work: accepted, labelled Late ▾ · Attempts 1 ·     │
│           Students can attach files ○ · Hand in as groups ○ · Time limit: none       │
└──────────────────────────────────────────────────────────────────────────────────────┘
Student answer page                          Marking page
┌ Questions 1 ✓ 2 — 3 ─  Saved 10:42 ┐       ┌ Sally's work ──────┬ Mark ────────────────┐
│ Q1 Explain… (5 pts)               │       │ Q1 answer…         │ Rubric: ○ ○ ● ○  4/5 │
│ [answer box with ∑ maths, 📎]     │       │ Q2 9.81 ✓ auto     │ Feedback [editor]    │
│ Q2 a = [____] m/s²                │       │                    │ ◀ Prev  Next ▶       │
│                        [Hand in]  │       │                    │ [Return]             │
└───────────────────────────────────┘       └────────────────────┴──────────────────────┘
```
- Everything works with the keyboard. Dialogs keep focus. Icon + word, never colour alone. Phone width:
  - the answer page is one column;
  - the marking page puts the mark panel below the work;
  - wide tables (marks book) scroll sideways, as the owner saw in 7b.
- Strings EN / FR. Arabic screens fall back to English as before; documents can be Arabic and show right to left.

## 6. Tests
- **Backend**:
  - Who can see / answer / hand in / mark / return / read: author, co-editor, other teacher, coordinator, admin,
    student of the class, of another class, of another group, parent, another school.
  - Each question type and its marking.
  - Attempts.
  - Time limit on the server.
  - **Right answers absent from every student response before allowed.**
  - Due date: late, refused, automatic hand-in, more time.
  - Group hand-in: one hand-in, signed edits, overlap refused, group mark copied, a member's change kept when the
    group mark changes.
  - Rubric sums and copies.
  - Marks hidden until returned.
  - Re-marking.
  - Formative excluded from the overall grade.
  - CSV content.
  - Document JSON validation: maths LaTeX allow-list, video hosts allow-list, HTML block only from teachers and only
    in the sealed frame.
  - School separation; route walker.
- **Frontend**: the editor (maths, video, files, HTML block), the assignment editor, answer page (keyboard only too),
  marking with rubric, To do, To mark, marks book; EN / FR; vitest, tsc, eslint.
- A dev test list per step, as before.

## 7. Privacy and safety
- Students' written work, files and feedback stay in our database (not the LRS). Only the people who teach them and
  the school admin open them. The CSV holds names and marks only.
- On the hand-in page, students are told not to upload photos of people or personal documents.
- Files are checked by name AND content, never run, and served from the content domain only.
- HTML blocks and video embeds run in sealed frames, never inside the app. Video uses privacy modes; the teacher is
  told the outside site sees the visit.
- The right answers stay on the server until allowed; time limits and due dates are checked on the server.

## 8. Not in group 8
- Live quizzes with teams and the card quiz (phase 4).
- LearnStick questions and a shared school question bank (library group; needs a LearnStick API task).
- Matching / ordering / gaps / maths answers marked automatically.
- Peer marking, anonymous marking, plagiarism checks.
- Weighted categories (question 5).
- Parents' view of marks (reports group).
- Report cards across courses.
- Sending marks to Google Classroom / Teams / LTI (phase 5).
- E-mail or phone reminders (notifications group).

## 9. Questions only you can answer
1. How long do we keep the work students hand in? Recommended: as long as the course exists. The school admin can
   delete a course's hand-ins at the end of the year.
2. Can a student see a mark before the teacher presses "Return"? Recommended: no (platform-marked questions included,
   unless the teacher chose "show after hand-in").
3. Do coordinators see the students' work, or only the marks? Recommended: both, read only (the brief: "see class and
   grade results").
4. HTML blocks: on for every school by default, with a switch for the school admin to turn them off? Recommended:
   yes, on.
5. Overall grade: a simple % of summative points now, and weighted categories later? Recommended: yes.
