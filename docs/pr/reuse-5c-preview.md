# PR: Group 5c, content server, signed links, preview

Branch: `work/reuse-5c-preview` (on top of 5b). Plan: docs/GROUP-5-PLAN.md section 6 (approved). **No migration.** One new `.env` line: `CONTENT_SIGNING_KEY` (64 hex characters; made on the laptop without being shown). One new dependency: `redis==5.2.1` (MIT licence, the standard Redis client for Python).

## What it does
- **Content server** (`backend/content_server/`, its own container `content`, port 8100 = its own origin; `content.<domain>` online). No database, no login, no cookies; it never imports the app (a test checks it). Same image as the api, another program.
  - `/launch?t=<token>`: a ONE-TIME link (60 seconds; its id is remembered in Redis so it works once) that starts a 3-hour viewing and redirects to `/s/<session token>/<launch file>`; the package's relative links work unchanged under that prefix.
  - Files of ONE version only; the content type comes from our table (the same as the package check: a test keeps them equal), never from the file. Range requests (206) for audio and video seeking; HEAD.
  - Every answer: `Content-Security-Policy` (inline scripts, handlers and styles, data:/blob:, fonts, media and blob: workers allowed on its own origin; NO 'unsafe-eval'; connect-src 'self'; object-src 'none'; frame-ancestors = the app's address), `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: private, max-age=0, no-store`, `Cross-Origin-Opener-Policy: same-origin`.
  - Anything wrong is a plain 404: bad, tampered, expired, reused or wrong-purpose token, a path that leaves the version (`..`, `%2e%2e`, double encoding, backslash, NUL, absolute, empty parts), a file type not in our table, a folder, any other address. Rate limits: 30 launches per minute per IP, 1,200 file requests per minute per viewing.
  - Logs: version id, status and path LENGTH only; never a token or a path (uvicorn access log off).
- **Tokens** (`content_server/tokens.py`): HMAC-SHA256 with `CONTENT_SIGNING_KEY` (separate from SECRET_KEY); claims: purpose, one version's storage prefix, version id, launch path, expiry, random id. An app token is refused by the content server and a content token by the app (tested).
- **Preview links (api)**: `POST /api/schools/{id}/content/{course}/preview` (school admin, teacher; the owner in the school) for a course the school may use NOW (the same live rule as Our content), never for a school that is off (owner included). `POST /api/admin/content/versions/{id}/preview` (owner): ANY version, drafts included. `?au=N` chooses the activity of a course with several. `Cache-Control: no-store`. Each link writes a "Preview opened" history line. Revoking a grant stops new links at once.
- **Screens**: Preview button in Our content (per course) and on the owner's course page (per version); a large dialog with the lesson in `<iframe sandbox="allow-scripts allow-same-origin">` from the content server (same-origin there means the CONTENT origin, never the app's), "Preview: nothing is recorded.", an activity chooser when there are several, errors in words. EN/FR.
- **Staging cleanup timer** (5a backlog): checked uploads nobody saved or discarded are deleted at api start and every hour (24-hour rule unchanged); a failure is logged and never stops the api.
- **Dev seed**: an invented tiny "Demo lesson (seed)" (3 files, made in code) granted to School A only; made once, granted again after each reset.

## Rules I applied (also in docs/DECISIONS.md)
1. The content server lives in `backend/content_server/` (same Python family and image, separate process, own container and origin) instead of a top-level `content-server/` folder: one image to build, the shared token code in one place, and a test that it never imports the app.
2. The owner can preview drafts and withdrawn versions (to check before publishing); schools only the published version.
3. A preview launches the lesson WITHOUT cmi5 launch parameters (nothing is tracked): the sample package then runs in its "standalone mode" (checked).
4. A school that is turned off gets no link even when the owner asks in that school.

## Tests
- Backend: 270 pass (22 new in tests/test_content_preview.py: token round trip and every refusal, other key, launch once then 404, query kept, protection headers on every answer, CSP allows authoring-tool patterns and not eval or other sites, 13 path escapes, bad tokens on files, path unit rules, ranges (206, suffix, open end, 416 cases, HEAD), content types from our table (a fake .png stays image/png + nosniff), rate limits, no token or path in logs, nothing else answered, no app import; previews: owner draft end to end, school rules (not granted, teacher/admin/owner yes, coordinator/student 403, other school 404, revoke stops new links), school off, activity choice, tokens not interchangeable, staging cleanup once (and never fails), seed demo course).
- Frontend: 213 pass (5 new: teacher preview frame with sandbox, src and no-referrer, activity choice asks for a new link, refusal in words, owner preview of a draft, French). tsc, eslint, build clean.
- **Real package check** (not in the repository): a one-time link to the owner's real course (published version) was followed on the running content server: launch 302, index and every CSS/JS file 200 with the right type, reuse 404, MP3 206 with Content-Range, CSP present. Opened in a browser: the lesson's scripts ran under our CSP (no violation; only its own "standalone mode" note), "Start the lesson" showed section 1 and its narration streamed (206). NOT checked by me: the lesson inside the app's dialog (needs a signed-in user): test list item 1.

## Not in this PR
Tracking (LRS, cmi5 launch parameters, State API: group 6), seats and licences (5d, rules recorded), students opening content, the S3 store backend, school own-domain content addresses.
