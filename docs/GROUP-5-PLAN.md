# Group 5 plan: content (owner uploads a cmi5 package, validation, storage, granting a course to a school, protected serving)

Status (2026-12-16): 5a, 5b, 5c BUILT on their branches (see HANDOFF); 5d (seats, section 11) to plan. APPROVED 2026-12-09, all 12 decisions as recommended with the changes listed under "Approved answers" at the end. Build 5a first, stop for review. Branch when approved: `work/reuse-5-content`.
Builds on groups 1-4 (merged): owner account, schools, school roles, classes. Decisions already recorded and followed here (DECISIONS.md, ARCHITECTURE.md "Package upload"):
cmi5 first; a dual cmi5 + SCORM 1.2 package is accepted, its cmi5 part is used and the SCORM files are kept untouched with a "has SCORM" flag; SCORM-only is refused for now with a clear message; protected content runs on its own domain, in a sandboxed frame, served by short-lived signed links; schools get ACCESS (a grant), never a copy; an update reaches every granted school; access ends with the grant.
Source to reuse (reference only, rewritten): LearnStick `entitlements_admin.py` (the grant rules: dated rows, revoke keeps history, "nothing is granted by default", a school never learns what exists elsewhere). Books, seats per book and publisher roles are NOT taken (the owner is the publisher here).

## 1. Goal
The owner uploads a cmi5 course zip. The platform checks it, tells the owner in plain words what is wrong or worth knowing, and stores it safely. The owner grants the course to a school for a period. People of that school see the course in "Our content" and a teacher or school admin can open a PREVIEW of it. The files can only be reached through short-lived signed links, from a separate origin, never as a download of the package.

## 2. Decisions I need from you (my recommendation first)
1. **How big is group 5?** Recommended: three steps, you review after each. **5a** upload, validation report, storage (owner only). **5b** courses, versions, grants, "Our content" for schools. **5c** the content server (own origin), signed links, preview. Alternative: 5a+5b in one review.
2. **Playing with tracking is NOT in group 5.** A student launching a lesson needs the LRS, the cmi5 launch token, the State API (resume) and the statement reading: that is the phase 2 gate ("every action is tracked") and is a group of its own. Your reuse order has "6 assignments" next. Recommended: insert **group 6 = LRS + cmi5 launch + progress** and move assignments to group 7. In group 5 the preview opens the lesson WITHOUT tracking (it says so on screen). OK?
3. **Who may open the preview?** Recommended: owner (any course), school admin and teachers of a school with a live grant. Students and coordinators: nothing yet (a student opening an untracked lesson is not useful). OK?
4. **Grants: what does a grant contain?** Recommended: school + course + start date + optional end date + status (active/revoked); the WHOLE course. No seats in group 5 (the brief says "dates and seats": seat counting needs the launch group to count real users; the table gets the column later). Class-level limits ("only classes 7A and 7B may use it") are decided in the assignments group, where a teacher assigns a granted course to a class. OK?
5. **Catalogue tree** (Subject > Year > Chapter > Part): Recommended: not in 5. A course carries three plain tags for now: subject, grade, chapter (free text, the owner types them, editable). The tree comes with the library (phase 3). OK?
6. **Versions.** Recommended: uploading a cmi5 course whose course id already exists makes a NEW VERSION (a draft). The owner publishes it; from then on every granted school gets the new version at the next launch; older versions are kept (not served) so a version can be withdrawn and the previous one republished. A new version MUST keep every AU id of the version before (the tracking IDs never change; it may add new ones): otherwise it is refused with the list of missing ids. OK?
7. **External launch URLs.** A cmi5 `<url>` that points to another website (http/https) is REFUSED: the content would run outside our protection. Only files inside the zip are accepted. OK?
8. **Where files are stored on the laptop.** Recommended: a storage "interface" with a local-folder backend now (`.local/content-store`, git-ignored, never committed) and the S3-compatible backend (SeaweedFS, Apache 2.0, as in ARCHITECTURE.md) added when we go to the online dev server; the code never knows which one it uses. Alternative: SeaweedFS in Docker from the start (more moving parts now, nothing different for you to see).
9. **How short is "short-lived"?** A lesson of 40 minutes loads audio and pages all along, and a third-party cookie inside a frame is blocked by modern browsers, so the signed token has to travel in the address. Recommended: (a) the link the app hands out works ONCE, within 60 seconds, to start; (b) it starts a viewing session whose files are reachable for 3 hours, then the lesson must be opened again from the app. The token only lets you read the static files of ONE version, nothing else. Revoking a grant stops new launches at once; a viewing in progress ends at its 3 hours. Shorter (for example 30 minutes) is possible but breaks long lessons. Your call.
10. **Size limits** (all configurable): zip up to 300 MB (your sample is 9.7 MB with 68 MP3), at most 5,000 files, 1.5 GB once unzipped, 100 MB per file, compression ratio at most 100:1. Too strict, too loose?
11. **Allowed file types** (anything else is refused and named): html htm css js mjs json xml xsd dtd txt csv vtt map; png jpg jpeg gif webp avif svg ico; woff woff2 ttf otf eot; mp3 m4a ogg wav aac; mp4 webm ogv; pdf. Executables, scripts for a server and archives (php, py, sh, bat, exe, dll, jar, jsp, asp, zip...) are always refused. Anything to add (for example .docx, .swf is NOT proposed)?
12. **Virus scanner:** I propose NO scanner now (the files are never executed on the server; they are served as static files, with `nosniff`, from a separate origin). A scanner (ClamAV is GPL) can be added later behind the same "check" step.

## 3. Data model: one migration, 0005 (offline SQL shown to you BEFORE applying)
- `content_courses`: id, `cmi5_course_id` (the IRI from cmi5.xml, unique, never changes), `title` (from the package, editable), `language` (nullable), `subject`, `grade`, `chapter` (free text, nullable), `status` (`active` | `retired`), created_by, created_at. A course is never deleted (grants and, later, tracking refer to it); it is retired.
- `content_versions`: id, course_id (FK RESTRICT), `number` (1, 2, 3...; unique per course), `status` (`draft` | `published` | `withdrawn`), `storage_prefix`, `sha256` of the uploaded zip, `size_bytes`, `file_count`, `has_scorm` bool, `scorm_version` (nullable, read from imsmanifest.xml), `au_count`, `au_ids` (text array: the AU ids of this version, used by the "keep every AU id" rule), `warnings` (list of codes, shown to the owner), uploaded_by, created_at, published_at. CHECKs: status list, number >= 1, `cardinality(au_ids) = au_count`, SCORM flag, `published_at` only for published/withdrawn, unique `storage_prefix`. (Changed in the 5a review: launch file, launch method, moveOn and masteryScore belong to each AU in cmi5, so they moved to `content_aus`.)
- `content_aus` (one row per AU of a version): id, version_id (FK RESTRICT), `au_id` (IRI), `title`, `launch_path`, `launch_method`, `move_on`, `mastery_score` (nullable, 0 to 1), `position`. UNIQUE (version_id, au_id) and (version_id, position); CHECKs on the three value lists and the score range. Several AUs are accepted; each keeps its own settings. At most one `published` version per course (partial unique index): publishing one withdraws the other in the same transaction.
- `content_grants`: id, course_id, school_id (FK RESTRICT), `starts_at`, `ends_at` (nullable = no end), `status` (`active` | `revoked`), granted_by, revoked_by, created_at, revoked_at. CHECK ends_at > starts_at. Partial unique index: one ACTIVE grant per (course, school) (renewing = revoke then grant, or edit the dates; history rows stay). "Live now" = active and starts_at <= now and (ends_at is null or now < ends_at), computed in ONE function used by every read and every link (same idea as LearnStick's `is_live`).
- `content_events` (audit): course_id, version_id (nullable), school_id (nullable), actor_id, action (`uploaded`, `published`, `withdrawn`, `granted`, `grant_changed`, `revoked`, `preview_opened`), at. Never stores package content.
- Staging (uploads waiting for the owner's decision) is NOT a table: files live under `staging/<id>` in the store with the report next to them, deleted after 24 hours or when refused.
- Nothing about students or tracking in this group. No new dependency (zipfile, defusedxml and python-multipart are already installed). `boto3` (Apache 2.0) only when the S3 backend arrives.

## 4. Who can see and do what
| Person | Content |
|---|---|
| Owner | Content page: upload, validation report, publish / withdraw a version, edit title and tags, retire a course, grant / change / revoke for any school, see every grant, preview any course |
| School admin | "Our content": the courses granted to the school that are live (title, tags, dates); preview |
| Teacher | Same list, read only; preview |
| Coordinator, student, parent | Nothing in this group |
| Another school | Never sees that a course or a grant exists elsewhere (404, same as every cross-school read) |
- Owner routes: `/api/admin/content/...`, behind the owner guard (like `/api/admin/schools`). School routes: `/api/schools/{school_id}/content/...` behind `school_actor(...)`; the route-walker test covers them.
- A school switched off (`active = false`) gets no preview links, whatever its grants.

## 5. Upload and validation (5a)
Two steps, nothing published by the first, the same idea as the import:
1. **Upload** (owner): the zip is streamed to a temporary file (size checked while it arrives, never read whole into memory), checked, and, if it has no errors, kept in `staging/<id>` with its report. Returns the report.
2. **Publish as a new version**: the owner confirms the staged package (no second upload): the files are copied to their final place, the version row is made (as `draft` or straight to `published`, the owner chooses), the audit line written. If anything fails nothing is left half stored.

What the check does (all in memory or in a private temporary folder; the package's own scripts are NEVER run on the server):
- **The zip itself:** is a zip; every entry name is checked: no absolute path, no `..`, no backslash tricks, no drive letters, no NUL, no symlink entries, no names that differ only by capitals (they collide on some systems), no duplicate names; limits of decision 10; a nested archive is just a refused file type; entries are read with a byte cap while checking (the declared size is not trusted).
- **cmi5:** `cmi5.xml` at the root, read with defusedxml (no external entities, no entity bombs, size cap). Rules: root `courseStructure`, a course id (an IRI), a title, at least one AU; every AU has an IRI id (unique), a launch `url`, `moveOn` among the five cmi5 values, `launchMethod` AnyWindow or OwnWindow, `masteryScore` between 0 and 1 when present; blocks may nest. Each AU `url` must be a RELATIVE path (a query string is allowed) that exists in the zip; an absolute http(s) URL, a `javascript:` or `data:` URL or a path outside the zip is refused (decision 7). `entitlementKey` and `launchParameters` are kept only as far as launching needs them and are never shown to schools.
- **Dual package:** if `imsmanifest.xml` is present it is parsed only for `schemaversion` (SCORM 1.2 or 2004) to set `has_scorm` / `scorm_version`; its files stay untouched in the stored tree. It is not used for launching.
- **SCORM-only** (no `cmi5.xml`): refused with: "SCORM-only packages are not supported yet; ask the publisher for a cmi5 or dual package." A package with neither: "This zip has no cmi5.xml and no SCORM manifest."
- **New version of an existing course:** same course id, every AU id of the current version still present (decision 6), otherwise refused with the missing ids.
- **Warnings (do not block, shown in words):** references to external http(s) addresses in the HTML/JS/CSS (the sample has none; content that needs the internet may not work offline or may leak a request), files larger than 20 MB, no `masteryScore` with `moveOn` Passed, a single AU that is not `moveOn` Completed for a lesson, file types we serve but you may not expect (svg with scripts), very many files. These come from docs/CONTENT-PACKAGE-FINDINGS.md and the content-package-check skill.
- **Never stored or logged:** the package text. The audit and the logs carry ids, sizes and counts only.

## 6. Serving: the content server and signed links (5c)
**Staging cleanup (noted in the 5a review, build in 5c):** a checked upload that is never saved or discarded (the owner closes the browser) is deleted only when the NEXT upload (or an expired publish attempt) runs `purge_staging`; there is no timer. Add a periodic purge (an hourly scheduled call, and once at api start) so abandoned stagings do not sit on disk for days. Not built in 5a.

- A small separate service in the monorepo (`content-server/`, the same Python family, its own container in docker-compose.dev.yml) on its OWN ORIGIN: `http://127.0.0.1:8100` on the laptop (a different port is a different origin), `content.<domain>` online. No login, no cookies, no CORS from the app.
- **Flow:** (1) an allowed person clicks Preview; (2) `POST /api/schools/{id}/content/{course}/preview-link` checks role, school active, a LIVE grant (owner: none needed), a published version, writes `preview_opened`, and returns a launch URL; (3) the app puts it in an `<iframe sandbox="allow-scripts allow-same-origin">` (same-origin there means the CONTENT origin, never the app's); (4) the content server accepts the one-time launch token (60 seconds, stored in Redis so it can be used once), starts a viewing session and redirects to `/s/<session-token>/<launch_path>`; (5) the package's relative links (lesson.js, 68 mp3...) resolve under the same `/s/<session-token>/` prefix, so nothing in the package has to change.
- **Tokens:** HMAC-signed with a separate key `CONTENT_SIGNING_KEY` (in `.env`, never in code; I give you the PowerShell line that creates it without printing it). Claims: version id, expiry, purpose; the session token has no user name in it that matters for access and is useless for the app API. A tampered, expired or other-version token gives a plain 404. Lifetimes follow decision 9.
- **Every file response:** content type from OUR table by extension (never guessed), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: private, max-age=0, no-store`, `Content-Security-Policy` with `frame-ancestors <app origin>` and `default-src 'self' data: blob:` (inline scripts allowed, as lessons use them; `connect-src 'self'` plus the LRS address in the launch group), `Cross-Origin-Resource-Policy: cross-origin` only where the frame needs it, HTTP Range requests for audio and video, no directory listing, no `..` (decoded and re-checked), a file outside the version's tree is a 404.
- **What "protected" means here:** nobody can fetch the zip, list the files or guess an address; a link works only for a short time and only for one version; access follows the grant. A person who watches their own browser can still save what they are shown (true of any web content); legal and licence terms cover that.
- Rate limit per token and per IP on the content server; no content in logs (only version id, path length, status).

## 7. Screens (EN/FR, Arabic falls back to English; every control labelled; all text through the translation files)
- **Owner, "Content":** list of courses (title, tags, published version, schools granted); **Upload** (file chooser, progress, then the report: errors in red with words AND an icon, warnings in amber, facts such as AU count, size, "also has SCORM"); **Publish** (as draft or live); a course page with its versions (publish, withdraw), an editable title and tags, and a **Grants** table: school, dates, status; a "Grant to a school" dialog (school search, start date, optional end date) and Revoke (with a confirm saying what stops).
- **School admin and teacher, "Our content":** the live courses of the school (title, tags, "available until <date>"), a **Preview** button opening a dialog with the frame and the line "Preview: nothing is recorded." A course whose grant ended simply disappears from the list.
- Navigation per role as in groups 3 and 4; guards by role.

## 8. Tests (the important part)
- **Hostile zips:** zip-slip (`../x`, `/etc/x`, `C:\x`), symlink entries, NUL in a name, names differing by capitals, duplicate names, a zip bomb (ratio), too many files, too big once unzipped, a lying size header, a nested zip, a truncated zip, a file that is not a zip, an extension not allowed (php, exe, jar...), a .html that is really huge.
- **cmi5.xml:** each rule above, XXE and entity-bomb XML refused, missing launch file, absolute and `javascript:` URLs, duplicate AU ids, bad moveOn / launchMethod / masteryScore, nested blocks accepted, French / Arabic titles kept.
- **Dual and SCORM-only:** dual package accepted with `has_scorm` and `scorm_version`, SCORM files present and untouched in the stored tree (byte for byte), SCORM-only refused with the exact message, neither refused.
- **Versions:** same course id makes version 2; a missing AU id is refused with the ids named; publishing version 2 withdraws version 1 atomically; republishing 1 works; one published version per course is enforced by the database.
- **Atomic store:** a failure in the middle leaves no files and no rows (fault injected into the store); staging is cleaned after 24 hours (clock injected) and on refusal.
- **Grants:** database CHECKs (end after start), one active grant per course and school, live-now function at its edges (starts_at exactly now, ends_at exactly now, null end), revoke keeps history, re-grant, nothing is granted by default.
- **Isolation:** every new route from the wrong school, from a teacher / coordinator / student, from the owner; a school never sees another school's grants or learns a course exists (404); a school switched off gets no link; the route-walker test covers the new school routes.
- **Serving:** token tampered / expired / other version / other course / reused one-time token, path traversal (`..`, `%2e%2e`, double encoding, backslash), a file not in the version, content type by table, `nosniff` and CSP on every response, Range requests, no zip download, no directory listing, no cookie set, the app API refuses a content token and the content server refuses an app token, no token or path in logs, a grant revoked stops NEW links at once.
- **Frontend:** each page per role, the report in words (not colour alone), keyboard use of the dialogs, the preview dialog focus, FR labels, Arabic fallback, label test extended.
- **Dev seed:** one invented tiny cmi5 course (built in code, a few KB, no real content) granted to School A only, for the test list. Never a real package in the repository (CLAUDE.md rule 2).
- **Your real package** (the Physics G11 Chapter 13 zip) is for YOUR test of 5a, not for the repository: the test list tells you what it should report (one AU, `moveOn` Completed, dual SCORM 1.2 + cmi5, no external URLs, 81 files, about 9.7 MB, the "no fake score" point is a note for the developer, not something the check can see).

## 9. Build order inside the branch (I stop for your review after each)
1. **5a** migration 0005 (offline SQL for you first), storage interface + local backend, the package checker, owner upload / report / publish, owner Content page (upload and report), tests, test list.
2. **5b** courses and versions screens, grants, audit, "Our content" for school admin and teacher (list only, no preview yet), tests, test list.
3. **5c** content server container, signed links, preview dialog, security headers, tests, test list. The only step that adds a service and one `.env` line (`CONTENT_SIGNING_KEY`).

## 10. Not in this group (stays on the backlog)
Launching with tracking, the LRS, the State API, progress and reports (GROUP 6, then assignments become GROUP 7); students opening content; seats; class-level grants; the Subject > Year > Chapter > Part tree; SCORM playback and SCORM-only import (postponed); H5P, HTML-only lessons and the other package kinds; the S3 backend and SeaweedFS (online dev server); a virus scanner; the "teacher makes an editable copy" feature; export of school-owned content; school own-domain content addresses.

## Approved answers (2026-12-09), they override the text above where they differ
1. All 12 decisions as recommended, with the changes below.
2. **File types:** `xsd` and `dtd` (the SCORM schema files of dual packages: imscp, adlcp, ims_xml, imsmd...) and `vtt` (subtitles) are allowed. Served as: xsd `application/xml`, dtd `text/plain`, vtt `text/vtt`. A typical dual package with those schema files must pass: a test builds one.
3. **CSP and authoring tools:** `'unsafe-eval'` is NOT added globally. The check scans scripts for `eval(` and `new Function(` and shows the warning "this package may need eval; it may not run under our protection". The 5c tests run the CSP against the real-world patterns of authoring tools (inline scripts and event handlers, inline styles, data: and blob: URIs, web fonts, audio/video with Range, workers from blob:, eval / new Function showing the warning).
4. **Groups:** decision 2 is approved. **Group 6 = LRS + cmi5 launch + progress** (testable by a teacher's tracked test launch). **Group 7 = assignments.** The reuse order in DECISIONS.md is updated.
5. **Decision 9 risks, accepted:** a viewing session URL that leaks works until its 3 hours end (accepted risk; the token only reads the static files of one version). Revoking a grant stops NEW links at once; a viewing in progress ends at its expiry.

## 11. Seats and licences (step 5d, AFTER 5c) — owner answers 2026-12-16, to be planned in detail before building
What the owner decided:
1. A grant has TWO seat numbers: **student seats** and **teacher seats**. Each is optional; empty = unlimited (trials, demos).
2. A seat is a **licence the school pays for**, whether or not anyone opens the course (example: the school orders 30, pays a down payment).
3. The **owner** can increase or reduce the seats of a grant at any time (the school asked for 30, then needs only 28), revoke licences, and revoke the whole grant.
4. The **school admin** assigns licences and revokes them: to one student, to a teacher, or to a **whole class**.
5. When every seat is used, **no new licence** can be given; a person without a licence cannot use the course.
6. **Whole-class licensing stays active**: a student ADDED to that class later gets a licence automatically; a student REMOVED from the class loses it (the seat is freed).
7. **Tracking history is never deleted** with a licence: a student who comes back continues their history; a student who moves from class A to class B, both licensed, keeps their history (it belongs to the student and the course, not to the class).
8. **Order:** 5c (content server, preview) first, then 5d.

Open points to settle in the 5d plan (my recommendations):
- Reducing seats below the number of licences already given: refused, with the number to revoke first (recommended), or the newest licences are revoked automatically.
- A student added to a licensed class when no seat is left: the student is added to the class without a licence and the school admin sees "no seats left" (recommended).
- Teachers: a teacher needs a teacher licence to open a course (preview included) and to see it in "Our content"; school admins see every granted course and manage licences without using a seat (recommended).
- Migration: a NEW migration 0006 (seat columns on content_grants, a licences table, class licensing), never an edit of 0005 (undoing 0005 on dev would delete the uploaded course).

## 12. Plan for 5d: seats and licences (2026-12-17, owner answers A-D below; waiting for go-ahead to build)
Branch `work/reuse-5d-seats` (from 5c). Built only after the owner approves this section.

### 12.1 Words
- **Seats** = what the school bought for one course (one grant): `student seats` and `teacher seats`. Empty = unlimited.
- **Licence** = one seat given to one person. A person with a licence may use the course while the grant is live.
- **Class licence** = the school admin licenses a whole class: every ACTIVE student of that class gets a licence, now and later.

### 12.2 Data: a new migration 0006 (offline SQL shown to the owner before applying; 0005 is never edited)
1. `content_grants`: two new columns `student_seats`, `teacher_seats` (whole numbers >= 0, empty = unlimited).
2. `content_class_licences`: one row per (grant, class): who turned it on, when; turned off = row kept with `ended_at` (history).
3. `content_licences`: one row per (grant, person): kind `student` or `teacher`; source `person` (given by hand) or `class` (came from a class licence; the class is noted); `ended_at` + `ended_reason` (revoked, left class, class licence off, grant revoked, removed from school). Rows are never deleted: an ended licence is history. At most ONE live licence per grant and person (database rule).
   - Tied to the person's school membership, like classes: a person removed from the school loses the licence automatically.
4. Seats used = live licences of that kind. The database refuses nothing about counts; the app checks them inside one locked transaction (the grant row is locked) so two admins clicking together cannot pass the limit.
5. New history actions on the course: `seats_changed`, `licences_given`, `licences_ended` (counts only, never student names in the owner's history).

### 12.3 Rules
1. **Owner** (Content > course > Grants): sets student and teacher seats when granting; changes them any time (30 -> 28 or 40); sees "28 of 30 student seats used, 2 free". Revoking the grant ends every licence of it.
2. **Reducing seats below what is used**: see question A.
3. **School admin** (new "Licences" page per course in Our content): sees seats bought / used / free; gives or ends a licence for one student, one teacher, or a whole class; a list of licensed people with their source (by hand / class X).
4. **Whole class**: turning it on gives a licence to every active student of the class who has none, as long as seats remain; the rest are listed "no seat left". While it is on: a student who becomes active in the class (added by hand, roster import, join code approved) gets a licence if a seat is free; a student who leaves, is removed, or is refused loses the class licence unless another licensed class or a by-hand licence still covers them. Turning it off ends the class licences (by-hand ones stay). Archiving the class = turning it off.
5. **Moving class A -> B**, both licensed: the student keeps one licence the whole time (A's ends, B's starts at the same moment, no gap, no extra seat). Progress (group 6) belongs to student + course, never to the class or the licence, so it continues, also when the student comes back later.
6. **When full**: no new licence; the person is still added to the class (question B).
7. **Pending join-code students** get a licence only when approved.
8. **Grant not live** (not started, ended, revoked, school off): licences exist but give no access; seats still count until revoked.
9. **Who needs a licence**: students (to open content: group 6); teachers (question C); school admins never use a seat and manage everything.
10. **Privacy**: the owner sees numbers per school, never student names (question D).

### 12.4 Screens (EN/FR, keyboard, labels; no colour alone)
- Owner: grant dialog + grant table get the two seat fields / "used of bought" columns.
- School admin: Our content > course > **Licences**: counters, three tabs (Students, Teachers, Classes), add by search or by class, end with confirm, clear message when no seat is left.
- Class page: a line "Licensed for: <courses>" and, when adding a student to a full licensed class, the warning "added without a licence: no seat left in <course>".
- Teacher: Our content shows only the courses they hold a licence for (if C = yes).

### 12.5 Tests (main ones)
Seat counts with two admins at once; unlimited; reduce rule; class on/off; add/remove/approve/import/move A->B without a gap; come back later; full class; removed from school; grant revoked ends all; owner sees no names; other school 404; coordinator/student 403; migration up/down on a copy; history entries.

### 12.6 Owner answers (2026-12-17), they override the text above where they differ
- **A. Reducing seats below what is used**: allowed. The NEWEST licences of that kind end at once (reason "seats reduced") until used = seats. The school admin is told: a notice at the top of Our content and of the course's Licences page ("2 student licences ended because the seats were reduced: <names>"), kept until the admin dismisses it, and each of those people is marked "ended: seats reduced" in the list. Students who lost a class licence this way go back to the waiting line (B). Nothing is sent outside the platform (no e-mail).
- **B. Licensed class full**: the student joins the class and enters a **waiting line** for that course (order = when they became active in the class). When a seat frees (a licence ends, the owner adds seats, a class licence is turned off), the first in line gets the licence automatically. The admin sees the line and can still give a by-hand licence to anyone when a seat is free. Leaving the class removes the student from the line.
- **C. Teachers**: a teacher needs a teacher licence, given by hand by the school admin, to see and preview the course. No automatic teacher licences.
- **D. Owner view**: numbers only (bought / used / free / waiting per school), never names.
- Data change from these answers: `content_licences` also stores waiting entries (state `waiting`, from a class licence), and the school gets a `content_licence_notices` table (one notice per seat reduction, with the ended licences, dismissed_at).

### 12.7 Order inside the branch (I stop for review after each)
1. Migration 0006 + offline SQL to the owner. 2. Rules + api + tests. 3. Owner screens. 4. School admin Licences page + class page lines. 5. Test list, PR text, DECISIONS, HANDOFF.
