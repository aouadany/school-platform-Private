# PR: Group 5a, owner uploads and checks a cmi5 course package

Branch: `work/reuse-5-content`. Plan: docs/GROUP-5-PLAN.md (approved). **Migration 0005 (5 new tables, additive; down drops them).** SQL: docs/migrations-sql/0005_content.sql.

## What it does
- Platform owner only: **Content** page. Upload a zip, read the check report in words, then Publish, Save as draft, or Discard. Nothing is stored for good until the owner chooses.
- Check (backend/app/package_check.py): zip limits (300 MB zip, 5,000 files, 1.5 GB unzipped, 100 MB a file, 100:1 ratio), hostile paths/symlinks/encryption/duplicates refused, file-type allow-list (incl. xsd, dtd, vtt), cmi5.xml read with defusedxml (no DTD), course id, title, activities, relative launch URLs that exist in the zip. SCORM-only is refused; dual packages are accepted and the SCORM files are kept. Warnings (not blocking): may need eval, outside references, big or many files, no mastery score.
- Storage (backend/app/content_store.py): local-folder backend behind an interface (S3 later). Staging folder for 24 h, then one rename to `courses/<id>/v<n>/`; failure cleans up.
- Several activities (AUs) per package are accepted; each keeps its own launch file, launch method, moveOn and masteryScore (table `content_aus`).
- Versions: a course is its cmi5 id; a new version must keep every activity id of earlier published versions; one published version at a time.
- Audit events: uploaded, published, withdrawn.

## Not in this PR
Grants to schools and "Our content" (5b); content server, signed links, preview (5c); tracking (group 6).

## Tests
Backend 213 pass (about 60 new in tests/test_content_upload.py, packages built in code). Frontend 195 pass (8 new in content-ui.test.tsx); tsc and eslint clean.
Dev test list: docs/test-lists/2026-12-09-content-upload.md.

🤖 Generated with [Claude Code](https://claude.com/claude-code)
