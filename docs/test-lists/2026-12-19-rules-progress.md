# Dev test list: group 7c (rules, locks, the students' progress grid)

Branch `work/group-7c-progress`. **No migration** (still `0010`). Check first:
1. `git branch --show-current` says `work/group-7c-progress`.
2. `docker compose -f docker-compose.dev.yml exec api alembic current` says `0010 (head)`.
3. Reload the page with Ctrl+F5. Signed in as Tom Teacher, the Forces course page shows a **Students' progress** button, and each section's and item's **More** menu has **Rules**.

Use http://127.0.0.1:5173. Accounts (School A): Tom Teacher, Theo Teacher (teaches 9C History, not an editor of Forces), Carla Coordinator, Sam Student and Sally Student (both in Group A of 7A Maths), you (owner). Do not paste passwords into your report.
Data from the 7b test: Forces is published, section **Start** holds **Video site** (link), **Introduction** (page) and **Notes** (PDF), given to Group A of 7A Maths, to 8B Science and to 9C History. Sam already opened all three; Sally opened nothing in Forces (if she did, note it). If the items are in another order on screen, follow the order on screen.

## Tom: rules in the builder
4. Forces > **Introduction** > More > **Rules**: a window "Rules: Introduction". "Done when": **The student marked it as done** > **Save**: "The rules were saved."; under Introduction: "Done when the student marks it as done".
5. Section **Start** > More > **Rules**: tick **Do this section in order** > Save: under Start: "Done in order".
6. Add a section **Week 2**, add a link **Quiz sheet** (https://example.org/quiz), publish the link and the section. Week 2 > More > Rules > **Add a condition**: "Condition 1: wait for" = **The whole section Start** > Save: under Week 2: "Opens when:" and "Opens after the section “Start” is done."
7. Notes > More > Rules > Add a condition: wait for **Quiz sheet (Week 2)**, "is done" > Save: refused: "These items would wait for each other, so no student could ever open them:" with a list of titles (Notes, Quiz sheet, and items before them). Nothing is saved. Cancel.
8. Add a page **Spare** in Week 2 (leave it a draft). Quiz sheet > Rules > Add a condition: wait for **Spare (Week 2)** > Save. Spare > More > Delete > Yes: "A condition uses it. Change these conditions first:" and "Quiz sheet". Quiz sheet > Rules > **Remove** (condition 1) > Save. Delete Spare again: deleted.
9. Quiz sheet > Rules > **Only for**: class 7A Maths, tick **Sally Student** > Save: under Quiz sheet: "Only for: Sally Student".

## Sally: padlocks
10. Sally > My courses > Forces. Start: Video site has **Open**; Introduction and Notes both show "🔒 Locked" with "Opens after “Video site” (this section is done in order).", and their Open buttons are greyed out. Week 2: "🔒 Locked", "Opens after the section “Start” is done."; Quiz sheet is listed.

## Tom: the grid
11. Forces > **Students' progress**: class **7A Maths**; a table with Sally Student and Sam Student as rows, Video site / Introduction / Notes / Quiz sheet as columns (each with its kind, section and rule). Sam: "✓ Done" on Start's items; Sally: "○ Not started" on Video site and "🔒 Locked" on Introduction. Column Total: "N of M".
12. Click Sally's **Introduction** cell: a window "Sally Student: Introduction" with "Why it is locked for Sally Student:" and the in-order sentence. Close. Click Sam's **Quiz sheet** cell: "· Not for them" and "This item is only for some groups or students; this student does not see it."
13. Click Sally's **Video site** cell > **Excuse**: "The student is excused for this item."; the cell shows "– Excused (by a teacher)", and Sally's Introduction cell is no longer Locked. Sally's page: Video site "Excused by your teacher", Introduction opens. Back on the grid: Video site cell > **Remove the teacher's change**: back to "Not started", Introduction locked again.
14. "Show": **Group A** lists Sally and Sam. The class list has only 7A Maths: Tom teaches only 7A, and a teacher sees only the classes they teach (8B is Tina's, 9C is Theo's). *(Corrected after the run; the first text wrongly expected 8B and 9C.)*

## Sally: going through
15. Sally opens Video site (new tab), back: Introduction is open and shows **Mark as done**; Notes is still locked. Open Introduction and close it: still "Opened", Notes still locked (its rule is "marked done"). **Mark as done**: "✓ Done", Notes opens (it said "Opens after “Introduction” …" until then). Open Notes: "Opened". Week 2 is no longer locked and Quiz sheet opens. My courses: "N of N done" for the opened items.
16. Sam > Forces: Week 2 shows no Quiz sheet (it is only for Sally).

## Other people
17. Theo > Forces > Students' progress: only 9C History; the note "You can look at this grid; only an editor …"; clicking a cell shows no Excuse / Mark as done buttons.
18. Carla > Forces > Students' progress: the same, read only.

## Covered by tests, skip
- Lesson rules (completed, passed, minimum score) and lesson conditions (passed, not passed, score at least / at most): the only lesson in Forces is a draft without licences. Tests: backend `test_rules.py`.

## Language, phone, themes
19. French: Rules window ("Règles", "Terminé quand", "Ajouter une condition", "Seulement pour"), padlock "Verrouillé", the grid ("Progression des élèves", "Dispenser", "Pourquoi c'est verrouillé pour …"). No English left in these parts.
20. Both themes: the padlock and statuses show an icon AND a word; the grid cells are readable. Phone width (375 px, the owner, Chrome F12 phone view): the grid scrolls sideways, the Rules window fits and scrolls, every button can be reached.

Report: `# | OK / Failed / Partly / Not reached | What I saw | Screenshot`. Items 1-2 are for the owner (terminal).

## Results (2026-12-19)
- Owner, items 1-2: OK (branch work/group-7c-progress, database 0010 head; the compose command must run from the project folder, not frontend).
- Tester, items 3-13 and 15-19: OK.
- 14: Partly. Group A filter OK. The class list showed only 7A Maths, not 8B and 9C. **Not a bug:** Tom teaches only 7A; 8B is Tina's and 9C is Theo's, and a teacher sees only their own classes' students (Theo saw only 9C, Carla saw 7A and 8B, as expected). The test list was wrong and is corrected above.
- 20: OK for both themes. The tester skipped phone width; that is the owner's check (still to do).
- Note on 7: the refusal text showed below the visible part of the window in the tester's tool; they read it from the page text. Not an app bug.
- The tester removed the temporary conditions used for 19-20; Quiz sheet is back to "Only for: Sally Student".
- Owner, item 20 phone width (375 px): OK; the grid scrolls sideways as expected. **7c testing complete.**
