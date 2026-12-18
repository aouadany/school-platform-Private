# Dev test list: group 7a (the course builder)

Branch `work/group-7a-builder`. **Migration 0009** (five new tables). Check first:
1. `git branch --show-current` says `work/group-7a-builder`.
2. `docker compose -f docker-compose.dev.yml exec api alembic current` says `0009 (head)`.
3. Signed in as Tom Teacher, the top menu shows **Courses**.

Use http://127.0.0.1:5173. Accounts (School A): Tom Teacher, Tina Teacher, Theo Teacher, Alice Admin, Carla Coordinator (looks after Tom and Tina), Sam Student, you (owner). Passwords: .local/dev-logins.txt (do not paste passwords into your report).
Test files and links: folder `.local/test-files/7a` on the laptop (its README.md says which file goes with which item and what to expect). Attach the files in the tester's own chat. 01-notes.pdf = "the PDF", 02-picture.png = "the picture", 03-worksheet.docx = "the .docx", 05-fake.pdf = "fake.pdf".

## Tom: make a course
1. **Courses** > **New course**, title "Forces", language English > **Create the course**. The builder opens: tag **Draft** (circle icon + word), "Draft: only staff see this course.", "No section yet."
2. Add sections "Start" and "Then" (field **New section title** + **Add the section**). Each shows **Draft**.
3. In "Start" click **Add**: choose **Link**, title "Video site", address `http://example.org` > **Add**: refused "The address must start with https://". Change to `https://example.org` > added, tag **Draft**.
4. **Add** > **File**, title "Notes", the PDF > added; the row shows the name and size. **Open**: the PDF shows inside the window, with "A look as staff: nothing is recorded." (If the PDF stays blank in Chrome, write Failed with a screenshot: we then open PDFs in a new tab.)
5. **Add** > **File**, the .docx > **Open**: "This file is downloaded…" and a **Download …docx** link; the file downloads.
6. **Add** > **File**, `fake.pdf` > refused: "The file's content does not match its name…".
7. **Add** > **Lesson**: the list shows Capacitors only if Tom has a teacher licence for it; otherwise "Your school has no lesson…". If listed: add it, **Open** shows the lesson in the window.

## The page editor
8. **Add** > **Page**, title "Introduction", page language English > **Create and write the page**: the editor opens with a **Formatting** toolbar (every button has a word).
9. Write a heading, a paragraph with **Bold** and a **Link** (`https://example.org`; `javascript:…` is refused), a bullet list, a **Table** (then Add row / Delete column), and a **Picture** (the text alternative is required). **Save the page**: "All changes saved".
10. **Preview** shows the same page; the link opens in a new tab. Reload: everything is still there, including the picture.
11. Change **Language of the page** to Arabic, type Arabic text, save: the text runs right to left.

## Order, states, dates
12. Drag "Notes" above "Video site" with the ⋮⋮ handle: "Moved." Reload: the order stayed. Drag an item into "Then": it moves there.
13. Keyboard only: Tab to an item's **More**, Enter, arrows to **Move down**, Enter: the item moves and "Moved." is announced. **Move to Then** works the same.
14. **More** > **Publish** on two items and the "Start" section; **Publish the course**. Tag **Published** (tick icon + word).
15. Section **More** > **Edit the section**: set "Closes on" BEFORE "Opens on" > "The closing date must come after the opening date."
16. **See it as a student**: only "Start" and its published items show; drafts and the draft section "Then" are hidden. **Back to the builder**.
17. Course **More** > **Delete the course** is gone (it was published once). **Hide the course** works; **Back to draft** too.

## Others
18. Course **More** > **Co-editors**: tick Tina > Save. As **Tina**: Forces is in her list and she can change it, but has no **Co-editors** and no **Delete**.
19. As **Theo**: Forces is NOT in his list; typing its address shows "This course does not exist, or you may not see it."
20. As **Carla**: Forces is listed with "read only"; no Add, no menus on items, no Publish.
21. As **Alice**: every course of the school; she can edit and choose co-editors.
22. **Make a copy** of Forces: a new **Draft** "Forces (copy)" with the same items; its page shows the same picture; its author is the person who copied.
23. A new course that was never published: **Delete the course** > confirm > back to the list, gone.
24. As **Sam**: no **Courses** link; the address /courses shows the "not allowed" page.

## Look and language
25. French: "Cours", "Nouveau cours", "Publier le cours", "Voir comme un élève", tags "Brouillon / Publié / Masqué".
26. Phone width (375 px) and the Slate theme: rows wrap, the toolbar wraps, dialogs fit; focus is visible on toolbar buttons; closing a dialog returns focus.
27. Arabic interface: English texts until the Arabic review, skip (the Arabic PAGE of item 11 is tested).
28. Server rules (page whitelist, file checks, who may see what, other school): covered by tests, skip.

Report: `# | Result (OK / Failed / Partly / Not reached) | What I saw | Screenshot`

## Retest after the fixes (2026-12-18)
Reload the page first (Ctrl+F5) so the new screens load.
R1. (item 4) **Open** "Notes" (PDF): the window says "A PDF opens in a new tab." with a link **Open 01-notes.pdf in a new tab**. Click it: the PDF shows in a new tab, 2 pages. Click it again a second time: it opens again.
R2. (text file) **Open** "Reading" (08-reading.txt): if the text shows in the window, OK. Under the window: "Not showing? **Open it in a new tab**": the text shows in a new tab. Same check for the sound file.
R3. (item 15) Section **Edit**: type only a day in "Opens on" (no time) > **Save**: "A date is not complete: fill in the day AND the time, or empty the field." and the dialog stays open. Then a full "Opens on" 20 Dec 08:00 and "Closes on" 15 Dec 08:00 > **Save**: "The closing date must come after the opening date." Nothing is saved (Cancel, the section shows no dates).
R4. (item 5) The **Download** link of the .docx still works; leave the window open 2 minutes and click it: it still works.
R5. (item 26) The theme: on the **Classes** page, does the theme button change the colours? If it does there but not on Courses, Failed. If it changes nothing anywhere, write "theme button does nothing" (not a 7a item).
Item 16 is not a bug: giving a course to a class comes in the next step (7b). Items 1 and 2 are for the owner (terminal).

Retest result (2026-12-18): R1-R5 all OK. Note on R2: in the tester's browser the text file still shows blank inside the window; the "Open it in a new tab" link shows it correctly. Kept as is for 7a (the new-tab link is the way in); look again when students open files in 7b.
