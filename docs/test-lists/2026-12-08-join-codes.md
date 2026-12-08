# Dev test list: group 4b (join codes, requests, approval)

Migration 0004 (approved SQL, docs/migrations-sql/0004_join_codes.sql) is applied to the dev DB and the data re-seeded. Use http://127.0.0.1:5173.
Logins (temporary passwords) are in `.local/dev-logins.txt`. All names are invented.
The seed made: a live code **JNQP9C22** for 9C History (Theo's class, no students; 7 days, 10 uses, unused) and a waiting request from Sam Student for 8B Science.

## Teacher (Theo Teacher) and school admin (Alice Admin)
1. As Theo open 9C History: below the student list there are two cards, "Join requests" ("No one is waiting...") and "Join codes" showing JNQP9C22 as "Active", "Used 0 of 10", its expiry date, with Copy and Revoke.
2. Make a code: 3 days, 20 uses. A new 8-character code appears at the top. Click Copy: the button says "Copied" and pasting elsewhere gives the code. Make another with Number of uses empty: shows "Used 0 of ∞".
3. Days 0 or 100, or uses 0: a red message "Days must be 1 to 90...", nothing is created.
4. Revoke the new code: its state becomes "Revoked" in words and the Copy and Revoke buttons go away.
5. Classes list: 8B Science shows "1 waiting" (for Alice, and for Tina, its teacher; not for Theo, who does not teach it).
6. As Tina (teacher of 8B Science) open it: Join requests (1) shows Sam Student with the time. Approve Sam: "Sam Student is now in the class.", the list empties and the student table gains Sam, the count goes up.

## Student (Sam Student, Stan Student of School B)
7. Header shows "Join a class" (and My classes has a link to it). Type `jnqp 9c22` in lower case with a space in the middle: "Request sent for 9C History. Waiting for your teacher." The code box empties. Under "Waiting for your teacher", 9C History is listed with Withdraw. (Sam's request for 8B Science was already waiting from the seed: approve or refuse it as Tina first if you like.)
8. As Theo: 9C History, Join requests (1) has Sam. Approve. As Sam: My classes now lists 9C History as well as 7A Maths. Typing the code again says "You are already in 9C History."
9. As Sally (student): use the same code, then as Theo choose Refuse for her: "Sally Student was refused." Sally uses the code again: "This code is not valid." (a refusal stands). Theo can still add Sally by hand with "Add students".
10. Withdraw (a waiting request shows "Waiting for your teacher" with a Withdraw button): as Sam (before Theo approves, so do this before item 8) click Withdraw: "Your request ... was withdrawn." and the request disappears from Theo's list. Sam may ask again with the code.
10d. Accurate messages (round 2): as Sam, ask for 9C History with the code, then type the SAME code again: "You have already asked to join 9C History. Waiting for your teacher." (never "Request sent" the second time). Do the same after Theo revokes the code, and after Theo approves you ("You are already in 9C History."): still accurate, never "not valid".
10e. Added by hand: as Theo refuse Sally's request, then add her with "Add students". On her "Join a class" the row reads "Added by your teacher" (with "Open the class"), not "Approved". A request approved with the Approve button still reads "Approved".
10f. Uses count once per student per code: make a code with 2 uses. As Sam ask, Withdraw, ask again, Withdraw, ask again: Theo's code line says "Used 1 of 2". Sally asks: "Used 2 of 2". A student who never used it (Stan's twin, or any new one) gets "not valid", but Sam, who already used it, can still ask again without it counting twice.
10b. Your requests: on "Join a class" each request is listed with its state in words: "Waiting for your teacher" (Withdraw), "Refused" (no buttons), "Approved" (button "Open the class"). Sam, after Theo approves, sees 9C History as Approved and the button opens the class. A class you were added to by hand is not in this list.
10c. The CODE decides the school: ask the owner to make Sam a student of School B too (Edit roles, All people), and give Bob a code for B1 Maths. With the header on School A, Sam types Bob's code: the request is made in School B (the list names "School B"), and after Bob approves, "Open the class" switches the header to School B. A student who is only in School A typing a School B code gets "This code is not valid."
11. Bad codes: type `ZZZZZZZZ`, `abc`, a code Theo revoked, an expired code: ALL give exactly "This code is not valid." Stan (School B) typing JNQP9C22 gets the same message.
12. Throttle: type a wrong code about 11 times in a row as one student: "Too many tries. Please wait a few minutes and try again." Even the right code waits. Another student is not blocked; signing in still works.
13. A student who also teaches or is only a coordinator/parent has no "Join a class" page; a teacher typing the code address gets nothing useful (the page is for students).
14. As Alice, archive 9C History: its codes stop working ("not valid") and Approve is greyed out; refusing still works. Bring it back.

## Coordinator (Carla Coordinator)
15. Open 7A Maths and 8B Science (and look at her Classes list): no Join requests or Join codes cards at all (read only), and no "waiting" badge in her Classes list.

## French
16. Switch to Français: "Rejoindre une classe", "Codes d'inscription", "Demandes d'inscription", the states "Actif / Expiré / Épuisé / Révoqué", "Ce code n'est pas valide." Arabic shows English.

## Keyboard and screen reader
17. Everything above works with the keyboard only; each button names its person or code ("Approve Sam Student", "Copy code ...", "Revoke code ..."); the state of a code is written, never colour alone; the code itself reads left to right even in Arabic.

## Logs
18. After testing, Claude scans the api logs: no code, no password, no token (the code travels only in the request body).
