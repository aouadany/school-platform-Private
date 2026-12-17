# Teacher course builder: how other LMSs do it (findings for group 7)

Asked by the owner on 2026-12-17: the teacher builds his own course with modules, documents, resources and links, with
conditions to open and close, show and hide, draft and publish, and rules based on completed / passed / failed.
This is NOT in group 6 (tracking). It is in the brief: "Courses: units, lessons, activities in order, completion
tracking", "Builder ... conditions between pages", "Advanced assignments: open/due dates, prerequisites ('after X',
'score >= 70%'), per-student or per-group release". It belongs to GROUP 7 (assignments on our own activity model).
Group 6 gives it what its conditions need: completed / passed / failed / score per student, from real tracking.

Sources: official documentation of Moodle, Brightspace (D2L) and Blackboard Ultra; Canvas, Brightspace screens and
Schoology from university and school-district help guides (Canvas's own guide pages no longer open). Read 2026-12-17.

## 1. What each LMS does (short)
| | Containers | States | Completion of an item | Conditions to open | How conditions combine | Locked item for the student |
|---|---|---|---|---|---|---|
| Moodle | Course > sections (> subsections) > activities and resources | shown, hidden, "available but not on the course page" | manual "mark as done", or automatic: viewed, got a grade, passing grade, submitted, per type (quiz passed, lesson finished) | date, grade (min/max), another activity complete / passed / failed, group, profile field | ALL or ANY, can be negated, nested sets to any depth | per condition: shown greyed "Not available unless..." or fully hidden |
| Canvas | Course > modules (one level) > items | published / unpublished; module "locked until" a date | viewed, mark as done, contribute, submitted, score at least X; module: complete all or complete one, optional "in order" | module B needs module A completed; score ranges send students to different next items (MasteryPaths) | AND only | padlock with the prerequisite shown |
| Brightspace | Content > modules (nested) > topics | visible / hidden; start and end dates | automatic (viewed, submitted) or manual | very many: visited / not visited, completed / not, score with operators, submitted, group, role, days enrolled, badge | ALL or ANY (one flat list) | hidden until met |
| Blackboard Ultra | folders and learning modules > items | visible, hidden, or "release conditions" | opened, submitted, scored at least X | members or groups, date, activity | AND inside a rule, OR between rules | shown locked with the reason, or hidden |
| Google Classroom | topics > posts | draft, scheduled, posted | turned in, graded | none | - | - |
| Schoology | nested folders > materials | published / unpublished | must view, submit, post, score at least X | order in the folder (in sequence or any order) | stacked rules | locked; the teacher can "excuse" a student |

## 2. Recommended first version for us (to plan in group 7, not decided)
- **Containers:** Course > Sections > Items (one level of sections first; the data allows a sub-level later).
- **Item types:** document or file, web link, page (text written in the builder, sanitized), packaged lesson (cmi5 now;
  SCORM / H5P later), quiz, assignment. An item POINTS at its resource, so a resource from the library can be reused.
- **States for sections and items:** draft (only staff see it; the default for anything new), published, hidden (taken
  down, the students' results are kept). Opening and closing are DATES on a published item (available from / until),
  not extra states.
- **Completion rule, one per item:** none, viewed, marked done by the student, submitted, completed (cmi5), passed (cmi5,
  or quiz score at or above the pass mark), score at least X %. "Failed" is a result we record, and a condition can use
  it ("if failed, open the revision sheet").
- **Conditions to open an item or a section:** a date window; another item completed / passed / failed / score at least
  or at most X; "the previous item is done" (a "do in order" switch on the section); a section completed; a group of the
  class.
- **Combining:** one list per item or section with ALL or ANY. Stored as a small tree so nested AND / OR can come later
  without changing the database; the editor shows one level first. A section's conditions apply to everything inside.
- **What the student sees:** by default the item shows LOCKED with the reason in words ("Opens after you complete
  Lesson 2"); one switch per item hides it completely instead. Icon and text, never colour alone.
- **What the teacher sees:** a grid students x items with the state (icon + text), "why is this locked for Sam?", and a
  per-student override: mark complete, or excuse.

## 3. Mistakes the others made (we design them out from the start)
1. Never store "unlocked" as a fact: compute it from the results each time (Canvas progress gets stuck).
2. Warn, or refuse, when deleting an item that another item's condition uses (Blackboard breaks silently).
3. Scores: "at least" includes the number; show every rule in plain words (Moodle's exclusive maximum surprises people).
4. Changing a completion rule after students have results: recompute from the recorded data and keep the teacher's
   overrides (Moodle wipes them).
5. A grade the teacher has not released must not silently block a student: show "waiting for the teacher's marking"
   (Canvas trap).
6. New items start as draft (Brightspace starts them visible and teachers publish by accident).

## 4. Later (not in the first version)
Nested AND / OR sets, "not completed" conditions, score-range branching with several paths, "complete one of" sections,
course certificates and badges, days-since-joining rules, per-student date changes, discussion rules.

## 5. What it changes in group 6
Nothing to change: group 6 stores per student and per lesson completed / passed / failed / best score with dates, which
is exactly what these conditions read. Group 7 will add progress for the teacher's own items (viewed, marked done,
submitted), sent as xAPI statements with the same ID rules (TRACKING-SPEC), so one rule engine reads both.
