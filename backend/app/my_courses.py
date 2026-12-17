"""Group 6b: a student's "My courses" in one school, and the real (counted) launch behind Open / Continue.

What a student sees (GROUP-6-PLAN decision 5 and screens):
- every course they hold a LIVE student licence for: "open" when the school's grant is live now and the course has a
  published version, else "not_available" (the grant has not started, has ended, or the course is withdrawn);
- every course they are WAITING for a seat on, with their number in the line;
- a course whose licence ENDED (and no open one replaced it) and that they had OPENED: "ended", without a button; their
  work is kept. An ended licence of a course they never opened is not listed (tester, 2026-12-17).
Their own progress only (the real registration, never a test). Nothing about other students, seats or grants."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import status
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5_launch
from app.api.errors import CodedError
from app.content_grants import is_live, now_utc
from app.models import (Cmi5Registration, ContentAu, ContentCourse, ContentGrant, ContentLicence, ContentVersion, ProgressAu,
                        ProgressCourse, School, User)


async def _published(session: AsyncSession, course_ids: list[uuid.UUID]) -> dict[uuid.UUID, ContentVersion]:
    if not course_ids:
        return {}
    rows = await session.execute(select(ContentVersion).where(ContentVersion.course_id.in_(course_ids),
                                                              ContentVersion.status == "published"))
    return {v.course_id: v for v in rows.scalars()}


async def _waiting_place(session: AsyncSession, lic: ContentLicence) -> int:
    """1 = next to get a seat. The same order as the Licences page (created_at, then id)."""
    ahead = await session.execute(select(func.count()).select_from(ContentLicence).where(
        ContentLicence.grant_id == lic.grant_id, ContentLicence.state == "waiting",
        (ContentLicence.created_at < lic.created_at)
        | and_(ContentLicence.created_at == lic.created_at, ContentLicence.id < lic.id)))
    return ahead.scalar_one() + 1


async def _progress(session: AsyncSession, user_id: uuid.UUID, course_ids: list[uuid.UUID]) -> dict[uuid.UUID, tuple]:
    """The REAL registration per course (never a test) with its course progress row."""
    if not course_ids:
        return {}
    rows = await session.execute(
        select(Cmi5Registration, ProgressCourse)
        .outerjoin(ProgressCourse, ProgressCourse.registration_id == Cmi5Registration.id)
        .where(Cmi5Registration.user_id == user_id, Cmi5Registration.is_test.is_(False),
               Cmi5Registration.course_id.in_(course_ids)))
    return {reg.course_id: (reg, pc) for reg, pc in rows.all()}


async def _aus(session: AsyncSession, version: ContentVersion, reg: Cmi5Registration | None) -> list[dict]:
    aus = list((await session.execute(select(ContentAu).where(ContentAu.version_id == version.id)
                                      .order_by(ContentAu.position))).scalars())
    done: dict[str, ProgressAu] = {}
    if reg is not None:
        done = {p.au_iri: p for p in (await session.execute(
            select(ProgressAu).where(ProgressAu.registration_id == reg.id))).scalars()}
    out = []
    for a in aus:
        p = done.get(a.au_id)
        st = "not_started"
        if p is not None:
            st = ("passed" if p.passed_at else "failed" if p.failed_at else "completed" if p.completed_at else "in_progress")
        out.append({"position": a.position, "title": a.title, "status": st, "satisfied": bool(p and p.satisfied_at)})
    return out


async def my_courses(session: AsyncSession, school: School, user: User, now: datetime | None = None) -> list[dict]:
    now = now or now_utc()
    rows = (await session.execute(
        select(ContentLicence, ContentGrant, ContentCourse)
        .join(ContentGrant, ContentGrant.id == ContentLicence.grant_id)
        .join(ContentCourse, ContentCourse.id == ContentGrant.course_id)
        .where(ContentLicence.school_id == school.id, ContentLicence.user_id == user.id, ContentLicence.role == "student",
               ContentLicence.ended_reason.is_distinct_from("replaced"))
        .order_by(ContentLicence.created_at.desc(), ContentLicence.id.desc()))).all()
    # One line per course: an open licence (live / waiting) wins over ended ones; then the newest.
    chosen: dict[uuid.UUID, tuple] = {}
    for lic, grant, course in rows:
        have = chosen.get(course.id)
        if have is None or (have[0].state == "ended" and lic.state != "ended"):
            chosen[course.id] = (lic, grant, course)
    ids = list(chosen)
    versions = await _published(session, ids)
    progress = await _progress(session, user.id, ids)
    out = []
    for cid, (lic, grant, course) in chosen.items():
        version = versions.get(cid)
        reg, pc = progress.get(cid, (None, None))
        if lic.state == "ended" and reg is None:
            continue  # never opened: nothing to keep or show (e.g. a licence of an old, revoked grant)
        if lic.state == "waiting":
            state = "waiting"
        elif lic.state == "ended":
            state = "ended"
        elif is_live(grant, now) and course.status == "active" and version is not None:
            state = "open"
        else:
            state = "not_available"
        aus = await _aus(session, version, reg) if version is not None and state == "open" else []
        out.append({
            "course_id": cid, "title": course.title, "subject": course.subject, "grade": course.grade,
            "chapter": course.chapter, "language": course.language, "state": state,
            "waiting_position": await _waiting_place(session, lic) if state == "waiting" else None,
            "available_from": grant.starts_at, "available_until": grant.ends_at,
            "status": pc.status if pc else "not_started",
            "aus_satisfied": pc.aus_satisfied if pc else 0,
            "aus_counted": pc.aus_counted if pc else (version.au_count if version else 0),
            "seconds_spent": pc.seconds_spent if pc else 0,
            "last_at": pc.last_at if pc else None,
            "aus": aus if len(aus) > 1 else [],
        })
    order = {"open": 0, "not_available": 1, "waiting": 2, "ended": 3}
    out.sort(key=lambda c: (order[c["state"]], c["title"].lower(), str(c["course_id"])))
    return out


async def open_course(session: AsyncSession, school: School, user: User, course_id: uuid.UUID,
                      position: int | None) -> dict:
    """Open / Continue: a REAL launch (counted) of a course the student may use now. Without ``position``, the first
    activity not yet done (all done: the first)."""
    now = now_utc()
    if not school.active:
        raise CodedError(status.HTTP_403_FORBIDDEN, "school_off", "this school is turned off")
    row = (await session.execute(
        select(ContentGrant, ContentCourse)
        .join(ContentCourse, ContentCourse.id == ContentGrant.course_id)
        .join(ContentLicence, and_(ContentLicence.grant_id == ContentGrant.id, ContentLicence.user_id == user.id,
                                   ContentLicence.role == "student", ContentLicence.state == "live"))
        .where(ContentGrant.school_id == school.id, ContentGrant.course_id == course_id))).first()
    version = (await _published(session, [course_id])).get(course_id)
    if row is None or not is_live(row[0], now) or row[1].status != "active" or version is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "course_not_found", "course not found")
    if position is None:
        reg = (await _progress(session, user.id, [course_id])).get(course_id, (None, None))[0]
        aus = await _aus(session, version, reg)
        position = next((a["position"] for a in aus if not a["satisfied"]), aus[0]["position"] if aus else None)
    au = await cmi5_launch.pick_au(session, version, position)
    return await cmi5_launch.start(session, user=user, version=version, au=au, school_id=school.id, is_test=False)
