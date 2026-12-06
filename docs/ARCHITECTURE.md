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

## School branding (plan, built in group 3)
- Stored with the school: display name, logo (PNG or sanitized SVG), favicon, optional sign-in image, one brand colour.
- Files: PNG limited by size and pixel dimensions; SVG passed through an allowlist sanitizer (no scripts, no event
  attributes, no external references); kept in object storage and served with safe content types.
- Colour: from the brand colour we compute the accent tokens for Paper and Slate (base, hover, text-on-accent, soft
  background). Each pair is checked against WCAG 2.2 AA; we adjust the shade, or refuse the colour with a clear message.
  Only accent tokens change. Layout, spacing and the two themes stay ours.
- School admin edits branding on a settings page with a live preview, saved only on confirmation.
- Applied on the sign-in page and the app shell of that school; emails use the school name and logo.

## School address (plan, built at going live)
- Default: <school>.<platform-domain>, one wildcard certificate, set by the owner.
- Optional own domain (for example learn.school.example): the school adds a CNAME; the owner registers the domain to
  the school; HTTPS certificates are issued automatically on demand (Let's Encrypt), ONLY for registered domains.
- Tenant resolution: from the Host header against a table of registered hosts. An unknown host is refused (no default
  tenant, no certificate issued).
- Cookies are per domain (no shared parent-domain cookie), so a school domain never receives another school's session.
- Protected content always stays on the separate content domain, whatever the school address is.
- Phase 5 (LTI, OIDC, Classroom, Teams): redirect URIs and LTI launch URLs are registered per school domain.

## Main data (sketch)
| Area | Records |
| --- | --- |
| Person | user (platform level owner / user), memberships (school role per school, several allowed; school empty until group 3), parent link (parent = has linked children) |
| School | school, member (role), class, enrolment, parent link |
| Catalogue | content node (subject/year/chapter/part), grant (school, node, dates, seats) |
| Content | library item (kind, tags, rights), activity (JSON blocks), version, package (scorm/cmi5/h5p) |
| Teaching | course, unit, assignment (dates, conditions, attempts), live session, card set |
| Tracking | statements (in LRS), progress summary per student and activity |
| Integrations | LTI platform registration and deployment, Google/Microsoft link per school |

## Package upload (phase 2)
- Accepts a zip with cmi5.xml at the root, alone or inside a dual cmi5 + SCORM 1.2 package. Validated before storing.
- The cmi5 part is what is launched and tracked. The SCORM files (imsmanifest.xml and its resources) are stored
  untouched, and the package record carries a flag "has_scorm" (and the SCORM version read from the manifest), so SCORM
  can be switched on later without a re-upload.
- A package with no cmi5.xml (SCORM-only) is refused for now with a clear message ("SCORM-only packages are not
  supported yet; ask the publisher for a cmi5 or dual package"). SCORM runtime (scorm-again) is not adopted yet.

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
