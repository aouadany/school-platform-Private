# Tracking spec — xAPI 1.0.3 launched with cmi5

Applies to every activity type (packages from content developers AND activities built in the platform).

## IDs (never change a published ID; only add new ones)
- AU (course/lesson):   urn:<subject>-<grade>:<series>:<lang>:<chapter>:course:au1
                        e.g. urn:g11-physics:s2s:en:ch13:course:au1
- Section:              <au id>:section:s01
- Question / check:     <au id>:q:s03-2
- Audio / video:        <au id>:audio:<file-name>
- Language-independent grouping (for reports across EN/FR/AR): urn:g11-physics:s2s:ch13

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
