# PR: Group 8a, the document editor (maths, video, attached files, boxes, HTML blocks)

Branch: `work/group-8a-editor` (on top of main after 7c, PR 17, and the approved Group 8 plan). **Migration 0011**: one
column `schools.html_blocks_enabled` (true for every school); offline SQL in `docs/migrations-sql/0011_html_blocks_switch.sql`.
**New package: MathLive 0.111.4** (MIT, last release 31 Oct 2026, no dependencies; the same library as LearnStick). No new
service, no new `.env` line.

## What it does
The 7a page editor becomes the "document" editor of the Group 8 plan (decision 2). The toolbar gains:
- **Formula**:
  - a maths field (MathLive keyboard, also on phones), a row of ready expressions (fraction, power, root, ±, ×, ≤,
    π, Δ, vector, sum, integral, units such as m/s² and Ω, H₂O, reaction arrows) and the same formula as LaTeX;
  - in a line or on its own line;
  - stored as LaTeX, shown as MathML that the browser draws and screen readers read, always left to right (also in
    Arabic pages).
- **Video**: a YouTube or Vimeo link plus a title. It plays inside the page in the site's privacy mode, with "Open it
  on YouTube / Vimeo" under it.
- **File**: attaches a course file (PDF, pictures, sound, video, Office) as a card that opens in a new tab from the
  content server, or downloads.
- **Box**: Note / Tip / Warning around paragraphs, each with an icon AND a word.
- **HTML** (teachers only):
  - for embed codes (GeoGebra, forms, simulations);
  - saved as its own page on the content server and shown in a sandboxed frame from there, never inside the app;
  - the teacher is warned that the embedded site sees each student's visit.
- **School settings**: "Teachers may add HTML blocks" (on by default). When it is off, pages show a notice instead of
  the block, and a page with a block cannot be saved.
- Adding something while a video or file card is selected now puts it after that card instead of replacing it.

## Code
- Backend:
  - `app/teaching_page.py`: the new elements and their checks:
    - LaTeX commands from an allowed list;
    - video by provider and id only;
    - box tones;
    - HTML up to 50 000 characters;
    - `embedId` computed from the HTML;
    - `allow_html` / `allow_video` switches for 8b's student documents;
    - a page may now be up to 1 MB.
  - `app/teaching.py`: attachments must be files of the course; HTML blocks are written to
    `files/embeds/<id>.html` and copied with a course; refused when the school turned them off (`html_blocks_off`).
  - Page answers (`PageOut`, `MyPageOut`) carry `files` (attachment cards) and `html_blocks`.
  - `content_server/main.py`: in a teacher's course, the only web pages served are HTML blocks, with their own
    Content-Security-Policy (https sites only, nothing from the content server itself).
- Frontend:
  - `teaching/maths.tsx`: allowed commands, the palette, LaTeX → MathML → React elements from an allowed list (no
    innerHTML).
  - `teaching/docNodes.tsx`: the editor nodes and the video-link reader.
  - `teaching/docDialogs.tsx`: the five dialogs.
  - `PageView` shows the new elements.
  - `PageEditorPage`: toolbar and dialogs.
  - `SchoolSettingsPage`: the switch.
  - EN/FR texts under `doc`.
  - MathLive fonts in `public/mathlive-fonts`.

## Checked
- Backend: **405 passed**, 1 skipped (real-LRS run, on demand); tests/test_documents.py, 4 new.
- Frontend: **280 passed** (teaching/doc-ui.test.tsx, 12 new); tsc and eslint clean; production build OK (MathLive loads
  in its own chunks, only when a page shows maths or the formula window opens).
- Manual test (2026-12-19): items 3-7, 9-15 OK. Item 8 (file card said "no longer in the course") fixed; dark-theme formulas reported unreadable but not reproduced (screenshot asked); formula scroll arrows fixed. Retest: R4 phone width OK after a fix (file pickers no longer push dialogs sideways); R1-R3 OK (file card, dark-theme formulas readable, no scroll arrows). Manual test complete.
- Rules I chose: DECISIONS "8a document editor". Test list: docs/test-lists/2026-12-19-document-editor.md.

## Not in this PR
- Assignments, questions, hand-ins (8b), marking and rubrics (8c), groups and the marks book (8d).
- HTML blocks on their own web address (before the first real school, see DECISIONS).

🤖 Generated with [Claude Code](https://claude.com/claude-code)
