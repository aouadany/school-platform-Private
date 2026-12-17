"""Courses, versions and grants after upload (group 5b). Rules: docs/GROUP-5-PLAN.md sections 2-4.

- A course is edited (title, three free-text tags), retired or made active again by the owner. It is never deleted.
- Versions: the owner publishes a draft or a withdrawn version, or withdraws the published one. At most one version is
  published (publishing one withdraws the other in the SAME transaction; the database enforces it). A DRAFT must keep every
  AU id any version ever published (the tracking ids never change); a WITHDRAWN version was published before and may be
  published again (going back to the previous version).
- Grants: one school, one whole course, a start and an optional end; at most one ACTIVE grant per course and school.
  Revoking keeps the row (history). Nothing is granted by default.
- ``live_condition`` / ``is_live`` are the ONE definition of "this school may use this course now", used by every read
  (and, in 5c, by every link): active, started, not ended. A school also sees a course only while the course is active and
  has a published version.
- Every change that matters writes a ``content_events`` line (no package text, no personal data beyond the actor id)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import status
from sqlalchemy import and_, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import licences
from app.api.errors import CodedError
from app.models import ContentCourse, ContentEvent, ContentGrant, ContentLicence, ContentVersion, School, User

TAGS = ("subject", "grade", "chapter")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def live_condition(now: datetime):
    """SQL condition on ``ContentGrant``: the grant gives access at ``now``."""
    return and_(ContentGrant.status == "active", ContentGrant.starts_at <= now,
                or_(ContentGrant.ends_at.is_(None), ContentGrant.ends_at > now))


def is_live(grant: ContentGrant, now: datetime) -> bool:
    """The same rule as ``live_condition``, for a grant already loaded."""
    return grant.status == "active" and grant.starts_at <= now and (grant.ends_at is None or now < grant.ends_at)


def _event(session: AsyncSession, actor: User, course_id: uuid.UUID, action: str, *, version_id=None, school_id=None) -> None:
    session.add(ContentEvent(course_id=course_id, version_id=version_id, school_id=school_id, actor_id=actor.id, action=action))


async def get_course(session: AsyncSession, course_id: uuid.UUID) -> ContentCourse:
    course = await session.get(ContentCourse, course_id)
    if course is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "course_not_found", "course not found")
    return course


# --- Courses -------------------------------------------------------------------------------------------------------

async def edit_course(session: AsyncSession, course: ContentCourse, changes: dict) -> ContentCourse:
    """``changes`` holds only the fields that were sent. Tags: an empty text clears the tag."""
    if "title" in changes:
        title = (changes["title"] or "").strip()
        if not title:
            raise CodedError(status.HTTP_422_UNPROCESSABLE_ENTITY, "course_title_required", "a course needs a title")
        course.title = title
    for tag in TAGS:
        if tag in changes:
            setattr(course, tag, (changes[tag] or "").strip() or None)
    if "status" in changes:
        course.status = changes["status"]
    await session.commit()
    return course


# --- Versions ------------------------------------------------------------------------------------------------------

async def _get_version(session: AsyncSession, version_id: uuid.UUID) -> ContentVersion:
    version = await session.get(ContentVersion, version_id)
    if version is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "version_not_found", "version not found")
    return version


async def publish_version(session: AsyncSession, actor: User, version_id: uuid.UUID) -> ContentVersion:
    version = await _get_version(session, version_id)
    if version.status == "published":
        return version
    if version.published_at is None:  # a draft: it must keep every AU id ever published for this course
        rows = (await session.execute(select(ContentVersion.au_ids).where(
            ContentVersion.course_id == version.course_id, ContentVersion.published_at.is_not(None)))).scalars()
        missing = sorted({a for ids in rows for a in ids} - set(version.au_ids))
        if missing:
            raise CodedError(status.HTTP_422_UNPROCESSABLE_ENTITY, "au_ids_missing",
                             "this draft lacks activity ids of a published version: " + ", ".join(missing[:20]))
    now = now_utc()
    try:
        current = (await session.execute(select(ContentVersion).where(
            ContentVersion.course_id == version.course_id, ContentVersion.status == "published"))).scalars().all()
        for old in current:
            old.status = "withdrawn"
            _event(session, actor, old.course_id, "withdrawn", version_id=old.id)
        await session.flush()
        version.status = "published"
        version.published_at = now
        _event(session, actor, version.course_id, "published", version_id=version.id)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise CodedError(status.HTTP_409_CONFLICT, "content_conflict", "something changed at the same time; nothing was saved")
    return version


async def withdraw_version(session: AsyncSession, actor: User, version_id: uuid.UUID) -> ContentVersion:
    version = await _get_version(session, version_id)
    if version.status != "published":
        raise CodedError(status.HTTP_409_CONFLICT, "version_not_published", "only the published version can be withdrawn")
    version.status = "withdrawn"
    _event(session, actor, version.course_id, "withdrawn", version_id=version.id)
    await session.commit()
    return version


# --- Grants --------------------------------------------------------------------------------------------------------

def _check_period(starts_at: datetime, ends_at: datetime | None) -> None:
    if starts_at.tzinfo is None or (ends_at is not None and ends_at.tzinfo is None):
        raise CodedError(status.HTTP_422_UNPROCESSABLE_ENTITY, "grant_bad_period", "dates need a time zone")
    if ends_at is not None and ends_at <= starts_at:
        raise CodedError(status.HTTP_422_UNPROCESSABLE_ENTITY, "grant_bad_period", "the end must be after the start")


async def grant(session: AsyncSession, actor: User, course: ContentCourse, school_id: uuid.UUID,
                starts_at: datetime | None, ends_at: datetime | None, student_seats: int | None = None,
                teacher_seats: int | None = None) -> ContentGrant:
    if course.status != "active":
        raise CodedError(status.HTTP_409_CONFLICT, "course_retired", "a retired course cannot be granted")
    if await session.get(School, school_id) is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "school_not_found", "school not found")
    starts_at = starts_at or now_utc()
    _check_period(starts_at, ends_at)
    row = ContentGrant(course_id=course.id, school_id=school_id, starts_at=starts_at, ends_at=ends_at, granted_by=actor.id,
                       student_seats=student_seats, teacher_seats=teacher_seats)
    try:
        session.add(row)
        await session.flush()
        _event(session, actor, course.id, "granted", school_id=school_id)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise CodedError(status.HTTP_409_CONFLICT, "grant_exists",
                         "this school already has this course: change the dates of that grant, or revoke it first")
    return row


async def _active_grant(session: AsyncSession, grant_id: uuid.UUID) -> ContentGrant:
    """The grant, LOCKED for this transaction (licence counts depend on it, 5d)."""
    row = (await session.execute(select(ContentGrant).where(ContentGrant.id == grant_id).with_for_update())).scalar_one_or_none()
    if row is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "grant_not_found", "grant not found")
    if row.status != "active":
        raise CodedError(status.HTTP_409_CONFLICT, "grant_revoked", "this grant was revoked; make a new one")
    return row


async def change_grant(session: AsyncSession, actor: User, grant_id: uuid.UUID, dates: tuple[datetime, datetime | None] | None,
                       seats: dict | None = None) -> ContentGrant:
    """``dates`` = (start, end) or None to keep them; ``seats`` = only the seat numbers that were sent (5d)."""
    row = await _active_grant(session, grant_id)
    if dates is not None:
        _check_period(*dates)
        row.starts_at, row.ends_at = dates
        _event(session, actor, row.course_id, "grant_changed", school_id=row.school_id)
    seats = {k: v for k, v in (seats or {}).items() if getattr(row, k) != v}
    if seats:
        await licences.set_seats(session, actor.id, row, seats)
    await session.commit()
    return row


async def revoke_grant(session: AsyncSession, actor: User, grant_id: uuid.UUID) -> ContentGrant:
    row = await _active_grant(session, grant_id)
    row.status, row.revoked_at, row.revoked_by = "revoked", now_utc(), actor.id
    await licences.grant_revoked(session, actor.id, row)  # 5d: every licence of it ends
    _event(session, actor, row.course_id, "revoked", school_id=row.school_id)
    await session.commit()
    return row


# --- What a school sees --------------------------------------------------------------------------------------------

async def school_courses(session: AsyncSession, school_id: uuid.UUID, now: datetime | None = None,
                         teacher_id: uuid.UUID | None = None) -> list[tuple]:
    """(course, grant, published version) for every course this school may use NOW: a live grant, the course active, a
    published version. Nothing about other schools, drafts or withdrawn versions. ``teacher_id``: only the courses this
    teacher holds a LIVE teacher licence for (5d, owner answer C); school admins and the owner pass None."""
    now = now or now_utc()
    published = (select(ContentVersion).where(ContentVersion.status == "published")).subquery()
    q = (select(ContentCourse, ContentGrant, published.c.number, published.c.au_count)
         .join(ContentGrant, ContentGrant.course_id == ContentCourse.id)
         .join(published, published.c.course_id == ContentCourse.id)
         .where(ContentGrant.school_id == school_id, live_condition(now), ContentCourse.status == "active"))
    if teacher_id is not None:
        q = q.join(ContentLicence, and_(ContentLicence.grant_id == ContentGrant.id, ContentLicence.user_id == teacher_id,
                                        ContentLicence.role == "teacher", ContentLicence.state == "live"))
    rows = await session.execute(q.order_by(func.lower(ContentCourse.title), ContentCourse.id))
    return list(rows.all())


async def live_school_counts(session: AsyncSession, now: datetime | None = None) -> dict[uuid.UUID, int]:
    """For the owner's course list: how many schools may use each course now (live grants)."""
    now = now or now_utc()
    rows = await session.execute(select(ContentGrant.course_id, func.count()).where(live_condition(now)).group_by(ContentGrant.course_id))
    return {cid: n for cid, n in rows.all()}

