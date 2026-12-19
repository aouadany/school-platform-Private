# Dev test list: group 8a (the document editor: maths, video, files, boxes, HTML blocks)

Branch `work/group-8a-editor`. **Migration 0011** (one setting per school: HTML blocks on / off; offline SQL in
`docs/migrations-sql/0011_html_blocks_switch.sql`). Check first, **in PowerShell, from the project folder** (not `frontend`):
1. `git branch --show-current` says `work/group-8a-editor`.
2. `docker compose -f docker-compose.dev.yml exec api alembic current` says `0011 (head)`.

Use http://127.0.0.1:5173 and reload with Ctrl+F5 first. Accounts (School A): Tom Teacher (editor of Forces), Sally Student,
Alice Admin (school admin). Do not paste passwords into your report.
Data from 7c: Forces is published; section **Week 2** holds Quiz sheet (only for Sally). Sally finished Start, so Week 2 is
open for her.

## Tom: writing a page
3. Tom > Courses > Forces > Week 2 > **Add** > Page, title **Maths and media** > open it. The toolbar has, after "Line":
   **Formula**, **Video**, **File**, **Box**, **HTML**.
4. Type a line "Kinetic energy:". **Formula**: a window "Add a formula" with a maths field, a row of ready expressions
   (a⁄b, xⁿ, √, ±, ×, ≤, π, Ω, m/s², H₂O, ⇌ …) and a field "LaTeX (for those who know it)". Type in the LaTeX field
   `E_k = \frac{1}{2} m v^{2}`: "How it will look:" shows the formula with a real fraction bar. Tick **Show it on its own
   line, centred** > **Add the formula**: the formula shows in the page, centred, with Edit / Remove.
5. In a new line type "Newton: " then **Formula** and this time use the **maths field** and the buttons only (click in
   the field, type F, =, m, click **×**, type a). **Add the formula**: the formula sits inside the line. Click it: "Change
   the formula" opens with it.
6. **Formula** > LaTeX field `\href{https://example.org}{x}` > Add: "This command is not allowed in a formula: \href." and
   nothing is added. Cancel.
7. **Video** > link `https://example.org/video` > title "Test" > Add: "Paste the address of a YouTube or Vimeo video
   (starting with https://).". Change the link to `https://www.youtube.com/watch?v=aqz-KE-bpKQ`, title "Big Buck Bunny"
   > **Add the video**: a card "▶ YouTube video: Big Buck Bunny" with Edit / Remove.
8. **File** > choose any small PDF of yours (invented content) > **Attach the file**: a card "📎 <file name>" right after
   the video (the video is still there).
9. Click in the "Kinetic energy:" line > **Box** > Kind of box **Warning** > **Put in a box**: the line is now in a box
   that starts with "⚠️ Warning". Click **Change** in the box > Kind **Tip** > Apply: "💡 Tip".
10. **HTML** > the window warns "The site you embed sees each student's visit…". Title **Check**, HTML code:
    `<p>Hello from an HTML block</p><script>document.write('Can it reach the platform? ' + (function(){try{return parent.document ? 'YES' : 'no'}catch(e){return 'no'}})())</script>`
    > Add: a card "⟨/⟩ HTML block: Check".
11. **Save the page**: "All changes saved". **Preview**: the two formulas drawn, the video plays inside the page (with
    "Open it on YouTube" under it), the file card "Open <name>" opens the PDF in a new tab, the box with "💡 Tip", and the
    HTML block frame showing "Hello from an HTML block" and "**Can it reach the platform? no**".

## Sally: reading it
12. Tom publishes the page. Sally > My courses > Forces > Week 2 > **Maths and media**: everything as in item 11 (formulas,
    video plays, PDF opens, box, HTML block says "no").

## The school's switch
13. Alice Admin > School settings: a box **Teachers may add HTML blocks (embed codes) to their pages** (ticked) with its
    explanation. Untick > Save.
    - Sally reloads the page: instead of the block, 'Embedded content ("Check") is turned off in this school.'
    - Tom opens the page editor: no **HTML** button. **Save the page**: "This school has turned HTML blocks off. Remove the
      HTML block to save the page."
    - Alice ticks the box again > Save. Sally's page shows the block again.

## Covered by tests, skip
- Copying a course keeps the formulas, videos, boxes and HTML blocks and gives the copy its own files.
- The server refuses any other formula command, any other video site, HTML blocks over 50 000 characters, and an
  attached file of another course. A student's own documents (group 8b) will refuse HTML blocks and videos.

## Language, phone, themes
14. Page language **Arabic** (page editor > Page language > Arabic, Save): the text is right to left, the formulas still
    read left to right.
15. French: the buttons **Formule**, **Vidéo**, **Fichier**, **Encadré**, **HTML**; the windows in French ("Ajouter une
    formule", "Expressions prêtes", "Joindre un fichier", "Type d'encadré"); "Remarque / Astuce / Attention" in boxes.
16. Both themes: boxes, cards and formulas readable; each box shows an icon AND a word. Phone width (375 px, the owner,
    Chrome F12 phone view): the expression buttons wrap, the video fits the width, the windows fit and scroll, every
    button can be reached.

Report: `# | OK / Failed / Partly / Not reached | What I saw | Screenshot`. Items 1-2 are for the owner (terminal).

## Results (2026-12-19, tester)
- 3-7, 9-15: OK.
- 8: **Failed**. After "Attach the file" the card said "This file is no longer in the course." although the upload worked
  (201). Cause: the card was drawn before the editor knew the new file, and it never redraws. Seen in a real browser with
  the old and new code side by side. **Fixed**: the editor learns the file before drawing the card, also when a page is
  opened. The automatic test now checks the card's exact text.
- 11-12: OK except the file card (item 8).
- 16: **Partly**. Boxes and cards readable in both themes. The tester saw formulas "near-black, illegible" in the dark
  theme. I could NOT reproduce this: with the app's own styles in the dark theme, the formulas take the page's light text
  colour (checked in the browser). Retest R2 asks for a screenshot. Found while checking: a formula on its own line showed
  small scroll arrows (it was 4 px taller than its box). **Fixed**. Phone width: not reached (tool limit), owner's check.
- Notes: the tester reset Sally's and Alice's passwords to sign in as them, and turned on "Offer Arabic (preview)" in
  School A for item 14 (still on).

## Retest (after the fix)
Reload with Ctrl+F5 first.
- R1 (item 8): Tom > Forces > Week 2 > Maths and media > page editor > **File** > choose a small PDF > Attach: the card
  shows "📎 <file name>" at once. **Save the page**, reload the page (F5): the card still shows the name. Preview: "Open
  <file name>" opens it in a new tab. Sally's page: the same card opens it.
- R2 (item 16): Dark theme, the page's Preview and Sally's page: are the two formulas readable? Please attach a
  **screenshot** of what you see, and say which page it was (editor, Preview, or Sally's page).
- R3: the formula on its own line (Kinetic energy) shows no small scroll arrows beside it, in the editor and in Preview.
- R4 (owner): phone width 375 px (Chrome F12 phone view), item 16.

## Retest results (2026-12-19, tester)
- The tester ran R4 (phone width) instead of R1-R3, at about 299 px and 198 px (narrower than a 375 px phone):
  - Toolbar wraps: OK. Video fits: OK. Every button reachable: OK at 299 px. At 198 px the tester's tool stopped
    clicking (a tool problem, not the app), so that width is incomplete.
  - Windows fit: **Partly**. The File window scrolled sideways a little because of the browser's file picker. Cause: the
    picker has a fixed width. **Fixed** for every file picker in the app (one shared rule). Checked at 300 px: no
    sideways scroll with the rule, 23 px of scroll without it.
- R1, R2, R3: **not run yet**.

## Retest R1-R3 results (2026-12-19, tester, desktop width)
- R1: OK. The file card showed the name at once, still did after Save + F5, opened in a new tab from Preview, and Sally
  saw and opened the same card. (The tester attached a small picture instead of a PDF; same check.)
- R2: OK in all three places (editor, Preview, Sally's page). Formulas are light text (rgb 203,213,225) on the dark
  background, measured by the tester. No colour code was changed: the first report could not be reproduced by me either,
  so it was most likely misread from a screenshot. Closed.
- R3: OK. No scroll arrows beside the formula on its own line, in the editor or Preview.
- **8a manual test complete.**
