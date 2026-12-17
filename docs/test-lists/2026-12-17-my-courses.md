# Dev test list: group 6b (students: My courses)

Branch `work/group-6b-students` (on top of main with 6a). No migration. Check first:
1. The laptop is on this branch: `git branch --show-current` says `work/group-6b-students`.
2. Signed in as Sam, the top menu shows **My courses**.

Use http://127.0.0.1:5173.

Accounts (School A): Sam Student, Sally Student (both in class **7A Maths**), Alice Admin, Tom Teacher, Carla Coordinator, you (owner). Passwords: .local/dev-logins.txt.
**Sam's password there no longer works.** Before you start, set a new one (you type it, nothing is shown):
`docker compose -f docker-compose.dev.yml exec api python .local/reset_password.py sam.student@seed.example.test`
Data: Capacitors is granted to School A (live). **Sam already has a licence** (given on 2026-12-17 for my check) and has finished it once, so his card starts as **Completed**. Sally has no licence yet.

## Sam: My courses
1. **My courses**: title "My courses", one card "Chapter 13: Capacitors – Course" with a **Completed** badge (tick icon + word), "1 of 1 done · 0 min" (my check was 25 seconds), "Last opened <today>", and a button **Open again**.
2. Click **Open again**: the window title is the course name only. It says "Your progress is saved as you go." There is **no** "Version" and **no** word "test". The lesson opens and resumes.
3. Go to section II, then **Close**. The card still says Completed (a finished course stays finished) and "Last opened" is now.
4. Narration plays and section changes work as in 6a; nothing is refused: as the owner, the course page card **Records the platform refused** shows no new line (the 4 old ones stay).

## Sally: from nothing to Continue
5. As **Sally**: My courses says "You have no course yet. Your school gives you courses, often through your class."
6. As **Alice**: Our content > Capacitors > **Licences** > Students > search "sally" > **Give a licence**.
7. As **Sally** (reload): the card shows **Not started** (circle icon), "0 of 1 done · 0 min" and **Open**.
8. **Open**, start the lesson, go to section II, **Close**: the badge is **In progress** (clock icon) and the button is now **Continue**.
9. **Continue**: the lesson comes back at section II (or offers to continue there).

## Waiting, ended, not available
10. As **Alice**: Licences > end Sally's licence ("End the licence", confirm). As **Sally**: the card stays, with "In progress" and "You no longer have this course. Your work is kept." and **no button**.
11. Give Sally a licence again (as Alice): her card shows **In progress** and **Continue**; Continue brings back the SAME place (the old work continues).
12. Waiting (optional, needs seats): as the owner set Student seats to the number already used, then as Alice license class **7A Maths**: a student without a seat sees "Waiting for a free place (number 1 in line)…" and no button. Set the seats back to empty afterwards.
13. As the owner: Change dates on School A's Capacitors grant so it **ended yesterday**. Sam: "Not available now. Ask your teacher." and no button. Put the end date back (or empty) afterwards.

## Others
14. As **Alice**, **Tom** and **Carla**: no **My courses** link. Typing http://127.0.0.1:5173/my-courses shows the "not allowed" page, never a course.
15. As **you (owner)** with School A chosen: no My courses link.

## Look and language
16. French (Sam): "Mes cours", "Ouvrir à nouveau", "Continuer", "Votre progression est enregistrée au fur et à mesure.", badge "Terminé" / "En cours".
17. Phone width (375 px) and the Slate theme: the cards are readable; the badge shows the icon and the word; Open / Continue work with Tab and Enter; closing the window returns focus to the button.
18. Arabic: these screens show English until the Arabic review, skip.

Covered by tests, skip: a student of another school gets "not found"; a waiting or ended student cannot open by calling the server directly; a course with two activities opens the next one not done and lists each with its own Open; a student's launch is never a test and adds no history line; the school admin's own test never touches a student's progress; a retired course is "not available".

## Report
`# | Result (OK / Failed / Partly / Not reached) | What I saw | Screenshot`
