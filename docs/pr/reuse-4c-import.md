# PR: Group 4c, Excel / CSV import of students and teachers

Branch: `work/reuse-4c-import` (from main after 4b). Plan: docs/GROUP-4-PLAN.md section 5. **No migration, no new table.**

## What it does
- School admin (and owner) open **Import** and download a template (English or French, .xlsx with a Help sheet and a text-formatted password column).
- **Two steps, nothing written in the first.** *Check the file* shows every row with its result and problems in words. *Create* re-reads the same file, checks it again and creates everything in ONE transaction (accounts, memberships, new classes, class places). If anything fails, or someone took an email in the meantime, nothing is created.
- Columns: role (student/teacher; also élève/enseignant), first name, last name, email, username, class, grade, password (all headers also in French; capitals, accents and punctuation ignored). A student needs a class; a teacher may have none. A class that does not exist is created and needs a grade (the same grade everywhere in the file); an existing live class is used.
- Refused rows (the whole file waits): missing role or name, unknown role, bad email, teacher without email, bad or repeated username, email or username already used (in the file, or by ANY account including another school's), student without class, new class without grade or with two grades, names starting with `= + - @`, password under 10 characters, password turned into a date or a number with decimals, a value too long, more than 2,000 rows.
- An email or username already used gets ONE plain answer for a school admin whether the account is in this school, another school or none: "This email can't be used for a new account." / "This username is taken." (a school cannot learn which emails exist on the platform). The platform owner sees the detailed reason (this school / another school / no school).
- Existing accounts are never changed or attached; a row for one is refused with a clear message.
- Students without email get a generated username (`first.last`, then a number). Everyone gets a TEMPORARY password (generated, or the one in the optional password column: read as text, ends trimmed, leading zeros kept, Excel dates refused) valid 7 days and changed at first sign-in. An amber, non-blocking warning appears when several rows share a password.
- The **logins file** (.xlsx: name, role, sign in with, temporary password, class) is built in memory and returned once in the confirm response (`Cache-Control: no-store`); never stored, logged or in the audit trail. The page keeps it in memory only and the browser asks before leaving the page until it is saved. Password history gets one `account_created` line per person with the admin as actor.
- Safety: .xlsx and .csv only (.xlsm/.xls refused), 2 MB cap (read with a cap), zip-expansion cap of 50 MB, at most 2,000 rows (20,000 scanned), cells read as plain values and never evaluated, defusedxml installed so XML tricks are refused by openpyxl, the file is processed in memory and never saved. CSV is UTF-8 only (BOM accepted); other encodings are refused with "Save as CSV UTF-8, or use .xlsx"; comma, semicolon and tab separators are read. Tested with French accents and Arabic names.
- Screens (EN/FR, Arabic falls back to English): Import page with template buttons, file chooser, summary, table (in words, not colour alone), warnings, errors, create button, logins download. Nav link "Import" for school admin and owner only.

## One deliberate difference from the approved plan
The plan said to prefix logins-file cells that start with `= + - @`. A generated or typed password can start with `-` or `@`, and a prefix would change the password the person must type. Instead every cell in the logins file is written as an explicit **text cell** (openpyxl `data_type 's'`), which Excel never calculates, and the text is exact. Names, classes and grades starting with those characters are refused at import, so they never reach the file. Tested by reading the file back (cell type `s`, exact value).

## Dependencies (recorded in docs/DECISIONS.md)
`openpyxl==3.1.5` (MIT, same version as LearnStick) and `defusedxml==0.7.1` (PSF licence, the library openpyxl recommends for hostile files). Both permissive; neither GPL/AGPL.

## Tests
- Backend: 148 pass (24 new in tests/test_import.py: who may import, template, preview writes nothing, confirm creates everything and returns the logins, generated and given passwords sign in and are temporary, text cells in the logins file, existing and archived classes, every refusal row, taken between preview and confirm, race rolled back, file limits and types, missing columns, UTF-8 / BOM / semicolons / French headers, xlsx with accents and Arabic, formulas never evaluated, password cells (text, number, date, zeros), shared-password warning, no password in logs or responses, existing accounts untouched, school isolation, logins file xlsx-only with every cell typed text, one wording for taken emails with owner detail).
- Frontend: 183 pass (10 new in src/admin/import-ui.test.tsx); tsc and eslint clean.
- Dev test list: docs/test-lists/2026-12-08-import.md; sample files in docs/samples/.

## Not in this PR
Updating or attaching existing accounts, parent columns, printable login cards (PDF, backlog), class year rollover.
