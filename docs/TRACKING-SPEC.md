# Tracking spec — xAPI 1.0.3 launched with cmi5

Applies to every activity type (packages from content developers AND activities built in the platform).

## IDs (never change a published ID; only add new ones)
- AU (course/lesson):   urn:<subject>-<grade>:<series>:<lang>:<chapter>:course:au1
                        e.g. urn:g11-physics:s2s:en:ch13:course:au1
- Section:              <au id>:section:s01
- Question / check:     <au id>:q:s03-2
- Audio / video:        <au id>:audio:<file-name>
- Language-independent grouping (for reports across EN/FR/AR): urn:g11-physics:s2s:ch13

## What the platform gives the lesson (6c, cmi5 Quartz, checked with the ADL test suite)
- The `activityId` launch parameter is the PLATFORM's id for the AU (made from the platform's course row and the AU id
  above; it never changes for a course). Every cmi5 defined statement (initialized, completed, passed, failed,
  terminated) MUST use it as the object id, and the State API calls use it. Using the AU id above as the object of a
  defined statement is refused.
- The AU id above (the "publisher id") is in `contextTemplate.contextActivities.grouping` (with the course id). Copy the
  context template into every statement. Section, question and media ids may stay under the AU id above.
- The platform says "satisfied" for blocks and the course with its own ids; the lesson never sends satisfied.

## Statement shape the platform enforces (a broken rule refuses the WHOLE request, 403)
- Every statement: an `id` (UUID), a `timestamp` in UTC (ending in Z), the session id extension from the context
  template (allowed statements too), and a raw score only with its min and max.
- Read the learner preferences (Agent Profile `cmi5LearnerPreferences`, a 404 is fine) BEFORE sending initialized.
- completed: `result.completion: true`, no success, no score. passed / failed: `result.success` (true / false), a score
  is optional; with a masteryScore, a scaled score must agree with it and the masteryscore extension must be sent.
- The moveOn category (`.../categories/moveon`) goes on EXACTLY the statements with result.success or result.completion
  (completed, passed AND failed), and on no other statement.
- One of passed / failed per session; completed once per registration; nothing after terminated (the platform still
  accepts section / media records for 60 seconds after terminated, see DECISIONS 6a FIX 3).
- The AU's own query string (index.html?mode=a) is kept; it must not use endpoint, fetch, actor, registration, activityId.

## Statements
| When | Verb | Object | Result |
| --- | --- | --- | --- |
| Launch | initialized (cmi5 defined) | AU | — |
| New section reached | progressed (http://adlnet.gov/expapi/verbs/progressed) | AU | extensions.progress = % sections visited |
| Leaving a section | experienced | section ID | duration (ISO 8601) |
| Each check/question | answered | question ID with definition (type, choices, correctResponsesPattern) | response, success, duration |
| Audio/video | played / completed (media profile) or experienced | media ID | % listened |
| Narration choice | interacted | setting | response = instructor / duo |
| Lesson done | completed (cmi5 defined, once per registration) | AU | — |
| Graded activity | passed / failed (cmi5) | AU | score.scaled vs masteryScore |
| Close | terminated (cmi5 defined) | AU | duration |

## Rules
- Lessons: completion only, NO score. Scores only for graded activities.
- Respect launchMode: Browse/Review send no completed/passed/failed.
- context.registration from launch; context.language = en/fr/ar; contextActivities.grouping = chapter + subject-year.
- Batch statements (section change, page close with keepalive), not one request per click.
- SCORM mode (in other LMSs) keeps working; per-question data via cmi.interactions.n.*.
- Test: one full run against a test LRS, export the statement list, and run the ADL cmi5 test suite once.

## The teacher's own items (group 7b, platform statements)
A page, file or link in a teacher's course (docs/GROUP-7-PLAN.md decision 13). The PLATFORM sends these statements (no
cmi5 launch, no registration); a lesson from Our content inside a teacher's course is tracked by cmi5 as above.
- Activity ids: course `<home>/xapi/activities/tcourse/<teaching course id>`, item
  `<home>/xapi/activities/tcourse/<teaching course id>/item/<item id>` (database ids of the platform; never change).
- Actor: the student's random tracking account (same as cmi5 launches): never a name, an email or a database id.
- No titles or content in the statement (the ids are enough; the platform knows the rest).

| When | Verb | Object | Context |
| --- | --- | --- | --- |
| First time the student opens a page / file / link | experienced (http://adlnet.gov/expapi/verbs/experienced) | item | contextActivities.parent = course |
| The student clicks "Mark as done" (once, final in 7b) | completed (http://adlnet.gov/expapi/verbs/completed) | item | contextActivities.parent = course; result.completion = true |

- Only for a student the course is given to, while it is open (after "until" in read-only mode nothing is recorded).
- Staff opening an item (the builder, "See it as a student") records nothing.
- The same facts are kept in `item_progress` (viewed_at, done_at). If the LRS cannot be reached the student is not
  blocked: the progress row keeps the fact, the statement is not sent again.
- 7c: no new statement. Locks, completion rules and the grid are computed from `item_progress` and the lessons' cmi5
  progress. A teacher's override (mark as done, excuse) is kept in `item_progress` only and is NOT sent to the LRS: the
  LRS holds what the student did, never a teacher's decision about it.
