# Dev test list: group 7b (groups, giving a course, the student's course page)

Branch `work/group-7b-groups`. **Migration 0010** (four new tables). Check first:
1. `git branch --show-current` says `work/group-7b-groups`.
2. `docker compose -f docker-compose.dev.yml exec api alembic current` says `0010 (head)`.
3. Reload the page with Ctrl+F5. Signed in as Tom Teacher, the class page of **7A Maths** shows a **Groups** card.

Use http://127.0.0.1:5173. Accounts (School A): Tom Teacher (teaches 7A Maths), Tina Teacher (teaches 8B Science), Alice Admin, Carla Coordinator (looks after Tom and Tina), Sam Student and Sally Student (both in 7A Maths), you (owner). Passwords: .local/dev-logins.txt (do not paste passwords into your report). The course "Forces" is the one made in the 7a test; it must be **Published** with at least one published section holding a published page, a link and the PDF (publish them in the builder if needed).

## Tom: groups in 7A Maths
4. **Classes** > **7A Maths**: a **Groups** card with "No group yet." and three buttons: **New group**, **Split at random**, **Copy groups from another class**.
5. **New group**: name "Group A", tick **Sam Student** and **Sally Student** > **Save**: "The group was made."; the card shows "Group A", "2 students", "Sally Student, Sam Student".
6. **New group** again, name "group a" > **Save**: "This class already has a group with this name." The dialog stays open. Cancel.
7. **Split at random**: number of groups 3, name "Team" > **Make the groups**: Team 1, Team 2, Team 3. Every student of the class is in exactly one Team, and the sizes differ by one at most (9 students: 3, 3, 3).
8. Group A > **Actions** > **Change**: tick "Show the group's name to its students" > **Save**: Group A shows the tag "Name shown to its students" (eye icon and words).
9. Team 3 > **Actions** > **Archive**: it disappears. Tick **Show archived groups**: Team 3 is back with the tag "Archived"; **Actions** > **Restore**: it is live again.
10. **Copy groups from another class**: "You teach no other class." (Tom teaches only 7A Maths.) Cancel.

## Tom: give "Forces"
11. **Courses** > **Forces**. Under the sections, a **Given to** card: "Not given to anyone yet." and **Give to a class**.
12. **Give to a class**: the class list holds only **7A Maths**. Untick "The whole class..." and click **Give the course** without ticking anything: "Choose the whole class, or at least one group or student." Nothing is saved.
13. Tick **Group A** and the student **Pwa Sametest**; "Until": tomorrow 08:00; keep "Students can still open it, read only" > **Give the course**: "The course was given." Two rows: "7A Maths | Group: Group A | until <date>, then read only | ● Open" and the same for "Student: Pwa Sametest". Above: "It reaches 3 students now."
14. Row of Pwa Sametest > **Actions** > **Change the dates**: "Available from" a date next week > **Save**: the row says "◷ Opens later".
15. Same row > **Actions** > **Take back**: "7A Maths, Student: Pwa Sametest will no longer get this course. What the students did is kept." > **Yes, take it back**: "Taken back.", the row is gone, "It reaches 2 students now."
16. Back to **Courses**: the column **Given to** says "7A Maths" for Forces; other courses say "Not given yet".
17. Only if Forces has a lesson from Our content: a note "N of M students have no licence for <course>. Giving the course does not give licences: ask your school admin." (If it has none, write "no lesson item".)

## Sam: the course page
18. Sam > **My courses**: a heading **From your teachers** with "Forces", "0 of N done" (N = published pages, files and links).
19. Click **Forces**: the published sections and items only (no draft). Each item shows its kind, its title and "○ Not opened".
20. **Open** the page, close it: the item now shows "◐ Opened". Click **Mark as done**: "\"<title>\" is marked as done.", the item shows "✓ Done" and its Mark as done button is gone. Back on My courses: "1 of N done".
21. **Open** the link > **Open the link in a new tab**: the site opens in a new tab. Close the window: the link shows "Opened".
22. **Open** the PDF: it opens in a new tab as in 7a; the item shows "Opened".
23. Only if there is a lesson item: without a licence it says "You have no place for this lesson yet." and its **Open** button is greyed out. (Skip if none.)
24. Sam > **My classes** > **7A Maths**: "Your groups: Group A" (the visible one; the Team names are NOT shown).

## Live groups, dates, delete
25. Tom removes **Sally Student** from Group A (Actions > Change > untick > Save). Sally > **My courses**: no "From your teachers" any more. Tom ticks her again: she has Forces again.
26. Tom > Forces > Group A row > **Change the dates**: "Available from" empty, "Until" yesterday > Save: the row says "◐ Read only". Sam opens Forces: the note "This course is closed: you can still read it, but nothing you do is recorded." and no Mark as done button; the page still opens.
27. Same row > Change the dates > after the closing date "Closed" > Save. Sam > My courses: Forces is gone. Set "Until" empty again > Save: Sam has it again.
28. Tom > Forces > the page Sam opened > **Delete**: "Students have already opened it, so it cannot be deleted. Hide it instead (their work is kept)."

## Other people
29. Tina > **Courses**: Forces is NOT listed. Alice > Forces > **Give to a class**: every class of the school is listed; give it to **8B Science**, whole class. Tina > **Courses**: Forces is listed, "read only", Given to "7A Maths, 8B Science"; she sees the Given-to card with no Actions and no "Give to a class" button.
30. Carla > Classes > 7A Maths: the Groups card with the groups, but no buttons and no Actions.

## Language, phone, themes
31. Switch to French on Tom's Forces page and on 7A Maths: "Donné à", "Donner à une classe", "Groupes", "Répartir au hasard"; Sam's page: "De vos enseignants", "Marquer comme terminé". No English left in these cards.
32. Phone width (375 px): the Given-to table scrolls sideways, the Give dialog and the group dialog fit, every button can be reached. Theme button: both themes readable (tags show icon AND word).

Report: `# | OK / Failed / Partly / Not reached | What I saw | Screenshot`. Items 1-2 are for the owner (terminal).

## Tester run 2026-12-19: items 3-27, 29, 30 OK; 28 and 31 Partly (no bug)
- 28: Tina is a CO-EDITOR of Forces (added in the 7a test), so she rightly saw and edited it and could give it to her own class 8B Science. The read-only case is a teacher who is NOT an editor: retest R1 with Theo.
- 31: the tester's browser cannot go below about 850 px wide: phone width is R2, for the owner.
- 22: the lesson item is a draft, so students do not see it (correct). 16: the licence warning also counts lesson items that are still drafts (on purpose: the teacher is warned before publishing).
- Note: the tester reset Sam's and Sally's passwords during the run (through Tom); .local/dev-logins.txt is out of date for them.

## Retest (2026-12-19)
R1. Alice > Forces > **Give to a class** > **9C History**, whole class > Give. Theo Teacher (teaches 9C History, not an editor) > **Courses**: Forces is listed with "read only" and Given to "7A Maths, 8B Science, 9C History". On its page: no Publish / Hide button, no Add section, no "Give to a class", no Actions in the Given-to table.
R2. (owner, Chrome) Open Tom's Forces page, press F12, click the phone icon (device toolbar), choose a 375 px wide phone: the Given-to table scrolls sideways, "Give to a class" opens a window that fits, every button can be reached. Same on the class page 7A Maths (Groups card, New group window) and on Sam's course page.
- R2 (owner, 2026-12-19, Chrome phone view): OK, every button can be reached. Remark: on some pages wide tables (e.g. the class roster with "Reset password") must be scrolled sideways to see the last buttons. Possible later improvement: show rows as cards on phones.
- R1 (tester, 2026-12-19): OK. Theo (teaches 9C History, not an editor) sees Forces "read only", Given to "7A Maths, 8B Science, 9C History"; no Publish / Hide, no Add section, no Give to a class, no Actions. His "More" menu has only "Make a copy" (a read-only teacher may copy a course into their own new draft).
