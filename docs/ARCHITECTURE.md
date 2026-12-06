# Architecture (first version — confirm decisions in DECISIONS.md)

## Parts
| Part | Role |
| --- | --- |
| Web app | React/TS screens: admin, teacher, student, parent, builder, live |
| API | Rules, roles, content catalogue, assignments, LTI, integrations, reports |
| Worker | Imports/exports, package validation, PDFs (cards, reports), sync with Google/Microsoft |
| Realtime | Live quiz sessions, leaderboards (WebSockets; Redis for shared state) |
| PostgreSQL | Schools, people, classes, content metadata, assignments, progress summaries |
| Redis | Queues, live session state, rate limits |
| Object storage | Content packages and media (S3-compatible) |
| Content server | Serves packages on a SEPARATE domain, sandboxed frame, short-lived signed links |
| LRS | Stores xAPI statements; the API reads it for reports |
| LearnStick | Question bank via API (search/draw questions) and as an LTI tool |

## Domains
- app.<domain> — the web app and API.
- content.<domain> — protected content only (different origin from the app).
- lrs.<domain> or internal — the LRS endpoint used by cmi5 launches.

## Main data (sketch)
| Area | Records |
| --- | --- |
| School | school, member (role), class, enrolment, parent link |
| Catalogue | content node (subject/year/chapter/part), grant (school, node, dates, seats) |
| Content | library item (kind, tags, rights), activity (JSON blocks), version, package (scorm/cmi5/h5p) |
| Teaching | course, unit, assignment (dates, conditions, attempts), live session, card set |
| Tracking | statements (in LRS), progress summary per student and activity |
| Integrations | LTI platform registration and deployment, Google/Microsoft link per school |

## cmi5 launch (summary)
1. Student opens an activity; API creates a registration and a one-time auth token.
2. Content opens on content.<domain> with endpoint, fetch, actor, registration, activityId in the URL.
3. Content fetches its token, sends initialized / progress / answered / completed / terminated to the LRS.
4. API reads the LRS to update progress and reports; conditional assignments react to completed/passed.

## Environments
- Laptop: Docker Compose (all parts). Phases 1-3.
- Online dev server (VPS, domain, HTTPS): when starting LTI, Google, Teams, phone camera, live with phones.
- Staging and production later, with LearnStick-style release scripts (backup, check, rehearsal, rollback).

## Open-source candidates (verify licence and maintenance before adopting)
| Need | Candidate | Licence (verify) |
| --- | --- | --- |
| SCORM runtime | scorm-again | MIT |
| LRS | Yet Analytics SQL LRS | Apache 2.0 |
| cmi5 testing | ADL CATAPULT | Apache 2.0 |
| Interactive blocks | H5P content types | MIT core; check each type and server library |
| Page builder | GrapesJS / Editor.js / Tiptap | BSD / Apache / MIT |
| LTI 1.3 | PyLTI1p3 (Python) | MIT |
| Card markers | OpenCV ArUco / AprilTag | Apache 2.0 / BSD |
| Object storage | SeaweedFS or provider storage | Apache 2.0 (avoid MinIO: AGPL) |
| PDFs | WeasyPrint | BSD |
