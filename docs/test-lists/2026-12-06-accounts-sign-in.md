# Dev test list — group 2: accounts and sign-in (2026-12-06)

Before you start: fill SECRET_KEY, OWNER_EMAIL and OWNER_PASSWORD in your local .env (never share them), then see README "Run group 2".
Do NOT start the api until you have approved docs/migrations-sql/0001_initial_accounts_schema.sql (it runs the migration).

1. Open http://127.0.0.1:5173/login. Expect: sign-in page with language and theme buttons.
2. Press Sign in with both fields empty. Expect: a red message asking for email/username and password.
3. Type a wrong password. Expect: "not correct" message (no technical text).
4. Sign in as the owner. Expect: "Welcome, ..." page and a "Users" link in the header.
5. Users -> create a teacher (first name, last name, email). Expect: a dialog with a temporary password, shown once; the table shows role "Teacher". Close the dialog; the password is not shown again.
6. Create a student without email. Expect: sign-in shown as first.last username, and My account shows "No email".
7. Sign out, sign in as the teacher with the temporary password. Expect: forced "Choose your own password" page; other pages send you back to it.
8. Try a 5-character new password. Expect: message about at least 10 characters. Try two different passwords. Expect: "not the same".
9. Choose a good password. Expect: welcome page; the Users link is NOT shown; typing /admin/users shows "Not allowed".
10. My account (click your name): teacher can edit the name; sign in as the student: name fields are locked with a note.
11. As owner: Reset password for the teacher, then Turn off the teacher. Expect: teacher cannot sign in (clear message).
12. Wrong password about 10-11 times for one account (the limit is 10 failed tries). Expect: "Too many attempts" message.
13. Parent link: on the Users page, press "Link a child" on a parent row, pick a student, Link. The child appears under the parent with an Unlink button. Linking the same child again, or a non-student, gives a clear message. Sign in as that parent: the welcome page says Parent; /api parent surface lists only that child.
14. Phone width (375 px): sign-in, welcome, Users table (scrolls sideways) all usable.
15. Switch Paper/Slate and English/French/Arabic on the sign-in page. Expect: no broken layout; Arabic right-to-left, marked (preview); untranslated Arabic strings show English.
16. Check that no password appears in the page address, in docker logs, or in the browser console. (Claude scanned the api docker logs and the Vite output on 2026-12-06 after the owner's test: no password, token, cookie or temporary-password pattern; only request lines such as "POST /api/auth/change-password 200". Browser console: owner to glance.)
19. Create form: the role starts on "Choose a role" and Create is disabled until one is chosen. The "Leave empty for a student" hint shows only when Student is chosen.
20. Users table: the headers line up with their columns (Actions included); there is no "Link a child" button on a row whose only role is Student. My account: Email, Username and Role values line up with the fields above.
17. Several sessions: sign in as the teacher in two browsers. Expect: both keep working. Sign in as the student in two browsers. Expect: the first one is signed out with a "signed in somewhere else" style message (401).
18. Create a parent (Users, role Parent): the table shows "No role yet" until a child is linked (use "Link a child" on the Users page); after linking, My account shows "Parent". A teacher who is linked as a parent shows "Teacher, Parent".
