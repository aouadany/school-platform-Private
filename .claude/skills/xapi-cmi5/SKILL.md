---
name: xapi-cmi5
description: Conventions for xAPI statements, cmi5 launch, LRS use and activity IDs. Use whenever code launches content, sends or reads statements, or builds reports.
---
# xAPI / cmi5 conventions

- Spec: xAPI 1.0.3 statements, cmi5 launch (endpoint, fetch, actor, registration, activityId).
- IDs and statement table: docs/TRACKING-SPEC.md. Never change a published activity ID.
- cmi5 defined verbs: initialized, completed, passed, failed, terminated (with the cmi5 category; moveOn
  category on the statement that satisfies moveOn). Respect launchMode (Browse/Review: no completion).
- Platform-built activities send the same statements as packages (same IDs scheme), so reports treat
  every activity alike.
- Auth: one-time token per launch from the fetch URL; never put long-lived credentials in a URL.
- The LRS is the source of truth for events; PostgreSQL keeps progress summaries computed from it
  (recomputable). Reports read summaries; drill-down reads the LRS.
- State API for resume (stateId per activity). Allow the adapter's synchronous start-up request.
- Privacy: actor = platform account (mbox_sha1sum or account homePage + id), never a real email in
  exports; parents see only their child.
- Tests: a statement contract test per activity type; a full-run test against a local LRS; the ADL cmi5
  test suite (CATAPULT) before any release that changes the launcher.
