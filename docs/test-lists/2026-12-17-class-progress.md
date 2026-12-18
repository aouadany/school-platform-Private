# Dev test list: group 6c (class Progress, rebuild tool, cmi5 fixes from the ADL test suite)

Branch `work/group-6c-progress` (on top of main with 6a and 6b). **Migration 0008** (4 new columns). Check first:
1. The laptop is on this branch: `git branch --show-current` says `work/group-6c-progress`.
2. The database has the migration: `docker compose -f docker-compose.dev.yml exec api alembic current` says `0008 (head)`.

Use http://127.0.0.1:5173. Accounts (School A): Alice Admin, Tom Teacher (teaches **7A Maths**), Tina Teacher (teaches 8B Science, not 7A), Carla Coordinator (coordinates Tom and Tina), Sam Student, Sally Student, you (owner). Passwords: .local/dev-logins.txt (Sam's, Tina's and Carla's were reset in earlier tests: use the ones you set).

Data: Sam has a live Capacitors licence and finished it. Sally's licence depends on what you did in the 6b test.

**Good to know:** the platform now gives each lesson its own activity id (a cmi5 rule). A lesson's saved place from BEFORE this change was kept under the old id, so "Continue" on an old registration starts from the beginning of the lesson once. That only affects laptop data (no production yet). Progress and "Completed" are kept.

## Class Progress (step 1)
3. As **Alice**: Classes > **7A Maths**: a **Progress** link. Click it: title "Progress: 7A Maths", the line "Each student's own progress in the courses of this class. Tests by staff never count here.", and a table with a caption "<n> students, <m> courses".
4. One row per student of the class, one column per course (Capacitors). **Sam**: the badge **Completed** (tick icon + word), "1 of 1 done · <n> min" and "Last opened <date>".
5. A student with no licence for the course shows **No licence** (text, not only a colour). If Sally's licence was ended in the 6b test: **Licence ended**.
6. As **Alice**: Our content > Capacitors > **Test (tracked)**, open and close it. Back on 7A's Progress: nothing changed (staff tests never count).
7. As **Sally** (with a live licence): My courses > Open Capacitors, go to section II, Close. As **Alice**, reload 7A's Progress: Sally shows **In progress**, "0 of 1 done" and today's date.
8. **Tom** (teaches 7A) and **Carla** (coordinates Tom): the Progress link and page show the same table.
9. **Tina** (does not teach 7A): open 7A's Progress address (copy it from Alice's address bar): the "not found" page, never the table. **Sam**: the "not allowed" page.
10. Keyboard: Tab reaches the table box (a visible focus ring); the arrow keys scroll it sideways when it is wider than the screen.
11. Phone width (375 px) and the Slate theme: the table scrolls sideways inside its box; the student names stay readable.
12. French: "Progression : 7A Maths", "Retour à la classe", badges "Terminé" / "En cours", "Pas de licence".

## Rebuild progress (step 2), you run it, it changes nothing
13. In PowerShell, in the project folder:
    `docker compose -f docker-compose.dev.yml exec api python -m app.rebuild_progress`
    It ends with "<n> registrations checked, 1 would change. DRY RUN: nothing was written (add --apply to write)." The one line that starts with CHANGED is a "test" line (an ADL test course from my run; explained in the PR). Do NOT add --apply.

## cmi5 fixes (step 3, the ADL test suite)
14. As **Alice**: Our content > Capacitors > **Start my test again**, then **Test (tracked)**. Play EVERY section, 1 to 7, to its end. Do NOT press the skip / Next button while a section is still playing: a section counts only when its own narration has finished (the bar under the picture is full and the Next button pulses); only then press Next. Skipping makes the % go up (it counts sections opened) but the section does not count. The whole lesson takes about 30-40 minutes. After section 7 has finished, Close. The test status says **Completed**.
15. As the owner: Capacitors course page, card **Records the platform refused**: no new line from today's runs (old lines may stay).
16. As **Sam**: My courses > Capacitors > **Open again**: the lesson opens (from the start, see "Good to know"), Close: still **Completed**.
17. Upload checks for the new package rules (block / objective ids, reserved launch names): covered by tests, skip.
18. The ADL suite itself (CATAPULT): I ran it, results in the PR text, skip.

Arabic: these screens show English until the Arabic review, skip.

Report: `# | Result (OK / Failed / Partly / Not reached) | What I saw | Screenshot`
