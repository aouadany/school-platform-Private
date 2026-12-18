"""The xAPI gateway (group 6a, decision 3). A lesson never talks to the LRS: it talks to ``<content origin>/xapi/``, the
content server forwards to the api, and this module checks every call before passing it to the LRS with the platform's
key. Plan: docs/GROUP-6-PLAN.md decisions 3 and 4.

What a launch's token may do:
- ``about``: read.
- ``statements``: POST (one or many) and PUT (one); each statement is checked with the cmi5 rules (app/cmi5.py). If ONE
  breaks a rule the whole request is refused (403, as the cmi5 spec asks) and the refusal is counted for the owner.
  Reading statements is not allowed.
- ``activities/state``: its own documents only (this AU, this person, this registration); ``LMS.LaunchData`` is read-only.
- ``agents/profile`` and ``activities/profile``: read only, own person / own AU. Reading ``cmi5LearnerPreferences`` is
  remembered: "initialized" is refused before it (cmi5 11.0).
The AU is named by the PLATFORM's activity id (the launch's ``activityId``, cmi5 8.1.5), never the publisher's id.
Anything else: 403. A token that is unknown, of a launch that was abandoned, or whose 3 hours are over: 401.
After a statement is stored, progress is updated at once (app/progress.py)."""

from __future__ import annotations

import json
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5, lrs, progress
from app.cmi5_launch import au_iri, homepage, now_utc, secret_hash, send_satisfied
from app.models import Cmi5Launch, Cmi5Refusal, Cmi5Registration, ContentAu, ContentCourse, ProgressAu, User

PASS_HEADERS = ("content-type", "x-experience-api-version", "etag", "last-modified", "x-experience-api-consistent-through")
MAX_STATEMENTS = 100


@dataclass
class Reply:
    status: int
    body: bytes = b""
    headers: dict | None = None


def _json(status: int, data: dict) -> Reply:
    return Reply(status, json.dumps(data).encode(), {"content-type": "application/json"})


@dataclass
class Ctx:
    launch: Cmi5Launch
    reg: Cmi5Registration
    au: ContentAu
    course: ContentCourse
    actor: dict


async def _authenticate(session: AsyncSession, authorization: str | None) -> Ctx | None:
    if not authorization or not authorization.startswith("Basic ") or len(authorization) > 300:
        return None
    token = authorization[6:].strip()
    found = (await session.execute(select(Cmi5Launch.id, Cmi5Launch.registration_id)
                                   .where(Cmi5Launch.token_hash == secret_hash(token)))).first()
    if found is None:
        return None
    # Locks in the SAME order as a new launch and "restart my test" (registration, then launch): a lesson's last batch
    # arriving while the person reopens the course must wait, not deadlock (found while running the ADL test suite, 6c).
    reg = (await session.execute(select(Cmi5Registration).where(Cmi5Registration.id == found.registration_id)
                                 .with_for_update())).scalar_one()
    launch = (await session.execute(select(Cmi5Launch).where(Cmi5Launch.id == found.id).with_for_update())).scalar_one()
    if launch.abandoned_at is not None or launch.expires_at <= now_utc():
        return None
    au = await session.get(ContentAu, launch.au_row_id)
    course = await session.get(ContentCourse, reg.course_id)
    user = await session.get(User, reg.user_id)
    return Ctx(launch, reg, au, course, cmi5.actor_for(homepage(), user.tracking_id))


async def _count_refusal(session: AsyncSession, ctx: Ctx, rule: str) -> None:
    now = now_utc()
    stmt = insert(Cmi5Refusal).values(version_id=ctx.launch.version_id, au_iri=ctx.au.au_id, rule=rule, count=1,
                                      first_seen_at=now, last_seen_at=now)
    await session.execute(stmt.on_conflict_do_update(
        constraint="uq_cmi5_refusals_version_au_rule",
        set_={"count": Cmi5Refusal.count + 1, "last_seen_at": func.greatest(Cmi5Refusal.last_seen_at, now)}))


def _forwarded(resp) -> Reply:
    return Reply(resp.status_code, resp.content, {k: v for k, v in resp.headers.items() if k.lower() in PASS_HEADERS})


async def _view(session: AsyncSession, ctx: Ctx) -> cmi5.SessionView:
    pa = await session.get(ProgressAu, (ctx.reg.id, ctx.au.au_id))
    return cmi5.SessionView(
        actor=ctx.actor, registration=str(ctx.reg.id), session_id=str(ctx.launch.id), au_iri=au_iri(ctx.course, ctx.au),
        course_iri=ctx.course.cmi5_course_id, launch_mode=ctx.launch.launch_mode, publisher_iri=ctx.au.au_id,
        prefs_read=ctx.launch.prefs_read_at is not None, seen=list(ctx.launch.defined_verbs or []),
        mastery_score=float(ctx.au.mastery_score) if ctx.au.mastery_score is not None else None,
        initialized=ctx.launch.initialized_at is not None, terminated=ctx.launch.terminated_at is not None,
        late_grace=ctx.launch.terminated_at is not None
        and now_utc() - ctx.launch.terminated_at <= cmi5.LATE_GRACE,
        completed=bool(pa and pa.completed_at), passed=bool(pa and pa.passed_at))


async def _statements(session: AsyncSession, ctx: Ctx, method: str, params: dict, body: bytes) -> Reply:
    if method not in ("POST", "PUT"):
        return _json(403, {"error": "not_allowed"})
    try:
        data = json.loads(body or b"null")
    except ValueError:
        data = None
    items = data if isinstance(data, list) else [data]
    if method == "PUT" and (not isinstance(data, dict) or not params.get("statementId")
                            or data.get("id", params["statementId"]) != params["statementId"]):
        items = [None]
    if not items or len(items) > MAX_STATEMENTS:
        items = [None]
    view = await _view(session, ctx)
    accepted = []
    for st in items:
        rule = cmi5.check(st, view)
        if rule:
            await _count_refusal(session, ctx, rule)
            await session.commit()
            return _json(403, {"error": "cmi5_rule", "rule": rule})
        accepted.append((cmi5.defined_name(st, view), st))
    try:
        resp = await lrs.request(method, "statements", params={"statementId": params["statementId"]} if method == "PUT" else None,
                                 content=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    except lrs.LrsUnavailable:
        await session.rollback()
        return _json(503, {"error": "tracking_unavailable"})
    if resp.status_code not in (200, 204):
        await session.rollback()
        return _forwarded(resp)
    now = now_utc()
    used = [name for name, _ in accepted if name]
    if used:
        ctx.launch.defined_verbs = [*(ctx.launch.defined_verbs or []), *used]
    await progress.apply(session, ctx.reg, ctx.launch, ctx.au, accepted, now)
    new_blocks, course_done = await progress.recompute(session, ctx.reg, ctx.launch.version_id, now)
    await send_satisfied(ctx.reg, ctx.launch, ctx.actor, ctx.course, new_blocks, course_done)
    await session.commit()
    return _forwarded(resp)


def _own_agent(params: dict, ctx: Ctx) -> bool:
    return cmi5.same_actor(cmi5.parse_agent_param(params.get("agent")), ctx.actor)


async def _forward(method: str, path: str, params: dict, body: bytes, headers: dict) -> Reply:
    keep = {k: v for k, v in headers.items() if k.lower() in ("content-type", "if-match", "if-none-match")}
    try:
        if method == "PUT" and path == "activities/state":
            resp = await lrs.put_document(path, params=params, content=body, headers=keep)
        else:
            resp = await lrs.request(method, path, params=params, content=body if method in ("PUT", "POST") else None, headers=keep)
    except lrs.LrsUnavailable:
        return _json(503, {"error": "tracking_unavailable"})
    return _forwarded(resp)


async def handle(session: AsyncSession, *, method: str, path: str, params: dict, body: bytes, headers: dict) -> Reply:
    """One call from a lesson. ``headers`` keys are lower case."""
    version = headers.get("x-experience-api-version", "")
    if path.strip("/") == "about" and method == "GET":
        return await _forward("GET", "about", {}, b"", {})
    ctx = await _authenticate(session, headers.get("authorization"))
    if ctx is None:
        await session.rollback()
        return _json(401, {"error": "unauthorized"})
    if not version.startswith("1.0"):
        await session.rollback()
        return _json(400, {"error": "xapi_version", "detail": "this platform speaks xAPI 1.0.3"})
    resource = path.strip("/")
    try:
        if resource == "statements":
            return await _statements(session, ctx, method, params, body)
        writing = method in ("PUT", "POST", "DELETE")
        # After "terminated" a lesson writes nothing more, except its own saved place for LATE_GRACE: the save it sends on
        # Close can arrive just after its last batch (same race as 6a FIX 3; found in the 6c tester run).
        if writing and ctx.launch.terminated_at is not None and not (
                resource == "activities/state" and method in ("PUT", "POST")
                and now_utc() - ctx.launch.terminated_at <= cmi5.LATE_GRACE):
            return _json(403, {"error": "after_terminated"})
        if resource == "activities/state" and method in ("GET", "PUT", "POST", "DELETE"):
            if params.get("activityId") != au_iri(ctx.course, ctx.au) or params.get("registration") != str(ctx.reg.id) or not _own_agent(params, ctx):
                return _json(403, {"error": "not_yours"})
            if writing and params.get("stateId") in (None, "", "LMS.LaunchData"):
                return _json(403, {"error": "launch_data_read_only"})
            allowed = {k: params[k] for k in ("activityId", "agent", "registration", "stateId", "since") if k in params}
            return await _forward(method, resource, allowed, body, headers)
        if resource == "agents/profile" and not isinstance(cmi5.parse_agent_param(params.get("agent")), dict):
            return _json(400, {"error": "agent_missing"})  # xAPI: the agent is required (cmi5 11.0.0.0-1)
        if resource == "agents/profile" and method == "GET" and _own_agent(params, ctx):
            allowed = {k: params[k] for k in ("agent", "profileId", "since") if k in params}
            reply = await _forward("GET", resource, allowed, b"", headers)
            if params.get("profileId") == cmi5.LEARNER_PREFERENCES and reply.status in (200, 404) \
                    and ctx.launch.prefs_read_at is None:
                ctx.launch.prefs_read_at = now_utc()  # read (or none saved yet: 404): "initialized" may come now
                await session.commit()
            return reply
        if resource == "activities/profile" and method == "GET" and params.get("activityId") == au_iri(ctx.course, ctx.au):
            allowed = {k: params[k] for k in ("activityId", "profileId", "since") if k in params}
            return await _forward("GET", resource, allowed, b"", headers)
        return _json(403, {"error": "not_allowed"})
    finally:
        if session.in_transaction():
            await session.rollback()
