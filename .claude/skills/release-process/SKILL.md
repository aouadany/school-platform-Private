---
name: release-process
description: Prepare a production release the owner runs himself (backup, check, rehearsal, release, rollback). Use when the owner says "build the release".
---
# Release process (owner runs every production command)

Prepare, never execute on production yourself.
1. Confirm main = the tested branch(es) only. Tag `release-YYYY-MM-DD-<name>`.
2. Build images; run the full test suites inside them; scan the bundle (no secrets, no vendor names).
3. Rehearse on a test stack from production's current state: check, release, page smoke per role,
   rollback, roll forward.
4. Give the owner, in order, PowerShell-safe commands (skill: windows-commands):
   - Path A (no migration): backup -> check -> release -> flags/health -> close the log line.
   - Path B (migration): backup -> check -> write SQL -> owner shows it for review -> offline rehearsal
     on a copy -> online rehearsal -> finish (sha) -> release with --backup TS --rehearsed sha.
   - What each step must print, and when to STOP (any other line, a WARNING, jobs running).
5. Rollback command and its data effects.
6. After release: what to check in the app; update HANDOFF.md.
Releases stop if background jobs are running; tell the owner to wait for them.
