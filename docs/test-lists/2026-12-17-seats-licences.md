# Dev test list: group 5d (seats and licences)

Branch `work/reuse-5d-seats` (on top of 5c). **Migration 0006** (already applied on the dev database 2026-12-17). Check first: the laptop is on this branch (`git branch --show-current` says `work/reuse-5d-seats`) and **Our content** shows a **Seats** column when signed in as Alice. Use http://127.0.0.1:5173.

Accounts (School A): you (owner), Alice Admin (school admin), Tom Teacher, Tina Teacher, Sam Student and Sally Student (both in class **7A Maths**; Sally is also in **8B Science**), Carla Coordinator. Passwords: .local/dev-logins.txt (if Alice's no longer works, reset it from People as the owner).
Data: your course granted to School A (5b list item 4). Existing grants have empty seats = unlimited.

## Owner: seats (numbers only)
1. **Content** > your course > Schools: a new **Seats** column shows "Students: 0 (unlimited)" and "Teachers: 0 (unlimited)" for School A.
2. **Change seats** on School A: set Student seats **1**, Teacher seats **1**, **Save the seats**. Message "The seats for School A are saved."; the column shows "Students: 0 / 1", "Teachers: 0 / 1". History: "Seats changed for School A".
3. In Change seats type **2.5** or **-1**: "Enter a whole number from 0 to 100000, or leave the field empty for unlimited." Nothing is saved.
4. **Grant to a school** (to School B, if it does not have the course): the dialog has Student seats and Teacher seats; leave them empty: School B shows "(unlimited)".
5. As the owner choose **School A** in the header > **Our content**: you see the seat numbers but **no Licences link** and no names anywhere.

## School admin (Alice): Licences page
6. **Our content**: the course shows "Students: 0 / 1", "Teachers: 0 / 1" and a **Licences** link. Click it: title "Licences: <course>", counters "0 used of 1".
7. **Teachers** tab > search "tom" > **Give a licence**: "Tom Teacher has a licence." He is listed as "By hand", "Has a seat"; counter "1 used of 1".
8. Search "tina" > Give a licence: red message "No seat is free. End a licence or ask the platform for more seats."
9. **Classes** tab: the list offers your live classes with their student counts (archived classes are not offered). Choose **7A Maths** > **License the class**: "The class 7A Maths is licensed."
10. **Students** tab: Sam and Sally are listed "With the class 7A Maths"; one "Has a seat", the other "Waiting, number 1". Counter "1 used of 1 · 1 waiting". Neither row has an End button (text: "Remove the student from the class, or turn the class licence off.").
11. Open **Classes** (main menu) > **7A Maths**: line "Licensed for: <course> (1 student waiting for a seat)".
12. In 7A Maths, **Remove** the student who has the seat: back on the Licences page, the waiting student now "Has a seat"; the removed one is in **Ended licences** with "Left the class 7A Maths". Add them back to 7A: the message says "No seat was free for <course>: <name> is on the waiting line and gets the next free seat."
13. Licences > Classes > **Turn off** on 7A Maths: a dialog says the students lose the course and their history is kept; confirm. Students tab: "No one yet."; Ended licences show "Licence of the class 7A Maths turned off".
14. Students tab > search "sam" > Give a licence, then **End the licence** > confirm: "The licence of Sam Student has ended."

## Seat reduction notice
15. Make sure Sam has a student licence (item 14 again, without ending it). As the owner, Change seats on School A: Student seats **0**. Before saving, the dialog warns "1 student licence will end (the newest)" and "The school admin gets a notice with their names". Save.
16. As Alice, **Our content**: a yellow notice "<course>: fewer seats since <date>", "1 student licence ended (the newest).", with **Sam Student**. Same notice on the Licences page. **Dismiss**: it is gone on both pages and stays gone after a reload.

## Teachers and others
17. As **Tom** (has a teacher licence): Our content lists the course with Preview, no Seats column, no Licences link.
18. As **Tina** (no licence): Our content says "You have no course yet. Your school admin gives teachers a licence for each course."
19. As Tom open `http://127.0.0.1:5173/our-content/<course id>/licences` (copy the id from Alice's address bar): "Not allowed". Carla and Sam: no Our content (as in 5b).
20. As Sam (student) open 7A Maths from My classes: no "Licensed for" line.

## Look and language
21. French (Alice): Licences page title "Licences : <course>", tabs Élèves / Enseignants / Classes, "En attente, numéro 1". Owner's dialog "Modifier les places".
22. Phone width (375 px) and the Slate theme: the Licences page and the notice are readable; the tabs and buttons can be reached with Tab and used with Enter / arrow keys; each confirm dialog returns focus after closing.
23. Arabic: covered by the fallback (these screens show English until the Arabic review), skip.

Covered by tests, skip: two admins giving the last seat at the same moment (only one gets it), the import adding students to a licensed class, approving a join request into a licensed class, archiving a licensed class, removing someone's Student role, revoking the grant ends every licence, another school's admin gets "not found".

## Report
`# | Result (OK / Failed / Partly / Not reached) | What I saw | Screenshot`
