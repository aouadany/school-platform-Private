# Group 7 plan: the teacher's course builder, groups, and assigning to classes, groups or students

Status (2026-12-18): APPROVED, all decisions and the 3 questions of section 8 as recommended (DECISIONS 2026-12-18).
Asked by the owner on 2026-12-18: "course builder first", and design how to make groups, assign to a group, and assign to
specific students. Builds on: classes and rosters (group 4), "Our content" with grants and licences (group 5), tracking
and progress per student (group 6). Research of six LMSs: docs/COURSE-BUILDER-FINDINGS.md (its section 2 is the
starting point here; its section 3, "mistakes the others made", is designed out below).

## 1. Goal
A teacher builds their own course in the app: sections, and in each section pages they write, files, links and lessons
from "Our content". They keep it as a draft until it is ready, then give it to a whole class, to groups of a class, or
to chosen students, with dates. Items can open only when conditions are met ("after Lesson 2 is completed", "if you
failed the test, this revision sheet opens"). Students see the course on My courses; the teacher sees who has done what.
Phase 3 gate of the brief: "teachers build and assign their own activities" (the quiz and homework parts come later,
section 7).

## 2. Decisions I need from you (my recommendation first)
1. **How big is group 7? Recommended: three steps, you review after each.**
   - **7a Builder.** A teacher creates a course: sections and items (page, file, link, lesson from Our content);
     draft / published / hidden; reorder by drag and drop AND by keyboard; "See it as a student"; "Make a copy".
   - **7b Groups and giving the course.** Groups inside a class; give a course to a class, groups and / or chosen
     students, with dates; the course on the student's My courses; the student's course page; "viewed" and "mark as
     done" recorded.
   - **7c Rules.** Completion rule per item, conditions to open an item or a section, locked-with-reason for the
     student, the teacher's grid (students x items) with "why is this locked for Sam?", and the teacher's overrides
     (mark complete, excuse).
   - Alternative: one big step (slower to review, harder to test).
2. **Who owns a course?** Recommended: a course belongs to the SCHOOL and is made by a teacher (its author). The author
   can add co-editors (teachers of the same school). The school admin can see and edit every course of the school (so a
   course is not lost when a teacher leaves). Coordinators: read only, for the teachers they coordinate (the brief:
   "reviews teachers' activities"). Students and parents never see a draft.
   Alternative: courses belong to the teacher personally and leave with them.
3. **Item types in 7a.** Recommended four:
   - **Page**: text the teacher writes (headings, paragraphs, lists, bold / italic, links, images, a table). Stored as
     structured JSON, never as HTML, and shown by our own code (CLAUDE.md rule 9: no innerHTML). Each page has a
     language (EN / FR / AR) so an Arabic page shows right-to-left.
   - **File**: PDF, image, Word / PowerPoint / Excel, audio, video; up to 50 MB each. PDF, images, audio and video open
     in the protected viewer (content domain, short signed links, 5c); office files are downloaded. Files never run.
   - **Link**: an outside web page (https only), opens in a new tab with a note "this page is outside the platform".
   - **Lesson from Our content**: an activity of a course the school has a grant for. It plays with the 6a/6b launch and
     tracking. The student still needs a licence (5d): the builder warns "12 of 25 students have no licence for
     Capacitors"; giving the course does NOT give licences (seats are the school admin's).
   - Later (section 7): quiz, homework to hand in, H5P blocks, the teacher's own cmi5 upload, LearnStick questions.
4. **The page editor.** Recommended: an open-source editor that saves JSON (candidates: TipTap core, MIT, on
   ProseMirror, MIT; or Lexical, MIT). I check licence, maintenance, keyboard use, RTL and screen-reader support of both
   at the start of 7a and record the choice in DECISIONS (rule 11). Drag and drop for reordering: dnd-kit (MIT), which
   also moves items with the keyboard; plus "Move up / Move down" buttons.
5. **States.** Recommended (findings, mistake 6): course, section and item are each **draft** (only staff see it; the
   default for anything new), **published**, or **hidden** (taken down; students' results are kept). Opening and closing
   are DATES on a published item or section ("available from / until"), not extra states. Changes to a published
   course reach students at once (no course versions in group 7); a new item stays a draft until published.
   Deleting an item that students have opened: refused, "Hide it instead" (results are kept); deleting an item that a
   condition uses: refused with the list of conditions (findings, mistake 2).
6. **Groups: inside a class.** Recommended:
   - A group belongs to ONE class ("7A Maths: Group A", "Advanced", "Team red"). Made by the class's teachers and the
     school admin. A student can be in several groups of the class, or in none.
   - How to make them: (a) tick students, (b) "Split the class at random into N groups", (c) "Copy the groups of another
     class I teach" (names only, then fill). Rename, add / remove students, archive (never deleted: past results keep
     their meaning).
   - A student who leaves the class leaves its groups automatically; a student who joins is in no group until added.
   - **Students do not see group names** (recommended for minors: "Remedial" labels hurt); the teacher can switch a
     group to "visible to its members" (useful for team names in live quizzes, group 4 of the brief).
   - Groups across several classes (for example an option subject taken by 7A and 7B students): make a class for it,
     as today. Alternative: school-wide groups (more power, more confusion about who manages them).
7. **Giving a course ("assigning").** Recommended:
   - A course is given to a CLASS, then to one or more of: the **whole class**, **groups** of that class, **chosen
     students** of that class. Several targets add up (Group A + Sam).
   - The whole class and groups are **live**: a student who joins the class or the group later gets the course; one who
     leaves loses access (their results are kept and still shown to the teacher). Chosen students are a fixed list.
   - Dates per assignment: "available from" and "until" (after "until" the student can still open it read-only, or
     not at all: a switch, read-only by default).
   - The same course can be given to several classes (7A and 7B); the teacher sees each class separately. A student's
     progress belongs to the student and the item, so it is the same whatever class or group they got it through
     (same rule as group 6).
   - Who can assign: the course's author and co-editors, to the classes they teach; the school admin, to any class.
8. **Release inside a course to groups or students (7c).** Recommended: a condition "only for group(s) ..." or "only for
   these students" on a section or an item. Example: one course for 7A, the "Extra practice" section only for the
   Advanced group, the "Revision" item only for Sam and Lina. The student who is not concerned does not see it at all.
9. **Completion rule per item (7c).** Recommended: none / viewed / marked done by the student / completed (lesson) /
   passed (lesson) / score at least X % (lesson with a score). Default: page, file, link = viewed; lesson = what its
   cmi5 moveOn says. A section is complete when all its items with a rule are complete. "Failed" is recorded, and a
   condition can use it.
10. **Conditions to open (7c).** Recommended: a date window; another item completed / passed / failed / score at least
    or at most X (at least includes X: "70 % or more"); "do this section in order"; a section completed; group /
    student (decision 8). One list per item or section with **ALL** or **ANY**; stored as a small tree so nested AND /
    OR can come later without changing the database. **Never stored as "unlocked"**: computed from the results each
    time (findings, mistake 1). A section's conditions apply to everything in it.
11. **What the student sees (7c).** Recommended: a locked item shows a padlock icon + the reason in words ("Opens after
    you complete Lesson 2", "Opens on 12 January"); a switch per item hides it completely instead. Never colour alone.
12. **What the teacher sees (7c).** Recommended: per class, a grid students x items (status icon + word), filters by
    group; click a cell: "why is this locked for Sam?" in plain words; overrides per student: **mark complete** and
    **excuse** (the item no longer counts for that student). Overrides are kept when a rule changes; results are
    recomputed from the recorded data (findings, mistake 4).
13. **Tracking of the teacher's items.** Recommended: "viewed" and "marked done" become xAPI statements made by the
    platform (actor = the student's random tracking id, as in group 6; activity ids of the platform form
    `<home>/xapi/activities/tcourse/<course>/item/<item>`), stored in the LRS AND in a progress table, so one rule
    engine reads lessons and items alike. Documented in TRACKING-SPEC before code.

## 3. Data model: migration 0009 (offline SQL shown to you before applying)
- `teaching_courses`: school, title, description, language, state, author, created / updated.
- `teaching_course_editors`: course, teacher (a teacher of the same school).
- `teaching_sections`: course, position, title, state, available_from / until, in_order, conditions (JSON tree).
- `teaching_items`: section, position, kind (page / file / link / lesson), title, state, available_from / until,
  completion_rule, conditions (JSON tree), hide_when_locked, payload (JSON: page blocks / file key / URL / content AU).
- `class_groups`: class, school, name, visible_to_members, archived_at, created_by.
- `class_group_members`: group, student (tied to the student's place in the class: leaving the class removes it).
- `course_assignments`: course, class, target (class / group / student), group or student, available_from / until,
  after_until (read-only / closed), created_by.
- `item_progress`: student, item, viewed_at, done_at, (7c) override (complete / excused), override_by, override_at.
- Every row carries the school, and the database refuses a row that mixes two schools (same pattern as classes,
  group 4). Files go to object storage under the school's folder; nothing is shared between schools.

## 4. Screens
- **7a** Teacher nav "My courses (teaching)" > list (draft / published, classes it is given to) > **Course builder**:
  sections and items, add item, drag or Move up / down, publish / hide, "See it as a student", "Make a copy". Page
  editor with the language switch. School admin: "Courses of the school".
- **7b** Class page: **Groups** tab (create, tick students, split at random, copy from a class, archive). Course page:
  **Give to** dialog (class / groups / students, dates), with the licence warning. Student **My courses**: teacher
  courses next to licensed ones; the student's course page (sections, items, status, Mark as done).
- **7c** Item / section **Rules** panel (completion rule, conditions in plain words: "Opens when ALL of: ..."). Student:
  padlock + reason. Teacher: class grid students x items, "why locked", overrides.
- All strings EN / FR (Arabic falls back to English, as before; the page CONTENT can be Arabic and is shown RTL).
  Keyboard for everything, including reordering; focus handling in dialogs; phone width; both themes.

## 5. Tests
- Backend: who can see / edit / assign (author, co-editor, other teacher, school admin, coordinator, student, parent,
  another school); states; dates; groups follow the class roster; live vs fixed targets; a student in two targets gets
  the course once; condition engine (every condition, ALL / ANY, at least includes X, date edges, time zones); delete
  protection; overrides kept after a rule change; page JSON validated (no HTML, no script, links https / mailto only);
  file types and sizes; school separation everywhere; route walker.
- Frontend: builder (add, reorder by keyboard, publish), groups tab, Give-to dialog, student course page, locked reason,
  grid; EN / FR; vitest, tsc, eslint.
- A dev test list per step, as before.

## 6. Privacy and safety
- Groups are invisible to students unless the teacher switches them on (decision 6).
- Files: the teacher is told, at upload, not to put students' personal data in course files. No file is ever run; office
  files are downloaded, not opened in the app.
- Pages: our own renderer, no HTML; outside links open in a new tab, never inside the app.
- Each school's courses, groups and files stay in that school.

## 7. Not in group 7
Quizzes and homework to hand in (submissions, attempts, late rules, marking) = **group 8 (assignments)**, which will reuse
the "Give to" of 7b and the conditions of 7c. Also later: library shelves and reusing resources across courses, H5P
blocks, the teacher's own cmi5 upload, LearnStick questions, nested AND / OR in the editor, per-student date changes,
certificates and badges, parents' view of assignments (reports group), course versions, coordinator approval workflow.

## 8. Questions only you can answer
1. Should a teacher be able to give a course to a class they do NOT teach? (Recommended: no; the school admin can.)
2. Should co-teachers of a class automatically become co-editors of courses given to it? (Recommended: no, they can SEE
   the course and the grid; editing needs the author to add them.)
3. After "until": read-only (recommended) or closed?
