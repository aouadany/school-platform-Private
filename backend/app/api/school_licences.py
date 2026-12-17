"""Licences of ONE school (group 5d): the school admin gives and ends licences, for one student, one teacher or a whole
class, and reads the notices left when the owner reduced seats. Rules: app/licences.py and docs/GROUP-5-PLAN.md section 12.

School admins only. The OWNER is refused here even though the school door lets the owner in: the owner sees numbers
only, never the names of students or teachers (owner answer D). A school never learns about another school's grants."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import licences
from app.api.errors import CodedError
from app.api.schemas import (
    ClassLicenceIn, ClassLicenceOut, LicenceIn, LicenceNoticeOut, LicenceOut, LicencesOut,
)
from app.db import get_session
from app.models import (
    Class, ClassStudent, ContentClassLicence, ContentCourse, ContentGrant, ContentLicence, ContentLicenceNotice, User,
)
from app.content_grants import is_live
from app.school_access import ADMIN, Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}", tags=["school licences"])

_ADMIN = school_actor(ADMIN)


async def admins(actor: Actor = Depends(_ADMIN)) -> Actor:
    if actor.is_owner:
        raise CodedError(status.HTTP_403_FORBIDDEN, "owner_numbers_only", "the owner sees seat numbers only, not names")
    return actor


async def _grant(session: AsyncSession, school_id: uuid.UUID, course_id: uuid.UUID) -> tuple[ContentGrant, ContentCourse]:
    """The ACTIVE grant of this course to this school (it may not have started yet: the admin can prepare)."""
    row = (await session.execute(select(ContentGrant, ContentCourse).join(ContentCourse, ContentCourse.id == ContentGrant.course_id)
                                 .where(ContentGrant.school_id == school_id, ContentGrant.course_id == course_id,
                                        ContentGrant.status == "active"))).first()
    if row is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "course_not_found", "course not found")
    return row[0], row[1]


def _licence_out(r: ContentLicence, name: str, class_name: str | None, position: int | None = None) -> LicenceOut:
    return LicenceOut(id=r.id, user_id=r.user_id, name=name, role=r.role, source=r.source, class_name=class_name, state=r.state,
                      created_at=r.created_at, started_at=r.started_at, ended_at=r.ended_at, ended_reason=r.ended_reason,
                      waiting_position=position)


async def _licence_rows(session: AsyncSession, where, order, limit: int | None = None) -> list[tuple]:
    q = (select(ContentLicence, User.display_name, Class.name)
         .join(User, User.id == ContentLicence.user_id)
         .outerjoin(ContentClassLicence, ContentClassLicence.id == ContentLicence.class_licence_id)
         .outerjoin(Class, Class.id == ContentClassLicence.class_id)
         .where(*where).order_by(*order))
    return list((await session.execute(q.limit(limit) if limit else q)).all())


async def _notices(session: AsyncSession, school_id: uuid.UUID, grant_id: uuid.UUID | None = None) -> list[LicenceNoticeOut]:
    q = (select(ContentLicenceNotice, ContentCourse.id, ContentCourse.title)
         .join(ContentGrant, ContentGrant.id == ContentLicenceNotice.grant_id)
         .join(ContentCourse, ContentCourse.id == ContentGrant.course_id)
         .where(ContentLicenceNotice.school_id == school_id, ContentLicenceNotice.dismissed_at.is_(None))
         .order_by(ContentLicenceNotice.created_at.desc()))
    if grant_id is not None:
        q = q.where(ContentLicenceNotice.grant_id == grant_id)
    out = []
    for n, course_id, title in (await session.execute(q)).all():
        names = (await session.execute(select(User.display_name).join(ContentLicence, ContentLicence.user_id == User.id)
                                       .where(ContentLicence.notice_id == n.id).order_by(User.display_name))).scalars().all()
        out.append(LicenceNoticeOut(id=n.id, course_id=course_id, course_title=title, student_count=n.student_count,
                                    teacher_count=n.teacher_count, created_at=n.created_at, names=list(names)))
    return out


async def _view(session: AsyncSession, school_id: uuid.UUID, course_id: uuid.UUID) -> LicencesOut:
    grant, course = await _grant(session, school_id, course_id)
    n = await licences.counts(session, [grant.id])
    open_rows = await _licence_rows(session, [ContentLicence.grant_id == grant.id, ContentLicence.state != "ended"],
                                    [ContentLicence.state, ContentLicence.created_at, ContentLicence.id])
    people, place = [], 0
    for r, name, cname in open_rows:
        if r.state == "waiting":
            place += 1
        people.append(_licence_out(r, name, cname, place if r.state == "waiting" else None))
    people.sort(key=lambda p: (p.state != "live", p.waiting_position or 0, p.role, p.name.lower()))
    ended = [_licence_out(r, name, cname) for r, name, cname in await _licence_rows(
        session, [ContentLicence.grant_id == grant.id, ContentLicence.state == "ended", ContentLicence.ended_reason != "replaced"],
        [ContentLicence.ended_at.desc(), ContentLicence.id], limit=100)]
    active = (select(ClassStudent.class_id, func.count().label("n")).where(ClassStudent.status == "active")
              .group_by(ClassStudent.class_id)).subquery()
    classes = [ClassLicenceOut(id=cl.id, class_id=cl.class_id, class_name=name, started_at=cl.started_at, students=k or 0)
               for cl, name, k in (await session.execute(
                   select(ContentClassLicence, Class.name, active.c.n).join(Class, Class.id == ContentClassLicence.class_id)
                   .outerjoin(active, active.c.class_id == Class.id)
                   .where(ContentClassLicence.grant_id == grant.id, ContentClassLicence.ended_at.is_(None))
                   .order_by(func.lower(Class.name)))).all()]
    return LicencesOut(course_id=course.id, title=course.title, grant_live=is_live(grant, datetime.now(timezone.utc)),
                       student_seats=grant.student_seats, teacher_seats=grant.teacher_seats,
                       students_used=n.get((grant.id, "student", "live"), 0), students_waiting=n.get((grant.id, "student", "waiting"), 0),
                       teachers_used=n.get((grant.id, "teacher", "live"), 0), people=people, ended=ended, classes=classes,
                       notices=await _notices(session, school_id, grant.id))


async def _commit(session: AsyncSession) -> None:
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise CodedError(status.HTTP_409_CONFLICT, "content_conflict", "something changed at the same time; nothing was saved")


@router.get("/content/{course_id}/licences", response_model=LicencesOut)
async def view(course_id: uuid.UUID, actor: Actor = Depends(admins), session: AsyncSession = Depends(get_session)) -> LicencesOut:
    return await _view(session, actor.school.id, course_id)


@router.post("/content/{course_id}/licences", response_model=LicencesOut)
async def give(course_id: uuid.UUID, body: LicenceIn, actor: Actor = Depends(admins),
               session: AsyncSession = Depends(get_session)) -> LicencesOut:
    grant, _ = await _grant(session, actor.school.id, course_id)
    await licences.give(session, actor.user.id, grant.id, body.user_id, body.role)
    await _commit(session)
    return await _view(session, actor.school.id, course_id)


@router.post("/licences/{licence_id}/end", response_model=LicencesOut)
async def end(licence_id: uuid.UUID, actor: Actor = Depends(admins), session: AsyncSession = Depends(get_session)) -> LicencesOut:
    row = await licences.end(session, actor.user.id, actor.school.id, licence_id)
    course_id = (await session.get(ContentGrant, row.grant_id)).course_id
    await _commit(session)
    return await _view(session, actor.school.id, course_id)


@router.post("/content/{course_id}/class-licences", response_model=LicencesOut)
async def class_on(course_id: uuid.UUID, body: ClassLicenceIn, actor: Actor = Depends(admins),
                   session: AsyncSession = Depends(get_session)) -> LicencesOut:
    grant, _ = await _grant(session, actor.school.id, course_id)
    await licences.class_on(session, actor.user.id, grant.id, body.class_id)
    await _commit(session)
    return await _view(session, actor.school.id, course_id)


@router.post("/class-licences/{class_licence_id}/end", response_model=LicencesOut)
async def class_off(class_licence_id: uuid.UUID, actor: Actor = Depends(admins),
                    session: AsyncSession = Depends(get_session)) -> LicencesOut:
    await licences.class_off(session, actor.user.id, actor.school.id, class_licence_id)
    cl = await session.get(ContentClassLicence, class_licence_id)
    course_id = (await session.get(ContentGrant, cl.grant_id)).course_id
    await _commit(session)
    return await _view(session, actor.school.id, course_id)


@router.get("/licence-notices", response_model=list[LicenceNoticeOut])
async def notices(actor: Actor = Depends(admins), session: AsyncSession = Depends(get_session)) -> list[LicenceNoticeOut]:
    return await _notices(session, actor.school.id)


@router.post("/licence-notices/{notice_id}/dismiss", response_model=list[LicenceNoticeOut])
async def dismiss(notice_id: uuid.UUID, actor: Actor = Depends(admins), session: AsyncSession = Depends(get_session)) -> list[LicenceNoticeOut]:
    n = await session.get(ContentLicenceNotice, notice_id)
    if n is None or n.school_id != actor.school.id:
        raise CodedError(status.HTTP_404_NOT_FOUND, "notice_not_found", "notice not found")
    if n.dismissed_at is None:
        n.dismissed_at, n.dismissed_by = datetime.now(timezone.utc), actor.user.id
        await session.commit()
    return await _notices(session, actor.school.id)
