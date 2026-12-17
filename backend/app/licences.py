"""Seats and licences (group 5d). Rules: docs/GROUP-5-PLAN.md section 12 (owner answers in 12.6).

ONE place for every licence change, so the counts can never drift:
- Every change first LOCKS the grant row (``SELECT ... FOR UPDATE``): two admins clicking at once are served one after the
  other, so a limit is never passed.
- A seat is used by a LIVE licence. ``None`` seats = unlimited.
- By hand: the school admin gives a student or teacher licence (only when a seat is free) and ends one. A licence that
  came from a class is ended by turning the class licence off or by the student leaving the class (it would come back).
- Whole class: ``sync_student`` is called after ANY change of a student's class places (added, imported, approved,
  removed, left, class archived). A student covered by a class licence gets a LIVE licence if a seat is free, otherwise a
  WAITING one; not covered any more = the class licence ends (reason left_class). Moving A -> B (both licensed) ends A's
  row as "replaced" and starts B's in the same transaction: no gap, no extra seat, the waiting place is kept.
- When a seat frees, ``fill_waiting`` gives it to the oldest waiting student.
- The owner reduces seats below what is used: the NEWEST live licences end (seats_reduced), a notice for the school admin
  lists them; students who had them from a class go back to the END of the waiting line.
- Revoking a grant ends all its licences and class licences.
- Progress (group 6) belongs to the person and the course: nothing here touches it.
Every function here leaves the commit to its caller unless its name says otherwise."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import status
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.errors import CodedError
from app.models import (
    Class, ClassStudent, ContentClassLicence, ContentCourse, ContentEvent, ContentGrant, ContentLicence, ContentLicenceNotice,
    Membership,
)

ROLES = ("student", "teacher")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _seats(grant: ContentGrant, role: str) -> int | None:
    return grant.student_seats if role == "student" else grant.teacher_seats


async def lock_grant(session: AsyncSession, grant_id: uuid.UUID) -> ContentGrant:
    grant = (await session.execute(select(ContentGrant).where(ContentGrant.id == grant_id).with_for_update())).scalar_one_or_none()
    if grant is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "grant_not_found", "grant not found")
    return grant


async def counts(session: AsyncSession, grant_ids: list[uuid.UUID]) -> dict[tuple[uuid.UUID, str, str], int]:
    """{(grant id, role, state): number} for live and waiting licences."""
    if not grant_ids:
        return {}
    rows = await session.execute(select(ContentLicence.grant_id, ContentLicence.role, ContentLicence.state, func.count())
                                 .where(ContentLicence.grant_id.in_(grant_ids), ContentLicence.state != "ended")
                                 .group_by(ContentLicence.grant_id, ContentLicence.role, ContentLicence.state))
    return {(g, r, s): n for g, r, s, n in rows.all()}


async def _used(session: AsyncSession, grant_id: uuid.UUID, role: str) -> int:
    return (await session.execute(select(func.count()).where(
        ContentLicence.grant_id == grant_id, ContentLicence.role == role, ContentLicence.state == "live"))).scalar_one()


async def _free(session: AsyncSession, grant: ContentGrant, role: str) -> int | None:
    seats = _seats(grant, role)
    return None if seats is None else max(0, seats - await _used(session, grant.id, role))


def _event(session: AsyncSession, grant: ContentGrant, actor_id: uuid.UUID | None, action: str) -> None:
    session.add(ContentEvent(course_id=grant.course_id, school_id=grant.school_id, actor_id=actor_id, action=action))


def _end(row: ContentLicence, reason: str, actor_id: uuid.UUID | None, at: datetime) -> None:
    row.state, row.ended_reason, row.ended_by, row.ended_at = "ended", reason, actor_id, at


async def _open_row(session: AsyncSession, grant_id: uuid.UUID, user_id: uuid.UUID) -> ContentLicence | None:
    return (await session.execute(select(ContentLicence).where(
        ContentLicence.grant_id == grant_id, ContentLicence.user_id == user_id, ContentLicence.state != "ended"))).scalar_one_or_none()


async def fill_waiting(session: AsyncSession, grant: ContentGrant) -> int:
    """Give free student seats to the oldest waiting students. Returns how many got one."""
    if grant.status != "active":
        return 0
    free = await _free(session, grant, "student")
    q = (select(ContentLicence).where(ContentLicence.grant_id == grant.id, ContentLicence.state == "waiting")
         .order_by(ContentLicence.created_at, ContentLicence.id))
    if free is not None:
        if free == 0:
            return 0
        q = q.limit(free)
    rows = (await session.execute(q)).scalars().all()
    at = now_utc()
    for row in rows:
        row.state, row.started_at = "live", at
    await session.flush()
    return len(rows)


# --- By hand (school admin) ------------------------------------------------------------------------------------------

async def give(session: AsyncSession, actor_id: uuid.UUID, grant_id: uuid.UUID, user_id: uuid.UUID, role: str) -> ContentLicence:
    grant = await lock_grant(session, grant_id)
    if grant.status != "active":
        raise CodedError(status.HTTP_409_CONFLICT, "grant_revoked", "this course was taken back from the school")
    if role not in ROLES:
        raise CodedError(status.HTTP_422_UNPROCESSABLE_ENTITY, "licence_bad_role", "a licence is for a student or a teacher")
    member = (await session.execute(select(Membership.id).where(
        Membership.user_id == user_id, Membership.school_id == grant.school_id, Membership.role == role))).scalar_one_or_none()
    if member is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "licence_person_not_found", f"no {role} with this id in this school")
    row = await _open_row(session, grant.id, user_id)
    if row is not None and row.state == "live":
        raise CodedError(status.HTTP_409_CONFLICT, "licence_exists", "this person already has a licence for this course")
    if await _free(session, grant, role) == 0:
        raise CodedError(status.HTTP_409_CONFLICT, "no_seat_left", "every seat is used: end a licence or ask for more seats")
    at = now_utc()
    if row is not None:  # waiting from a class: the admin gives the seat now (it stays a class licence)
        row.state, row.started_at, row.given_by = "live", at, actor_id
    else:
        row = ContentLicence(grant_id=grant.id, school_id=grant.school_id, user_id=user_id, role=role, source="person",
                             state="live", started_at=at, given_by=actor_id)
        session.add(row)
    _event(session, grant, actor_id, "licences_changed")
    await session.flush()
    return row


async def end(session: AsyncSession, actor_id: uuid.UUID, school_id: uuid.UUID, licence_id: uuid.UUID) -> ContentLicence:
    row = await session.get(ContentLicence, licence_id)
    if row is None or row.school_id != school_id:
        raise CodedError(status.HTTP_404_NOT_FOUND, "licence_not_found", "licence not found")
    grant = await lock_grant(session, row.grant_id)
    await session.refresh(row)
    if row.state == "ended":
        raise CodedError(status.HTTP_409_CONFLICT, "licence_ended", "this licence has already ended")
    if row.source == "class":
        raise CodedError(status.HTTP_409_CONFLICT, "licence_from_class",
                         "this licence comes from a class: remove the student from the class or turn the class licence off")
    _end(row, "revoked", actor_id, now_utc())
    await session.flush()
    await fill_waiting(session, grant)
    _event(session, grant, actor_id, "licences_changed")
    return row


# --- Whole classes -----------------------------------------------------------------------------------------------------

async def _class_students(session: AsyncSession, class_id: uuid.UUID) -> list[uuid.UUID]:
    return list((await session.execute(select(ClassStudent.student_id).where(
        ClassStudent.class_id == class_id, ClassStudent.status == "active").order_by(ClassStudent.decided_at, ClassStudent.created_at))).scalars())


async def class_on(session: AsyncSession, actor_id: uuid.UUID, grant_id: uuid.UUID, class_id: uuid.UUID) -> ContentClassLicence:
    grant = await lock_grant(session, grant_id)
    if grant.status != "active":
        raise CodedError(status.HTTP_409_CONFLICT, "grant_revoked", "this course was taken back from the school")
    cls = await session.get(Class, class_id)
    if cls is None or cls.school_id != grant.school_id:
        raise CodedError(status.HTTP_404_NOT_FOUND, "class_not_found", "class not found")
    if cls.archived_at is not None:
        raise CodedError(status.HTTP_409_CONFLICT, "class_archived", "this class is archived")
    exists = (await session.execute(select(ContentClassLicence.id).where(
        ContentClassLicence.grant_id == grant.id, ContentClassLicence.class_id == class_id, ContentClassLicence.ended_at.is_(None)))).first()
    if exists:
        raise CodedError(status.HTTP_409_CONFLICT, "class_licence_exists", "this class is already licensed for this course")
    cl = ContentClassLicence(grant_id=grant.id, school_id=grant.school_id, class_id=class_id, started_by=actor_id)
    session.add(cl)
    await session.flush()
    for sid in await _class_students(session, class_id):
        await _sync_one(session, grant, sid, actor_id)
    _event(session, grant, actor_id, "licences_changed")
    await session.flush()
    return cl


async def class_off(session: AsyncSession, actor_id: uuid.UUID | None, school_id: uuid.UUID, class_licence_id: uuid.UUID) -> None:
    cl = await session.get(ContentClassLicence, class_licence_id)
    if cl is None or cl.school_id != school_id:
        raise CodedError(status.HTTP_404_NOT_FOUND, "class_licence_not_found", "class licence not found")
    grant = await lock_grant(session, cl.grant_id)
    await session.refresh(cl)
    if cl.ended_at is not None:
        raise CodedError(status.HTTP_409_CONFLICT, "class_licence_ended", "this class licence is already off")
    await _class_off(session, grant, cl, actor_id)
    _event(session, grant, actor_id, "licences_changed")


async def _class_off(session: AsyncSession, grant: ContentGrant, cl: ContentClassLicence, actor_id: uuid.UUID | None) -> None:
    cl.ended_at, cl.ended_by = now_utc(), actor_id
    await session.flush()
    users = (await session.execute(select(ContentLicence.user_id).where(
        ContentLicence.class_licence_id == cl.id, ContentLicence.state != "ended"))).scalars().all()
    for uid in users:  # another licensed class may still cover them
        await _sync_one(session, grant, uid, actor_id, gone_reason="class_licence_off")
    await fill_waiting(session, grant)


async def _covering(session: AsyncSession, grant_id: uuid.UUID, student_id: uuid.UUID) -> list[ContentClassLicence]:
    """Class licences of this grant that are ON, for classes (not archived) where the student is active; oldest first."""
    return list((await session.execute(
        select(ContentClassLicence)
        .join(Class, Class.id == ContentClassLicence.class_id)
        .join(ClassStudent, and_(ClassStudent.class_id == Class.id, ClassStudent.student_id == student_id,
                                 ClassStudent.status == "active"))
        .where(ContentClassLicence.grant_id == grant_id, ContentClassLicence.ended_at.is_(None), Class.archived_at.is_(None))
        .order_by(ContentClassLicence.started_at, ContentClassLicence.id))).scalars())


async def _sync_one(session: AsyncSession, grant: ContentGrant, student_id: uuid.UUID, actor_id: uuid.UUID | None,
                    gone_reason: str = "left_class") -> None:
    """Bring ONE student's licence for ONE (locked) grant in line with their class places."""
    covering = await _covering(session, grant.id, student_id)
    row = await _open_row(session, grant.id, student_id)
    at = now_utc()
    if row is not None and row.source == "person":
        return  # a by-hand licence is kept whatever the classes do
    if not covering:
        if row is not None:
            _end(row, gone_reason, actor_id, at)
            await session.flush()
            await fill_waiting(session, grant)
        return
    if row is not None and row.class_licence_id in {c.id for c in covering}:
        return
    if row is not None:  # moved to another licensed class: same state, same waiting place, no gap
        was_live, started, queued = row.state == "live", row.started_at, row.created_at
        _end(row, "replaced", actor_id, at)
        await session.flush()
        session.add(ContentLicence(grant_id=grant.id, school_id=grant.school_id, user_id=student_id, role="student",
                                   source="class", class_licence_id=covering[0].id, state="live" if was_live else "waiting",
                                   started_at=started if was_live else None, given_by=actor_id, created_at=queued))
        await session.flush()
        return
    free = await _free(session, grant, "student")
    live = free is None or free > 0
    session.add(ContentLicence(grant_id=grant.id, school_id=grant.school_id, user_id=student_id, role="student", source="class",
                               class_licence_id=covering[0].id, state="live" if live else "waiting",
                               started_at=at if live else None, given_by=actor_id))
    await session.flush()


async def sync_student(session: AsyncSession, school_id: uuid.UUID, student_id: uuid.UUID, actor_id: uuid.UUID | None) -> None:
    """Call after ANY change of a student's class places in this school (before the commit)."""
    await session.flush()
    grant_ids = set((await session.execute(select(ContentClassLicence.grant_id).where(
        ContentClassLicence.school_id == school_id, ContentClassLicence.ended_at.is_(None)))).scalars())
    grant_ids |= set((await session.execute(select(ContentLicence.grant_id).where(
        ContentLicence.school_id == school_id, ContentLicence.user_id == student_id, ContentLicence.state != "ended",
        ContentLicence.source == "class"))).scalars())
    for gid in sorted(grant_ids):  # always the same order: no deadlock between two requests
        grant = await lock_grant(session, gid)
        if grant.status == "active":
            await _sync_one(session, grant, student_id, actor_id)


async def class_archived(session: AsyncSession, actor_id: uuid.UUID | None, class_id: uuid.UUID) -> None:
    """Archiving a class turns its class licences off."""
    for cl in (await session.execute(select(ContentClassLicence).where(
            ContentClassLicence.class_id == class_id, ContentClassLicence.ended_at.is_(None)))).scalars().all():
        grant = await lock_grant(session, cl.grant_id)
        await _class_off(session, grant, cl, actor_id)
        _event(session, grant, actor_id, "licences_changed")


async def refill_school(session: AsyncSession, school_id: uuid.UUID) -> None:
    """After a role was removed (its licences went with it): give the freed seats to the waiting line."""
    await session.flush()
    for gid in sorted((await session.execute(select(ContentGrant.id).where(
            ContentGrant.school_id == school_id, ContentGrant.status == "active"))).scalars()):
        await fill_waiting(session, await lock_grant(session, gid))


# --- Owner -------------------------------------------------------------------------------------------------------------

async def set_seats(session: AsyncSession, actor_id: uuid.UUID, grant: ContentGrant, changes: dict) -> ContentLicenceNotice | None:
    """``changes`` holds only ``student_seats`` / ``teacher_seats`` that were sent (None = unlimited). Called with the grant
    already locked. Reducing below what is used ends the newest licences and writes a notice for the school admin."""
    if not changes:
        return None
    for key, value in changes.items():
        setattr(grant, key, value)
    await session.flush()
    at = now_utc()
    ended: dict[str, list[ContentLicence]] = {"student": [], "teacher": []}
    for role in ROLES:
        seats = _seats(grant, role)
        if seats is None:
            continue
        over = await _used(session, grant.id, role) - seats
        if over > 0:
            ended[role] = list((await session.execute(select(ContentLicence).where(
                ContentLicence.grant_id == grant.id, ContentLicence.role == role, ContentLicence.state == "live")
                .order_by(ContentLicence.started_at.desc(), ContentLicence.created_at.desc(), ContentLicence.id.desc())
                .limit(over))).scalars())
    notice = None
    if ended["student"] or ended["teacher"]:
        notice = ContentLicenceNotice(grant_id=grant.id, school_id=grant.school_id, student_count=len(ended["student"]),
                                      teacher_count=len(ended["teacher"]), created_by=actor_id)
        session.add(notice)
        await session.flush()
        for role in ROLES:
            for row in ended[role]:
                _end(row, "seats_reduced", actor_id, at)
                row.notice_id = notice.id
        await session.flush()
        for row in ended["student"]:  # back to the END of the waiting line, while a class still covers them
            if row.source == "class":
                await _sync_one(session, grant, row.user_id, actor_id)
    await fill_waiting(session, grant)
    _event(session, grant, actor_id, "seats_changed")
    await session.flush()
    return notice


async def grant_revoked(session: AsyncSession, actor_id: uuid.UUID, grant: ContentGrant) -> None:
    """Revoking a grant ends every licence and class licence of it (the rows stay as history)."""
    at = now_utc()
    for row in (await session.execute(select(ContentLicence).where(
            ContentLicence.grant_id == grant.id, ContentLicence.state != "ended"))).scalars():
        _end(row, "grant_revoked", actor_id, at)
    for cl in (await session.execute(select(ContentClassLicence).where(
            ContentClassLicence.grant_id == grant.id, ContentClassLicence.ended_at.is_(None)))).scalars():
        cl.ended_at, cl.ended_by = at, actor_id
    await session.flush()


async def has_live(session: AsyncSession, grant_id: uuid.UUID, user_id: uuid.UUID, role: str) -> bool:
    return (await session.execute(select(ContentLicence.id).where(
        ContentLicence.grant_id == grant_id, ContentLicence.user_id == user_id, ContentLicence.role == role,
        ContentLicence.state == "live"))).first() is not None


async def class_courses(session: AsyncSession, class_id: uuid.UUID) -> list[tuple[uuid.UUID, str, int]]:
    """The courses this class is licensed for now: (course id, title, students of THIS class in the waiting line).
    Shown on the class page to the people who see its students (the class page line "Licensed for")."""
    waiting = (select(ContentLicence.class_licence_id, func.count().label("n")).where(ContentLicence.state == "waiting")
               .group_by(ContentLicence.class_licence_id)).subquery()
    rows = await session.execute(
        select(ContentCourse.id, ContentCourse.title, waiting.c.n)
        .select_from(ContentClassLicence)
        .join(ContentGrant, ContentGrant.id == ContentClassLicence.grant_id)
        .join(ContentCourse, ContentCourse.id == ContentGrant.course_id)
        .outerjoin(waiting, waiting.c.class_licence_id == ContentClassLicence.id)
        .where(ContentClassLicence.class_id == class_id, ContentClassLicence.ended_at.is_(None), ContentGrant.status == "active")
        .order_by(func.lower(ContentCourse.title)))
    return [(cid, title, n or 0) for cid, title, n in rows.all()]
