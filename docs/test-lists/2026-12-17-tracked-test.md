# Dev test list: group 6a (LRS, tracked test launch)

Branch `work/group-6a-launch` (on top of main with 5a-5d). **Migration 0007** (already applied on the dev database 2026-12-17). Check first:
1. The laptop is on this branch: `git branch --show-current` says `work/group-6a-launch`.
2. These containers run: `docker compose -f docker-compose.dev.yml ps` lists db, redis, api, content and **lrs** as running.
3. http://127.0.0.1:8080/xapi/about shows `{"version":["2.0.0","1.0.3"]}`.
4. Signed in as Alice, **Our content** shows a **Test (tracked)** button.

Use http://127.0.0.1:5173.

Accounts (School A): you (owner), Alice Admin (school admin), Tom Teacher (has a teacher licence from the 5d run), Tina Teacher (no licence), Sam Student, Carla Coordinator. Passwords: .local/dev-logins.txt (reset from People if one no longer works).
Data: the Capacitors course with a **live** grant to School A. The 5c retest revoked it, so as the owner **grant it again** (Content > the course > Grant to a school > School A, seats empty) before you start.

## School admin (Alice): a tracked test
1. **Our content**: a new column **Your test** says "No tracked test yet."; the actions show Preview, **Test (tracked)** and Licences.
2. Click **Test (tracked)**: the window title is "Tracked test: <course>" and it says "Tracked test: everything the lesson sends is recorded, marked as a test. It never counts in any progress." The lesson opens and the narration choice appears.
3. Start the lesson, go to section II with the section menu, then close the window with **Close**. The row now shows **In progress** and "Your test · 0 of 1 done · 0 min" (the minutes appear only after the lesson says it ended).
4. Click **Test (tracked)** again: the lesson **resumes** where you left it (section II, or it offers to continue).
5. Let all 7 sections play to the end (about 40 minutes; the dot under each section turns "visited"), then use the lesson's own exit or end. The window **closes by itself**. The row shows **Completed** and "Your test · 1 of 1 done · <minutes> min". (No time for this? Mark "Not reached" and do item 6.)
6. **Start my test again**: message "Your test starts from zero next time. The old one is kept."; the row says "No tracked test yet." A new Test (tracked) starts at the beginning (no resume).

## Others
7. As **Tom** (teacher with a licence): Test (tracked) works the same, and his "Your test" shows only HIS test, not Alice's.
8. As **Tina** (no licence): Our content still says "You have no course yet…", so there is nothing to test.
9. **Carla** and **Sam**: no Our content, no Test button (as before). Students launch in 6b.

## Owner: course page
10. **Content** > Capacitors: each version has **Test (tracked)** next to Preview. A new line under "Versions" shows your own test ("No tracked test yet." or its status); Alice's and Tom's tests are not shown there.
11. Test (tracked) on version 1, close it: your line shows In progress; **History** has "Tracked test opened (no school)". Alice's test shows in History as "Tracked test opened (School A)".
12. A new card **Records the platform refused** says "Nothing refused." (Capacitors sent nothing against the rules in my check.) If a lesson ever breaks a rule, a row shows the version, activity, problem in words, how many times, and when.

## Safety (quick checks)
13. In a Test, right-click the lesson > Inspect is not needed: just check that the address of the lesson window is `127.0.0.1:8100` (the content server), never `5173`.
14. Open http://127.0.0.1:8000/api/xapi/statements in a browser tab: plain "Not Found" (the gateway answers only the content server).
15. LRS admin page http://127.0.0.1:8080/admin: sign in with the LRS_ADMIN_USER / LRS_ADMIN_PASSWORD lines of your .env (read them yourself, do not paste them anywhere). The statements browser lists your tests; the "actor" is a random id, **never a name or an email**.

## Look and language
16. French (Alice): "Test (suivi)", window "Test suivi : <cours>", column "Votre test", "Pas encore de test suivi.", "Recommencer mon test"; owner card "Enregistrements refusés par la plateforme".
17. Phone width (375 px) and the Slate theme: Our content and the course page stay readable; the status badge has words (not only a colour); Test, Close and Start my test again work with Tab and Enter; closing the window returns focus to the page.
18. Arabic: these screens show English until the Arabic review, skip.

Covered by tests, skip: the 20 cmi5 refusal rules (before initialized, completed twice, wrong person, other course, after terminated, passed below the pass mark, ...), the one-time fetch (second use refused), a lesson cannot read statements or another person's resume, a new launch closes the old one as abandoned, launches older than 3 hours closed every hour, the LRS down gives "tracking not available" and nothing half made, graded lessons keep the best score, the official ADL LRS test (1365 of 1365 passed).

## Report
`# | Result (OK / Failed / Partly / Not reached) | What I saw | Screenshot`
