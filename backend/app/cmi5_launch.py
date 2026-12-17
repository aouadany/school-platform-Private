"""The tracked cmi5 launch (group 6a). Plan: docs/GROUP-6-PLAN.md section 4.

1. ``start``: find or make the registration, close earlier open launches of it as abandoned, make the launch row (only the
   HASH of the one-time fetch secret is kept), write ``LMS.LaunchData`` in the LRS State API, send ``launched``, and hand
   out the one-time content link (5c) whose launch path carries the five cmi5 parameters.
2. ``fetch``: the lesson trades the fetch secret, ONCE, for its auth token (only the hash is kept).
3. The lesson then talks to the gateway (app/xapi_gateway.py) with that token, until the viewing session ends (3 hours).
4. ``close_expired``: launches whose 3 hours are over and that never said ``terminated`` are closed as abandoned.

Who may launch is decided by the caller (the routes); this module trusts its arguments."""

from __future__ import annotations

import hashlib
import os
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5, lrs, progress
from app.api.errors import CodedError
from app.content_preview import content_origin
from app.models import Cmi5Launch, Cmi5Registration, ContentAu, ContentCourse, ContentEvent, ContentVersion, User
from content_server import tokens

FETCH_ERRORS = {1: "Already in use", 2: "Expired", 3: "Invalid request"}


def homepage() -> str:
    """The xAPI account home page of every person (decision 7). Must never change once real data exists."""
    return os.environ.get("XAPI_ACCOUNT_HOMEPAGE", "http://127.0.0.1:5173").rstrip("/")


def au_iri(course: ContentCourse, au: ContentAu) -> str:
    """The AU's activity id on this platform (the launch's ``activityId``); the publisher's id is ``au.au_id``."""
    return cmi5.platform_iri(homepage(), course.id, "au", au.au_id)


def secret_hash(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


async def registration_for(session: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID, school_id: uuid.UUID | None,
                           is_test: bool) -> Cmi5Registration:
    q = select(Cmi5Registration).where(Cmi5Registration.user_id == user_id, Cmi5Registration.course_id == course_id,
                                       Cmi5Registration.is_test.is_(is_test))
    if is_test:
        q = q.where(Cmi5Registration.ended_at.is_(None))
    reg = (await session.execute(q.with_for_update())).scalar_one_or_none()
    if reg is None:
        reg = Cmi5Registration(user_id=user_id, course_id=course_id, school_id=school_id, is_test=is_test)
        session.add(reg)
        await session.flush()
    return reg


async def _abandon(session: AsyncSession, launches: list[Cmi5Launch], now: datetime) -> list[dict]:
    """Close open launches; the ones the lesson had started get the cmi5 ``abandoned`` statement."""
    out = []
    for la in launches:
        la.abandoned_at = now
        if la.initialized_at is None:
            continue
        reg = await session.get(Cmi5Registration, la.registration_id)
        au = await session.get(ContentAu, la.au_row_id)
        user = await session.get(User, reg.user_id)
        course = await session.get(ContentCourse, reg.course_id)
        st = cmi5.platform_statement("abandoned", actor=cmi5.actor_for(homepage(), user.tracking_id), object_id=au_iri(course, au),
                                     registration=reg.id, session_id=la.id, grouping=[au.au_id, course.cmi5_course_id],
                                     is_test=reg.is_test)
        st["result"] = {"duration": f"PT{max(int((now - la.initialized_at).total_seconds()), 0)}S"}
        out.append(st)
    return out


def _open(q):
    return q.where(Cmi5Launch.terminated_at.is_(None), Cmi5Launch.abandoned_at.is_(None))


async def start(session: AsyncSession, *, user: User, version: ContentVersion, au: ContentAu, school_id: uuid.UUID | None,
                is_test: bool) -> dict:
    """Make a tracked launch and return the one-time content link (same shape as a preview link)."""
    course = await session.get(ContentCourse, version.course_id)
    now = now_utc()
    reg = await registration_for(session, user.id, course.id, school_id, is_test)
    earlier = (await session.execute(_open(select(Cmi5Launch).where(Cmi5Launch.registration_id == reg.id))
                                     .with_for_update())).scalars().all()
    statements = await _abandon(session, list(earlier), now)

    fetch_secret = secrets.token_urlsafe(32)
    launch = Cmi5Launch(registration_id=reg.id, version_id=version.id, au_row_id=au.id, launch_mode="Normal",
                        fetch_hash=secret_hash(fetch_secret), launched_at=now,
                        expires_at=now + timedelta(seconds=tokens.SESSION_SECONDS))
    session.add(launch)
    await session.flush()

    actor = cmi5.actor_for(homepage(), user.tracking_id)
    ext = {cmi5.EXT_SESSION: str(launch.id)}
    if is_test:
        ext[cmi5.EXT_TEST] = True
    launch_data = {
        # cmi5 10.2.1: the publisher's AU id in "grouping" (the course's too, for reports); the lesson copies the template
        "contextTemplate": {"contextActivities": {"grouping": [{"id": au.au_id}, {"id": course.cmi5_course_id}]}, "extensions": ext},
        "launchMode": "Normal",
        "moveOn": au.move_on,
        # A page of the content server that tells the app's dialog the lesson is finished (it never loads the app in the frame).
        "returnURL": content_origin() + "/done",
    }
    if au.mastery_score is not None:
        launch_data["masteryScore"] = float(au.mastery_score)
    if au.launch_parameters:
        launch_data["launchParameters"] = au.launch_parameters
    if au.entitlement_key:
        launch_data["entitlementKey"] = {"courseStructure": au.entitlement_key}
    origin = content_origin()
    path = cmi5.launch_url(au.launch_path, endpoint=f"{origin}/xapi/", fetch=f"{origin}/fetch/{fetch_secret}", actor=actor,
                           registration=reg.id, activity_id=au_iri(course, au))
    launched_ext = {cmi5.EXT_LAUNCHMODE: "Normal", cmi5.EXT_LAUNCHURL: f"{origin}/{au.launch_path}", cmi5.EXT_MOVEON: au.move_on}
    if au.launch_parameters:
        launched_ext[cmi5.EXT_LAUNCHPARAMS] = au.launch_parameters
    if au.mastery_score is not None:
        launched_ext[cmi5.EXT_MASTERY] = float(au.mastery_score)
    # moveOn is evaluated from the start of the registration (cmi5 9.6.1.1): an AU with NotApplicable is satisfied at once,
    # and so may be its block and the course. Those "satisfied" statements go BEFORE "launched".
    await progress.au_row(session, reg.id, au.au_id, now)
    if au.move_on == "NotApplicable":
        await progress.apply(session, reg, launch, au, [], now)
    new_blocks, course_done = await progress.recompute(session, reg, version.id, now)
    statements += satisfied_statements(reg, launch, actor, course, new_blocks, course_done)
    statements.append(cmi5.platform_statement("launched", actor=actor, object_id=au_iri(course, au), registration=reg.id,
                                              session_id=launch.id, grouping=[au.au_id, course.cmi5_course_id],
                                              is_test=is_test, extensions=launched_ext))
    try:
        await lrs.put_state(activity_id=au_iri(course, au), agent=actor, registration=str(reg.id), state_id="LMS.LaunchData",
                            document=launch_data)
        await lrs.send_statements(statements)
    except lrs.LrsUnavailable as exc:
        await session.rollback()
        raise CodedError(status.HTTP_503_SERVICE_UNAVAILABLE, "tracking_unavailable", "tracking is not available now") from exc
    if is_test:
        session.add(ContentEvent(course_id=course.id, version_id=version.id, school_id=school_id, actor_id=user.id,
                                 action="test_launched"))
    token = tokens.make_launch(version.storage_prefix, str(version.id), path)
    await session.commit()
    aus = (await session.execute(select(ContentAu).where(ContentAu.version_id == version.id).order_by(ContentAu.position))).scalars()
    return {"url": f"{origin}/launch?t={token}", "expires_in": tokens.LAUNCH_SECONDS, "position": au.position,
            "au_title": au.title, "version_number": version.number,
            "aus": [{"position": a.position, "title": a.title} for a in aus]}


def satisfied_statements(reg: Cmi5Registration, launch: Cmi5Launch, actor: dict, course: ContentCourse,
                         block_ids: list[str], course_done: bool) -> list[dict]:
    """cmi5 9.3.9: the platform says when a BLOCK and the COURSE are satisfied, with ITS ids as the object (type block /
    course), the publisher's id in "grouping" and the session that caused it."""
    out = [cmi5.platform_statement("satisfied", actor=actor, object_id=cmi5.platform_iri(homepage(), course.id, "block", b),
                                   registration=reg.id, session_id=launch.id, grouping=[b, course.cmi5_course_id],
                                   is_test=reg.is_test, object_type=cmi5.BLOCK_TYPE) for b in block_ids]
    if course_done:
        out.append(cmi5.platform_statement("satisfied", actor=actor, object_id=cmi5.platform_iri(homepage(), course.id),
                                           registration=reg.id, session_id=launch.id, grouping=[course.cmi5_course_id],
                                           is_test=reg.is_test, object_type=cmi5.COURSE_TYPE))
    return out


async def send_satisfied(reg: Cmi5Registration, launch: Cmi5Launch, actor: dict, course: ContentCourse,
                         block_ids: list[str], course_done: bool) -> None:
    """After a lesson's statements: a failure here is not the person's problem (progress keeps the fact)."""
    statements = satisfied_statements(reg, launch, actor, course, block_ids, course_done)
    if not statements:
        return
    try:
        await lrs.send_statements(statements)
    except lrs.LrsUnavailable:
        pass


async def pick_au(session: AsyncSession, version: ContentVersion, position: int | None) -> ContentAu:
    aus = list((await session.execute(select(ContentAu).where(ContentAu.version_id == version.id)
                                      .order_by(ContentAu.position))).scalars())
    if not aus:
        raise CodedError(status.HTTP_404_NOT_FOUND, "course_not_found", "nothing to open")
    chosen = next((a for a in aus if a.position == position), None) if position else aus[0]
    if chosen is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "au_not_found", "no such activity")
    return chosen


async def fetch(session: AsyncSession, secret: str) -> tuple[int, dict]:
    """cmi5 fetch: the auth token, once. Errors are the spec's JSON (error-code 1, 2 or 3), with status 200 as cmi5 8.2.2
    asks (found by the ADL test suite, 6c)."""
    def error(code: int) -> tuple[int, dict]:
        return 200, {"error-code": str(code), "error-text": FETCH_ERRORS[code]}

    if not secret or len(secret) > 200:
        return error(3)
    launch = (await session.execute(select(Cmi5Launch).where(Cmi5Launch.fetch_hash == secret_hash(secret))
                                    .with_for_update())).scalar_one_or_none()
    if launch is None:
        return error(3)
    if launch.fetch_used_at is not None:
        return error(1)
    now = now_utc()
    if launch.expires_at <= now or launch.abandoned_at is not None or launch.terminated_at is not None:
        return error(2)
    token = secrets.token_urlsafe(32)
    launch.fetch_used_at, launch.token_hash = now, secret_hash(token)
    await session.commit()
    return 200, {"auth-token": token}


async def close_expired(session: AsyncSession, now: datetime | None = None) -> int:
    """Hourly: launches whose viewing time is over and that never said ``terminated`` end as abandoned."""
    now = now or now_utc()
    rows = list((await session.execute(_open(select(Cmi5Launch).where(Cmi5Launch.expires_at <= now))
                                       .with_for_update(skip_locked=True))).scalars())
    if not rows:
        return 0
    statements = await _abandon(session, rows, now)
    if statements:
        try:
            await lrs.send_statements(statements)
        except lrs.LrsUnavailable:
            await session.rollback()  # try again next hour
            return 0
    await session.commit()
    return len(rows)
