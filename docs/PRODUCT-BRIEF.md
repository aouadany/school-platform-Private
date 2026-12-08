# Product brief — School Learning Platform

Full illustrated plan (owner's doc): https://claude.ai/artifact/YSbSb4yRh5rcgM7uVzqhsd

## Purpose
A learning platform for one school first, then other schools as separate tenants. Each school owns its
classes, people, content and data. The owner is also the publisher of ready-made content.

## Roles
| Role | Main jobs |
| --- | --- |
| Owner / publisher | Publishes content packs, grants them to schools, platform settings |
| School admin | Classes, people, imports, licences, settings, integrations |
| Coordinator | Reviews teachers' activities, sees class and grade results |
| Teacher | Builds activities, assigns them, runs live and card quizzes, follows students |
| Student | Does activities, sees progress, plays live sessions and games |
| Parent | Sees their child's assignments, progress and reports (read only) |

## Features
- Courses: units, lessons, activities in order, completion tracking.
- Publisher catalogue: content tree Subject > Year > Chapter > Part > Activity; any node can be granted
  to a school with dates and seats. Schools get access, not copies; updates reach every school;
  teachers may make an editable copy if the publisher allows; access ends with the grant.
- Library: platform / school / personal shelves of media, questions (incl. LearnStick's bank),
  interactive blocks (H5P-style), templates, games; tagged by grade, subject, chapter, objective.
- Builder: drag and drop blocks onto pages, conditions between pages, preview, publish. Stored as JSON
  blocks. Tracking automatic per block.
- Activity types: HTML lesson, cmi5/xAPI package, SCORM package, H5P set, quiz, live quiz, card quiz,
  serious game.
- Advanced assignments: open/due dates, schedules, prerequisites ("after X", "score >= 70%"),
  per-student or per-group release, attempts, late rules.
- Live sessions: join code, timed questions, leaderboard, team mode.
- Card quiz: printed cards (own marker design), teacher scans with phone camera; MCQ up to 4 options and
  true/false; images never stored.
- Tracking and reports: xAPI to one LRS; dashboards per student, class, objective, activity; parent view.
- Import/export: cmi5 first (dual cmi5 + SCORM 1.2 packages accepted); later SCORM 1.2/2004 playback and SCORM-only
  import, H5P, IMS Common Cartridge, plain HTML. Protected publisher
  content leaves only as an LTI link.
- Integrations: LTI 1.3 Advantage (Deep Linking, grade passback, rosters), Google Classroom, Microsoft Teams.
- Languages: EN / FR / AR (RTL). Themes Paper (light) / Slate (dark).

## Phases (each ends with a gate the school can see)
1. Core — accounts, schools, roles with parents, classes, imports, design. Gate: everyone can sign in.
2. Content and tracking — activity types, HTML and cmi5 lessons, LRS, protection. cmi5 is the format played and
   tracked first. A dual package (cmi5 + SCORM 1.2) is accepted: its cmi5 part is validated and used, the SCORM files
   are kept untouched and the package is marked "also has SCORM". SCORM playback and SCORM-only import are postponed
   to a later stage; a package without cmi5.xml is refused for now with a clear message.
   Gate: a class follows a course and every action is tracked.
3. Library and builder — library, builder, H5P blocks, LearnStick questions, conditional assignments.
   Gate: teachers build and assign their own activities.
4. Live and games — live quiz with teams, card quiz, serious games. Gate: a full class plays live.
5. Open up — LTI 1.3 + Deep Linking, Google Classroom, Teams, exports. Gate: content works inside other platforms.

## Mobile (plan only, recorded 2026-12-08; nothing built yet)
One app for all roles: the person signs in, sees the screens of their role, and the school's branding shows inside.
- **Step 1: installable web app (PWA).** Manifest, icons, full-screen, works at phone width. Same code as the website.
- **Step 2: the same code wrapped for the App Store and Google Play** (for example with Capacitor), when we need push notifications, the camera or a store presence.
- **Student:** My classes, assignments and due dates, open a course, own progress, join a class, notifications.
- **Teacher:** My classes, approve join requests, class progress at a glance, reset a student's password, notifications.
- **School admin (limited):** search people, reset passwords, turn accounts off and on, approve join requests, a few school numbers. NOT in the app: branding, import, roles, school settings (website only).
- **Parent:** later (child progress).
- **To decide later:** student session rule (one web session plus one app session), secure token storage on the phone, store accounts, timing (after phase 2; the camera comes with phase 4).
