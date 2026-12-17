"""cmi5 vocabulary and the statement rules (group 6a). Pure functions only: no database, no network, so every rule is
tested on its own. Spec: cmi5 (AICC/ADL, "cmi5 Specification" Quartz), xAPI 1.0.3; our ids: docs/TRACKING-SPEC.md.

A statement the lesson sends is checked against the launch it belongs to (``SessionView``). The first broken rule is
returned as a short code (stored in ``cmi5_refusals``, shown to the owner); ``None`` means the statement may go to the LRS.
The rules are the ones the cmi5 specification says the platform MUST enforce, plus our own data protection (actor,
registration, activities of this course only, no voiding)."""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

CMI5_CATEGORY = "https://w3id.org/xapi/cmi5/context/categories/cmi5"
MOVEON_CATEGORY = "https://w3id.org/xapi/cmi5/context/categories/moveon"
EXT = "https://w3id.org/xapi/cmi5/context/extensions/"
EXT_SESSION = EXT + "sessionid"
EXT_LAUNCHMODE = EXT + "launchmode"
EXT_LAUNCHURL = EXT + "launchurl"
EXT_MOVEON = EXT + "moveon"
EXT_LAUNCHPARAMS = EXT + "launchparameters"
EXT_MASTERY = EXT + "masteryscore"
# Our own mark on test launches (decision 6): in the context template, so the lesson copies it into every statement.
EXT_TEST = "https://school-platform.invalid/xapi/extensions/test-launch"
COURSE_TYPE = "https://w3id.org/xapi/cmi5/activitytype/course"
BLOCK_TYPE = "https://w3id.org/xapi/cmi5/activitytype/block"
LEARNER_PREFERENCES = "cmi5LearnerPreferences"

V = {
    "launched": "http://adlnet.gov/expapi/verbs/launched",
    "initialized": "http://adlnet.gov/expapi/verbs/initialized",
    "completed": "http://adlnet.gov/expapi/verbs/completed",
    "passed": "http://adlnet.gov/expapi/verbs/passed",
    "failed": "http://adlnet.gov/expapi/verbs/failed",
    "abandoned": "https://w3id.org/xapi/adl/verbs/abandoned",
    "waived": "https://w3id.org/xapi/adl/verbs/waived",
    "terminated": "http://adlnet.gov/expapi/verbs/terminated",
    "satisfied": "https://w3id.org/xapi/adl/verbs/satisfied",
}
VOIDED = "http://adlnet.gov/expapi/verbs/voided"
CMI5_VERB = {iri: name for name, iri in V.items()}
AU_VERBS = {"initialized", "completed", "passed", "failed", "terminated"}  # the others are the platform's own
NEEDS_DURATION = {"completed", "passed", "failed", "terminated"}

# Every refusal code (the database only checks their shape; these are the ones the owner's report explains).
RULES = (
    "bad_statement", "actor", "registration", "activity", "voiding", "platform_verb", "cmi5_context", "session",
    "before_initialized", "second_initialized", "after_terminated", "not_normal_mode", "second_completed",
    "second_passed", "failed_after_passed", "success_missing", "score_missing", "passed_below_mastery",
    "failed_at_mastery", "duration_missing",
    # 6c (ADL test suite): initialized before the learner preferences were read, a second passed/failed in one session, a
    # score with a pass mark but without the masteryScore extension. ("score_missing" is no longer used: a score is
    # optional. Kept so older refusals still have a name.)
    "before_preferences", "second_result", "mastery_missing",
    # ... and the statement-shape rules of cmi5 9.1, 9.5, 9.6, 9.7 the platform must enforce
    "id_missing", "timestamp", "completion_missing", "completion_not_allowed", "success_not_allowed", "score_not_allowed",
    "score_range", "moveon_missing", "moveon_not_allowed", "mastery_wrong",
)
_UTC = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?(Z|\+00:00)$")


def actor_for(homepage: str, tracking_id: uuid.UUID) -> dict:
    """Who the LRS thinks the person is (decision 7): an account with a random id; never a name, email or database id."""
    return {"objectType": "Agent", "account": {"homePage": homepage, "name": str(tracking_id)}}


def same_actor(given, expected: dict) -> bool:
    if not isinstance(given, dict) or given.get("objectType", "Agent") != "Agent":
        return False
    if any(k in given for k in ("mbox", "mbox_sha1sum", "openid", "member")):
        return False
    acc = given.get("account")
    return isinstance(acc, dict) and acc.get("homePage") == expected["account"]["homePage"] \
        and acc.get("name") == expected["account"]["name"]


def parse_agent_param(raw: str | None):
    try:
        return json.loads(raw) if raw else None
    except ValueError:
        return None


_DURATION = re.compile(r"^P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$")


def duration_seconds(value) -> int | None:
    """Whole seconds of an ISO 8601 duration as xAPI uses it (days, hours, minutes, seconds); None if not one."""
    if not isinstance(value, str) or value in ("P", "PT"):
        return None
    m = _DURATION.match(value)
    if not m:
        return None
    d, h, mi, s = (float(x) if x else 0.0 for x in m.groups())
    return int(d * 86400 + h * 3600 + mi * 60 + s)


def platform_iri(homepage: str, course_id, kind: str = "course", publisher_id: str | None = None) -> str:
    """The activity id the PLATFORM gives a course, block or AU (cmi5 8.1.5, 9.3.9: never the publisher's id, which goes in
    "grouping"). Made from our course row and the publisher's id, so it never changes for a course: the same AU keeps the
    same id in every version and every launch of a registration (8.1.5.0-4). Pure; the address part is decision 7's."""
    base = f"{homepage.rstrip('/')}/xapi/activities/course/{course_id}"
    if kind == "course":
        return base
    return f"{base}/{kind}/{hashlib.sha256(publisher_id.encode()).hexdigest()[:32]}"


def launch_url(launch_path: str, *, endpoint: str, fetch: str, actor: dict, registration: uuid.UUID, activity_id: str) -> str:
    """The AU's launch path with the five cmi5 launch parameters added (kept AFTER the AU's own query string)."""
    params = (("endpoint", endpoint), ("fetch", fetch), ("actor", json.dumps(actor, separators=(",", ":"))),
              ("registration", str(registration)), ("activityId", activity_id))
    query = "&".join(f"{k}={quote(v, safe='')}" for k, v in params)
    return launch_path + ("&" if "?" in launch_path else "?") + query


@dataclass
class SessionView:
    """What the rules need to know about one launch, updated as the statements of one request are checked in order."""
    actor: dict
    registration: str
    session_id: str
    au_iri: str               # the platform's id for the AU: the launch's activityId
    course_iri: str           # the publisher's course id
    launch_mode: str
    mastery_score: float | None
    publisher_iri: str = ""   # the publisher's AU id (things inside the AU may be named under it)
    prefs_read: bool = True   # the lesson read its learner preferences in this session (cmi5 11.0)
    initialized: bool = False
    terminated: bool = False
    # terminated by an EARLIER request less than LATE_GRACE ago: a batch the lesson sent before its end may still arrive
    late_grace: bool = False
    completed: bool = False   # for the whole registration
    passed: bool = False      # for the whole registration
    seen: list = field(default_factory=list)  # the cmi5 verbs already used in THIS session (earlier requests too)


LATE_GRACE = timedelta(seconds=60)


def _context(st: dict) -> dict:
    ctx = st.get("context")
    return ctx if isinstance(ctx, dict) else {}


def _has_category(ctx: dict, iri: str) -> bool:
    cats = (ctx.get("contextActivities") or {}).get("category") if isinstance(ctx.get("contextActivities"), dict) else None
    return isinstance(cats, list) and any(isinstance(c, dict) and c.get("id") == iri for c in cats)


def _ours(activity_id, view: SessionView) -> bool:
    """An activity of THIS course: the AU itself, something under the AU's id (sections, questions, media: TRACKING-SPEC),
    or under the course id."""
    if not isinstance(activity_id, str) or not activity_id:
        return False
    return any(activity_id == base or activity_id.startswith(base.rstrip("/:") + sep)
               for base in (view.au_iri, view.publisher_iri, view.course_iri) if base for sep in (":", "/", "#"))


def defined_name(st: dict, view: SessionView) -> str | None:
    """The cmi5 verb name when ``st`` is a cmi5 DEFINED statement, else None.

    cmi5 rules (order, once only, session, duration, pass mark) and progress apply only to statements about the AU itself
    or that carry the cmi5 category. The same verbs about something inside the AU (an audio clip "completed", a section
    "completed") without the category are cmi5 "allowed" statements: stored, never counted. (Capacitors sends
    "completed" for each narration clip that plays to the end.)"""
    name = CMI5_VERB.get((st.get("verb") or {}).get("id"))
    if name is None:
        return None
    obj = st.get("object") or {}
    if obj.get("id") == view.au_iri or _has_category(_context(st), CMI5_CATEGORY):
        return name
    return None


def check(st, view: SessionView) -> str | None:
    """The first rule ``st`` breaks for this launch, or None. Updates ``view`` when the statement passes."""
    if not isinstance(st, dict) or not isinstance(st.get("verb"), dict) or not isinstance(st.get("object"), dict):
        return "bad_statement"
    if not same_actor(st.get("actor"), view.actor):
        return "actor"
    try:
        uuid.UUID(st.get("id") if isinstance(st.get("id"), str) else "")
    except ValueError:
        return "id_missing"  # the lesson gives every statement its id (cmi5 9.1)
    if not isinstance(st.get("timestamp"), str) or not _UTC.match(st["timestamp"]):
        return "timestamp"   # present and in UTC (cmi5 9.7)
    ctx = _context(st)
    if ctx.get("registration") != view.registration:
        return "registration"
    verb_iri = st["verb"].get("id")
    if verb_iri == VOIDED:
        return "voiding"
    obj = st["object"]
    if obj.get("objectType", "Activity") != "Activity" or not _ours(obj.get("id"), view):
        return "activity"
    name = CMI5_VERB.get(verb_iri)
    if name and name not in AU_VERBS:
        return "platform_verb"
    if view.terminated:
        # Late delivery: when the window closes, the lesson sends its last batch (with terminated) at once while an
        # ordinary batch may still be on its way. Section / audio records ("allowed" statements) of that batch are
        # accepted for LATE_GRACE after the end; results and anything in the same request after terminated are not.
        if not (view.late_grace and defined_name(st, view) is None):
            return "after_terminated"
    name = defined_name(st, view)
    ext = ctx.get("extensions") if isinstance(ctx.get("extensions"), dict) else {}
    if ext.get(EXT_SESSION) != view.session_id:
        return "session"  # every statement, "allowed" ones too (cmi5 9.6.3.1)
    result = st.get("result") if isinstance(st.get("result"), dict) else {}
    score = result.get("score") if isinstance(result.get("score"), dict) else None
    if score is not None and "raw" in score and ("min" not in score or "max" not in score):
        return "score_range"  # a raw score comes with its min and max (cmi5 9.5.1)
    moveon = _has_category(ctx, MOVEON_CATEGORY)
    if name:
        if obj.get("id") != view.au_iri:
            return "activity"
        if not _has_category(ctx, CMI5_CATEGORY):
            return "cmi5_context"
        # cmi5 9.5: completion only on completed (and there it is true), success only on passed / failed, score likewise
        if name == "completed" and result.get("completion") is not True:
            return "completion_missing"
        if name != "completed" and "completion" in result:
            return "completion_not_allowed"
        if name not in ("passed", "failed") and "success" in result:
            return "success_not_allowed"
        if name not in ("passed", "failed") and score is not None:
            return "score_not_allowed"
        # cmi5 9.6.2.2: the moveOn mark goes on exactly the statements with a success or completion
        has_outcome = "success" in result or "completion" in result
        if has_outcome and not moveon:
            return "moveon_missing"
        if moveon and not has_outcome:
            return "moveon_not_allowed"
    elif moveon:
        return "moveon_not_allowed"
    if name == "initialized":
        if view.initialized:
            return "second_initialized"
        if not view.prefs_read:
            return "before_preferences"
    elif not view.initialized:
        return "before_initialized"
    if name in NEEDS_DURATION and duration_seconds(result.get("duration")) is None:
        return "duration_missing"
    if name in ("completed", "passed", "failed") and view.launch_mode != "Normal":
        return "not_normal_mode"
    if name == "completed" and view.completed:
        return "second_completed"
    if name in ("passed", "failed"):
        if view.passed:
            return "second_passed" if name == "passed" else "failed_after_passed"
        if "passed" in view.seen or "failed" in view.seen:
            return "second_result"  # one of passed / failed per session (cmi5 9.3.0.0-3)
        if result.get("success") is not (name == "passed"):
            return "success_missing"
        scaled = (result.get("score") or {}).get("scaled") if isinstance(result.get("score"), dict) else None
        has_score = isinstance(scaled, (int, float)) and not isinstance(scaled, bool)
        # A score is optional (cmi5 9.3.4.0-2); when there is one and the AU has a pass mark, it must be consistent with it
        # and the statement must say which pass mark it used (9.6.3.2-2).
        if view.mastery_score is not None and has_score:
            if EXT_MASTERY not in ext:
                return "mastery_missing"
            given = ext[EXT_MASTERY]
            if not isinstance(given, (int, float)) or isinstance(given, bool) or abs(given - view.mastery_score) > 1e-9:
                return "mastery_wrong"
            if name == "passed" and scaled < view.mastery_score:
                return "passed_below_mastery"
            if name == "failed" and scaled >= view.mastery_score:
                return "failed_at_mastery"
    # Passed: remember it for the next statements of the same request.
    view.initialized = view.initialized or name == "initialized"
    if name == "terminated":
        view.terminated, view.late_grace = True, False
    view.completed = view.completed or name == "completed"
    view.passed = view.passed or name == "passed"
    if name:
        view.seen.append(name)
    return None


def au_satisfied(move_on: str, completed: bool, passed: bool) -> bool:
    return {
        "NotApplicable": True,
        "Completed": completed,
        "Passed": passed,
        "CompletedAndPassed": completed and passed,
        "CompletedOrPassed": completed or passed,
    }[move_on]


def now_iso(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def platform_statement(verb: str, *, actor: dict, object_id: str, registration: uuid.UUID, session_id: uuid.UUID,
                       grouping: list[str], is_test: bool, object_type: str | None = None, extensions: dict | None = None,
                       moveon: bool = False) -> dict:
    """A statement the PLATFORM sends (launched, abandoned, satisfied), with the cmi5 context the spec asks for."""
    ext = {EXT_SESSION: str(session_id)}
    if is_test:
        ext[EXT_TEST] = True
    ext.update(extensions or {})
    cats = [{"id": CMI5_CATEGORY}] + ([{"id": MOVEON_CATEGORY}] if moveon else [])
    obj: dict = {"objectType": "Activity", "id": object_id}
    if object_type:
        obj["definition"] = {"type": object_type}
    return {
        "id": str(uuid.uuid4()),
        "actor": actor,
        "verb": {"id": V[verb], "display": {"en-US": verb}},
        "object": obj,
        "context": {"registration": str(registration), "extensions": ext,
                    "contextActivities": {"category": cats, "grouping": [{"id": g} for g in grouping]}},
        "timestamp": now_iso(),
    }
