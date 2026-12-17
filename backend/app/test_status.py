"""What the screens of 6a show about TEST launches: "your last test" per course, "start my test again", and, for the owner,
the statements the platform had to refuse per version (decision 4). Only the person's OWN test is ever shown here; real
progress of students is group 6b/6c."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cmi5_launch import _abandon, now_utc
from app import lrs
from app.models import Cmi5Launch, Cmi5Refusal, Cmi5Registration, ContentAu, ContentVersion, ProgressCourse


async def my_tests(session: AsyncSession, user_id: uuid.UUID, course_ids: list[uuid.UUID] | None = None) -> list[dict]:
    """The person's OPEN test registration per course, with its progress (status not_started until something counts)."""
    q = (select(Cmi5Registration, ProgressCourse)
         .outerjoin(ProgressCourse, ProgressCourse.registration_id == Cmi5Registration.id)
         .where(Cmi5Registration.user_id == user_id, Cmi5Registration.is_test.is_(True), Cmi5Registration.ended_at.is_(None)))
    if course_ids is not None:
        q = q.where(Cmi5Registration.course_id.in_(course_ids))
    out = []
    for reg, pc in (await session.execute(q)).all():
        out.append({"course_id": reg.course_id, "started_at": reg.created_at, "status": pc.status if pc else "not_started",
                    "aus_satisfied": pc.aus_satisfied if pc else 0, "aus_counted": pc.aus_counted if pc else 0,
                    "seconds_spent": pc.seconds_spent if pc else 0, "last_at": pc.last_at if pc else None})
    return out


async def restart(session: AsyncSession, user_id: uuid.UUID, course_id: uuid.UUID) -> bool:
    """End the open test registration (kept as history); the next test launch starts a fresh one. False if none was open."""
    reg = (await session.execute(select(Cmi5Registration).where(
        Cmi5Registration.user_id == user_id, Cmi5Registration.course_id == course_id, Cmi5Registration.is_test.is_(True),
        Cmi5Registration.ended_at.is_(None)).with_for_update())).scalar_one_or_none()
    if reg is None:
        return False
    now = now_utc()
    open_launches = list((await session.execute(select(Cmi5Launch).where(
        Cmi5Launch.registration_id == reg.id, Cmi5Launch.terminated_at.is_(None), Cmi5Launch.abandoned_at.is_(None))
        .with_for_update())).scalars())
    statements = await _abandon(session, open_launches, now)
    if statements:
        try:
            await lrs.send_statements(statements)
        except lrs.LrsUnavailable:
            pass  # a test: closing it locally is enough; the LRS keeps an unfinished test session
    reg.ended_at = now
    await session.commit()
    return True


async def refusals(session: AsyncSession, course_id: uuid.UUID) -> list[dict]:
    """Per version, AU and rule: how many statements were refused (owner only). Never the statements themselves."""
    rows = await session.execute(
        select(Cmi5Refusal, ContentVersion.number, ContentAu.title)
        .join(ContentVersion, ContentVersion.id == Cmi5Refusal.version_id)
        .outerjoin(ContentAu, (ContentAu.version_id == Cmi5Refusal.version_id) & (ContentAu.au_id == Cmi5Refusal.au_iri))
        .where(ContentVersion.course_id == course_id)
        .order_by(ContentVersion.number.desc(), Cmi5Refusal.last_seen_at.desc()))
    return [{"version_number": number, "au_title": title or r.au_iri, "rule": r.rule, "count": r.count,
             "first_seen_at": r.first_seen_at, "last_seen_at": r.last_seen_at} for r, number, title in rows.all()]
