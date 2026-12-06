# Content package findings — G11 Physics S2S EN, Ch13 Capacitors, Course (first sample)

## What it is
- One zip, two formats: SCORM 1.2 (imsmanifest.xml) AND cmi5 (cmi5.xml). scorm/cmi5_adapter.js detects
  the launch: SCORM LMS -> SCORM 1.2; cmi5 launch (endpoint, fetch, actor, registration, activityId in URL)
  -> SCORM calls translated to xAPI.
- Self-contained: ~9.7 MB, 81 files, no external URLs, no third-party libraries. 68 MP3 (two narrations:
  instructor and two students), index.html, lesson.js, cap.js, shared/course.js, CSS.
- One AU, moveOn = Completed, launchMethod = AnyWindow, typical learning time 40 min.

## Tracked today (cmi5 launch)
initialized; completed when all sections visited; resume position and visited sections (State API,
stateId cmi.suspend); session time; terminated.

## Not tracked / problems
- Score 100/100 written on completion (fake score) -> remove for lessons.
- No cmi.interactions -> no "answered" statements, although the adapter supports them.
- No per-section time, no progress %, no audio or narration-choice data.

## Requested from the content developer
See TRACKING-SPEC.md (message sent by the owner): stable IDs, progressed/experienced/answered/media/
choice statements, no fake score, cmi5 rules, language and grouping context, test run + ADL suite.

## Platform requirements from this package
- Accept a zip with cmi5.xml at the root (and/or imsmanifest.xml); validate before storing.
- Serve on the content domain; the adapter uses synchronous XHR at start (state read) -> allow it.
- Provide endpoint, fetch (one-time token URL), actor, registration, activityId on launch.
- Support the xAPI State API (activities/state) for resume.
