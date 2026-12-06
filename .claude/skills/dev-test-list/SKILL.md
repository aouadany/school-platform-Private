---
name: dev-test-list
description: Write the short test list the owner (or a tester) follows to check a change. Use after every feature.
---
# Dev test list

- Title, build/bundle name to check first (so an old build is not tested by mistake).
- Accounts to use (names only, never passwords) and what data must exist.
- Numbered items, each: where to click, what to do, the exact expected result (words on screen, numbers).
- Cover: the main path, each edge case, phone width (375 px), both themes (Paper/Slate), EN/FR, and
  Arabic when RTL is affected.
- Mark items covered only by automated tests as "covered by tests, skip".
- Report format for the tester: `# | Result (OK / Failed / Partly / Not reached) | What I saw | Screenshot`.
- Keep it short: only what changed. Save as docs/test-lists/<date>-<feature>.md.
