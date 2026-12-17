# Dev test list: group 5c (content server, signed links, preview)

Branch `work/reuse-5c-preview` (on top of 5b). **No migration.** New: the content server runs in Docker on **http://127.0.0.1:8100** (its own address, separate from the app), and `.env` has a new line `CONTENT_SIGNING_KEY` (made on this laptop by Claude Code, never shown). Use http://127.0.0.1:5173. Start everything with `docker compose -f docker-compose.dev.yml up -d` (the `content` service is new) and `npm run dev` in frontend/.
Your real course must be granted to School A for items 4-7 (5b test list item 4).

## Owner
1. **Content** > your course > Versions: every version has **Preview**. Click it on the published version: a large dialog "Preview: <course> · Version 1" opens with the line "Preview: nothing is recorded." and the lesson inside. Choose Instructor, **Start the lesson**: the narration plays, Next / Previous section work, the animation shows.
2. Preview a **draft** version (upload the package again as a draft first, 5b item 11): it opens too (only you can preview drafts).
3. Close the dialog (Close, Escape or the cross): the sound stops, and focus returns to the Preview button.
4. The course **History** has a line "Preview opened" for each preview (with the school's name when it came from a school).

## School admin (Alice) and teacher (Tom), School A
5. **Our content** > **Preview** on your course: the same lesson opens. Under the title: "Version N."
6. The **Demo lesson (seed)** (only after `python -m app.seed_dev --reset`, see the note below): Preview shows "Script ran: the lesson files load from the content server."
7. As the owner, **Revoke** School A's grant: Tom's Our content no longer lists it, and a Preview opened before still works until its 3 hours end (accepted risk).
8. As Carla (coordinator) or Sam (student): no Our content, no preview.

## Protection (the owner can check these)
9. In the dialog, right-click inside the lesson > "Open frame in new tab" (or copy the frame's address): the address starts with `http://127.0.0.1:8100/s/...`, NOT the app's address. Change one letter of the long part and reload: "Not found".
10. Open `http://127.0.0.1:8100/` and `http://127.0.0.1:8100/courses`: "Not found" (no listing, no download of the package).
11. Leave a preview open for more than 3 hours (optional): the next page or audio load gives "Not found"; close and preview again.
12. French: the Preview button, the dialog title and the line "Aperçu : rien n'est enregistré." are French.

## Note
- The demo course comes from the dev seed: `docker compose -f docker-compose.dev.yml run --rm api python -m app.seed_dev --reset`. Careful: --reset makes School A and School B again, so grants you gave to School A in the 5b test are removed (your uploaded course stays; grant it again).
- Found while checking your real package (for the content developer, not a platform problem): two texts are stored with broken characters in `lesson.js`: the intro "use â–¶ / â¸" (should be ▶ / ⏸) and "plasticâ€¦" (should be "plastic…"). The files were saved in the wrong encoding.

## Tester run 2026-12-17 (results)
Passed: 1, 2, 3, 4, 5, 8 (student), 9, 10, 12; the package's encoding mistakes were seen on screen. Not run: 6 (needs the seed reset), 11 (3 hours), 8 for Carla (her account has a temporary password).
Item 7 failed with "500" errors: NOT a 5c bug. While the tester worked, the laptop's code had been switched to the 5d branch, whose code expects migration 0006, which was not applied yet; the revoke did not happen (no data changed). Fixed by switching back to 5c. **Run item 7 again.**
Found and fixed: a page that failed to load said "The package could not be checked"; it now says "Something went wrong. Try again." (the package message stays for upload and save only).
