---
name: content-package-check
description: Inspect an uploaded content zip (cmi5 / xAPI / SCORM / H5P / plain HTML) and report its format, tracking and problems. Use when a new package arrives.
---
# Content package check

Work on a copy in an empty temporary folder; never run the package's scripts on the server.
1. List files, total size, biggest files, external URLs (http/https references), third-party libraries.
2. Format: cmi5.xml (cmi5), tincan.xml (xAPI), imsmanifest.xml (SCORM: read schemaversion 1.2 / 2004),
   h5p.json (H5P), none (plain HTML). A package may carry several.
3. Tracking: grep the scripts for SCORM calls (LMSSetValue / cmi.*), interactions, xAPI statements and
   verbs, State API use, score handling. Compare with docs/TRACKING-SPEC.md.
4. Report: a table "tracked today / not tracked", problems (fake scores, missing IDs, external
   dependencies, synchronous requests), and what to ask the content developer.
5. Record findings in docs/content-packages/<package-name>.md. Never commit the package itself.
