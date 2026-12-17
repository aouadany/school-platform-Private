# Group 6 plan: tracking (LRS, cmi5 launch, progress)

Status (2026-12-17): APPROVED, all decisions as recommended (DECISIONS 2026-12-17). Building 6a on `work/group-6a-launch`.
Builds on group 5 (merged): courses, versions and AUs (0005), grants, the content server on its own origin with one-time
launch links and 3-hour viewing sessions (5c), seats and licences (0006, 5d). Decisions already recorded and followed
here: xAPI 1.0.3 launched with cmi5 (DECISIONS 2026-12-03); LRS = Yet Analytics SQL LRS, Apache 2.0, with three checks
open (2026-12-06); group 6 = LRS + cmi5 launch + progress, assignments are group 7 (2026-12-09); progress belongs to the
student + course, never to the class or the licence, and history is never deleted with a licence (2026-12-16, 5d rule 5).
Spec and IDs: docs/TRACKING-SPEC.md, the xapi-cmi5 skill, docs/CONTENT-PACKAGE-FINDINGS.md.

## 1. Goal
A person with the right to use a course opens it from the app and everything the lesson reports is stored in the LRS:
started, sections, answers, completed / passed / failed, time, and the resume point (State API). The platform knows each
student's progress at once (not started, in progress, completed, passed, failed) and shows it: to the student on a new
"My courses" page, to the teacher on the class page. Phase 2 gate of the brief: "every action is tracked".

## 2. Decisions I need from you (my recommendation first)
1. **How big is group 6?** Recommended: three steps, you review after each.
   - **6a** the LRS in Docker + our xAPI gateway + the cmi5 launch, proved by a **tracked test launch** for the owner,
     school admins and teachers (the "Preview" stays, untracked). You see the result of your own test.
   - **6b** students: "My courses" (the courses they have a licence for), Open / Continue (resume), their own status.
   - **6c** the teacher's progress table on the class page, the "rebuild progress from the LRS" tool, and the official
     cmi5 test run (CATAPULT) before merging.
2. **LRS = SQL LRS, with a check first.** What I confirmed in its documentation (2026-12-17): Apache 2.0; actively
   maintained (v0.9.12, November 2026); PostgreSQL 14-18; xAPI 1.0.3 and 2.0; the State, Activity Profile and Agent
   Profile APIs; access by a key pair. NOT found: a published pass of the official ADL LRS conformance test. So in 6a I
   run that test suite (ADL, Apache 2.0) against it on the laptop and show you the result; if it fails on something we
   need, I stop and come back with Ralph (Python LRS) as option B. The cmi5 one-time token is NOT the LRS's job (it never
   claimed it): our gateway does it (decision 3), which closes the third open check.
   - **Where its data lives:** its own database `lrs`, with its own database user, on the same PostgreSQL server as the
     app (one backup, one server). Alternative: a second PostgreSQL container (more separation, more to run).
   - **Who reaches it:** only our api. No browser ever talks to the LRS; its admin page is reachable on the laptop only
     (127.0.0.1), never online.
3. **How the lesson sends its data: through our gateway** (as recommended in the options). The lesson is told that the
   LRS is at `<content origin>/xapi/`; the content server forwards those calls to the api, which checks them and passes
   them to the real LRS with the platform's key. Why the content origin: the lesson's protection only lets it call its own
   origin (5c rule 6, `connect-src 'self'`), so nothing in the protection is loosened, and no cookie is involved.
   Alternative: the lesson calls the api's origin directly (needs that origin opened to the lesson: weaker).
   What the gateway does on every call: checks the launch's token; the statement is about THIS person, THIS registration
   and an activity of THIS course; the cmi5 rules (decision 4); adds our "authority"; sends to the LRS; updates progress
   at once. Schools never query the LRS: they read our progress tables.
4. **What happens to a statement that breaks the cmi5 rules?** The cmi5 specification says the platform MUST refuse it
   (for example `completed` twice, `completed` in Browse mode, `passed` below the mastery score, anything before
   `initialized` or after `terminated`). Recommended: **refuse, as the specification says**, AND record each refusal for
   the owner: the Content page shows per version "the lesson sent N statements we had to refuse: ..." so you can send it
   to the content developer. Before 6a is finished I run your Capacitors sample through it and tell you what it breaks
   (CONTENT-PACKAGE-FINDINGS already lists the fake 100/100 score). Alternative: accept and only warn (non-standard data
   then reaches the LRS).
5. **Who may make a tracked launch?**
   - 6a: owner (any course), school admin and teachers of a school whose grant is live, teachers only with a teacher
     licence (5d rule). These are **test launches**.
   - 6b: students with a live licence, in a school that is on, while the grant is live. Coordinators and parents: no.
6. **Test launches.** Recommended: stored in the LRS like any other, marked "test" (a context field), never counted in
   any progress or report. A "Start my test again" button gives a fresh attempt. Alternative: not stored at all (then you
   cannot check what a lesson sends).
7. **Who the LRS thinks the person is.** Recommended: an account `{homePage: <app address>, name: <random id>}`. Each
   person gets a random tracking id once, different from every other id; the LRS never holds a name, an email, a username
   or our database ids. Only our database links the random id to the person. (xapi-cmi5 skill: never a real email.)
8. **One attempt or several?** cmi5 has one "registration" per person and course, kept until the course is done. Recommended:
   one registration per student per course for the whole time they use it (moving class or a new licence continues the
   same one, 5d rule 5). A new version of the course (same AU ids, 5a rule) continues it too. A "start over" for
   students is not in group 6.
9. **What "progress" shows (group 6).** Per student and course: Not started / In progress / Completed / Passed / Failed
   (from each AU's moveOn rule, cmi5 "satisfied"), the score only for graded AUs, time spent, last opened. Per AU when a
   course has several. Not in group 6: per-question answers, per-section times, charts (they stay in the LRS for the
   reports group).
10. **Length of a launch.** The token the lesson gets is valid as long as its viewing session (3 hours, 5c). After that the
    lesson must be opened again; resume brings the student back to where they were. A launch left without `terminated`
    is closed as "abandoned" (cmi5 term) at the next launch or when its 3 hours are over.
11. **Where the lesson opens.** Same as the preview: inside the app, in the sandboxed frame (cmi5 "AnyWindow"); an AU marked
    "OwnWindow" opens in a new tab. "Close" returns to the page the person came from (cmi5 returnURL).
12. **A student who leaves the school, a licence that ends, a revoked grant.** No new launch; everything recorded is kept
    (5d rule). Deleting a student's tracking data on request (privacy law) is NOT in group 6: I note it for the privacy
    group; until then nothing is deleted.

## 3. Data model: one migration, 0007 (offline SQL shown to you BEFORE applying)
- `users.tracking_id`: uuid, unique, made once per person (decision 7). Filled for existing people by the migration.
- `cmi5_registrations`: id (the cmi5 registration, uuid), user_id, course_id, school_id (where it was started), `is_test`,
  created_at. UNIQUE one per (user, course) for real use; tests: one open per (user, course), older ones kept.
- `cmi5_launches`: id, registration_id, version_id, au row id, `launch_mode` (Normal / Browse / Review), `fetch_used_at`,
  `token_hash` (never the token), started_at, expires_at, initialized_at, terminated_at, abandoned_at, `status`.
- `progress_aus`: registration_id + AU id (IRI): first launched, completed_at, passed_at / failed_at, best score (graded
  only), satisfied_at, total time, last_at.
- `progress_courses`: registration_id: status (not_started / in_progress / completed / passed / failed), satisfied_at,
  AUs satisfied / AUs counted, total time, last_at. Reports read this; it can always be rebuilt from the LRS (6c tool).
- `cmi5_refusals`: version_id, AU id, rule code, count, first/last seen (decision 4). Never the statement text.
- `content_events`: new actions `test_launched`. History actions for licences unchanged.
- No student names or answers in these tables; answers stay in the LRS.

## 4. The launch, step by step (6a)
1. The person clicks **Test (tracked)** (6a) or **Open / Continue** (6b). The api checks the right (decision 5), finds or
   makes the registration, makes a launch row, writes the cmi5 `LMS.LaunchData` document in the LRS State API
   (launchMode, moveOn, masteryScore, returnURL, contextTemplate with our registration and grouping), sends the cmi5
   `launched` statement, and closes an earlier open launch as `abandoned`.
2. The api hands out the one-time content link (60 s, as in 5c) whose launch path carries the cmi5 parameters:
   `endpoint=<content origin>/xapi/`, `fetch=<content origin>/fetch/<one-time id>`, `actor` (decision 7), `registration`,
   `activityId` (the AU id).
3. The lesson calls `fetch` once and gets its token (a second call gets the cmi5 error, as the spec says).
4. The lesson sends statements and reads / writes its State (resume) through `/xapi/`; the gateway checks each one
   (decision 3 and 4) and updates progress. When an AU's moveOn rule is met, the platform sends `satisfied` for the AU,
   and for the course when all its AUs are satisfied (cmi5 rule).
5. "Close" or the end of the lesson brings the person back; the page shows the new status.

## 5. Screens
- **6a** Owner Content page and "Our content" (admins, licensed teachers): **Test (tracked)** next to Preview, and "Your
  last test: In progress / Completed, 12 min" with "Start my test again". Content page (owner): refused statements per
  version (decision 4).
- **6b** Student **My courses**: one card per licensed course, status badge (text + icon, never colour alone), Open /
  Continue, time spent. A course whose licence is waiting or ended says so and offers no button.
- **6c** Class page **Progress** tab (teachers of the class, school admin, coordinator? see question below): one row per
  student, one column per licensed course, status and last opened; keyboard and screen-reader friendly table.
- All strings EN / FR (Arabic falls back to English, as before). Phone width and both themes.

## 6. Tests
- Gateway rules: one test per refusal (other actor, other registration, activity outside the course, before
  `initialized`, after `terminated`, second `completed`, completed in Browse, passed below mastery, expired token, token
  of another launch, fetch used twice) and per allowed path; State API limited to the launch's own documents.
- Full run against a real SQL LRS in Docker with an INVENTED fixture lesson (a tiny cmi5 package written for the tests,
  never your content): launch, fetch, initialized, progress, completed, terminated, resume, satisfied, progress table.
- The ADL LRS conformance suite once on SQL LRS (6a); the ADL cmi5 test suite CATAPULT once before 6c is merged (xapi-cmi5
  skill). Results recorded in DECISIONS.
- Route walker, school separation (a school never reads another school's progress), roles, test-launch exclusion.
- Frontend: My courses, Test (tracked), Progress tab, EN/FR, the launch frame.

## 7. Not in group 6
Assignments and conditional assignments (group 7); reports and dashboards, per-question views, parents; SCORM playback;
H5P and HTML-only lessons; platform-built activities; xAPI 2.0; offline use; deleting tracking data on request (privacy
group); the online LRS address and backups (release work, with the online dev server).

## 8. One extra question
**Coordinators and the Progress tab (6c):** coordinators can see classes today (group 4). Recommended: yes, read-only,
for the classes they can already see. Alternative: teachers and school admins only.
