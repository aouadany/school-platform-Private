# Dev test list: group 5b (course page, versions, grants, "Our content")

Branch `work/reuse-5b-grants` (on top of 5a). **No migration**: the tables came with 0005, already applied on dev. Use http://127.0.0.1:5173. Logins of the demo people are in `.local/dev-logins.txt`; the owner uses their own login. Use your real course (the one you published in 5a). Nothing here opens the lesson: that is 5c.

## Owner: the course page
1. **Content**: the course list has a new column "Schools" ("0 schools now"). The course title is a link. Click it: the course page opens with the course id, "Title and tags", "Status", "Versions", "Schools", "History".
2. Title and tags: type a Subject (for example Physics), Grade (G11), Chapter (13), click **Save**: "Saved." Reload the page: the values stay. Clear Chapter and Save: it is empty after reload. An empty Title cannot be saved.
3. Versions: the published version has **Withdraw**, every other version has **Publish**. History lists "Version 1 published" (and "uploaded").

## Owner: grants
4. **Grant to a school**: choose School A, keep the first day (today), leave the last day empty, **Grant**. "The course is granted." The Schools table shows School A, today, "No end", "Available now". The course list on Content says "1 school now". History: "Granted to School A".
5. Grant again: School A is no longer in the school list (it already has the course).
6. **Change dates** for School A: the dialog shows the current days. Set a last day BEFORE the first day and save: red message "The last day must be on or after the first day." Set a last day in 2 weeks: saved; the table shows that day under "Last day".
7. Set the first day to next week: state "Starts <date>" (not available yet). Set it back to today: "Available now".
8. **Grant to a school**: School B, first day next month. Its state is "Starts <date>". **Revoke** School B: the dialog says School B stops seeing the course at once; confirm. The row stays with "Revoked <date>", and **Grant to a school** offers School B again.
9. As **School A's admin (Alice)** and **a School A teacher (Tom)**: the header has **Our content**. It lists your course with its tags and "Until <the last day>". As **Bob (School B admin)**: "Your school has no course yet."
10. As **Carla (coordinator)** and **Sam (student)**: no "Our content" link; typing /our-content shows "Not allowed".

## Owner: versions and status reach the schools
11. Upload the same package again and **Save as a draft** (version 2). On the course page click **Publish** on version 2: the dialog says how many schools use the course now; confirm. Version 2 is "Published", version 1 "Withdrawn". As Tom, Our content still shows the course.
12. **Publish** version 1 again (going back): it works; version 2 becomes "Withdrawn".
13. **Withdraw** the published version: the course disappears from Tom's Our content. Publish it again: it comes back.
14. **Retire this course** (confirm): the badge "Retired" shows, **Grant to a school** is greyed, Tom's list is empty. **Make it active again**: Tom sees it again (the grant was kept).
15. History shows every step above with who did it and when.

## Everyone
16. French: switch to Français on the course page and on Nos contenus: every label, state and message is French.
17. Keyboard only: every dialog (Grant, Change dates, the confirmations) opens with Enter, keeps Tab inside, closes with Escape, and focus returns to the button that opened it.
18. The owner with "All people" selected in the header: Our content says "Choose a school in the header to see this page."
