# Dev test list: group 5a (owner uploads a cmi5 course package)

Migration 0005 (docs/migrations-sql/0005_content.sql) is applied to the dev DB (five content_* tables) and the api is running. Use http://127.0.0.1:5173 (start it with `npm run dev` in frontend/ if it is not running). Sign in as the owner (logins are in `.local/dev-logins.txt`). Packages are never committed: use your own real package for item 1; the rest is covered by the automatic tests.
Only the platform owner sees "Content" in the header.

0. A package with SEVERAL activities (only if you have one; the automatic tests build one): under "Activities" in the report each activity is listed with its own title, launch file and moveOn, and the count in the facts table matches. Launch parameters or an entitlement key inside an activity are stored with it and are NOT shown anywhere (nothing uses them before the launch group): the report must simply still say "The package is ready". A key or parameters over the limit (1,000 / 4,000 characters) is refused in words.
1. As the owner open **Content**. Choose your real package zip (the dual SCORM 1.2 + cmi5 Physics G11 one, about 9.7 MB, 81 files, one activity, "Completed") and click **Check the package**. Expected: "The package is ready", title, course id, 1 activity, launch file, 81 files, about 9.7 MB, "SCORM files: kept (version 1.2)", "This is a new course." No outside-address warning.
2. Click **Discard**. The report goes away. Check again, then **Save as a draft**: "Saved as draft version 1." The course list shows the course, Version 1, Draft.
3. Upload the same package again, **Publish now**: "Published as version 2" (the draft stays, a draft never blocks). List: Version 2 Published.
4. Upload it a third time and publish: the note said "This is version 3 of the course". After publishing, version 2 shows **Withdrawn**, version 3 Published (only one published at a time).
5. Refusals, each in words with a cross (never a code): a text file renamed .zip; a zip with no cmi5.xml; a zip with an .exe inside; a zip where cmi5.xml is inside a sub-folder. Nothing is stored (the course list does not change).
6. A package whose JavaScript uses eval: amber warning "may need eval; it may not run under our protection". It can still be published.
7. As a school admin or teacher: no "Content" link; typing /admin/content shows "Not allowed".
8. Switch the language to French: every label, warning and error is French (Arabic falls back to English).
9. Keyboard only: file chooser, Check, and the three buttons are reachable; the report is readable without colour (icons and words).
10. A checked package you never save or discard is deleted at the next upload after 24 hours (automatic test; a timer for this is a 5c backlog item).
