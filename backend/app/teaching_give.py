"""Giving a teacher's course to a class, groups of the class, or chosen students of the class (group 7b). Plan:
docs/GROUP-7-PLAN.md decision 7 and section 8 (all as recommended).

Who gives: the course's author and co-editors, to the classes they TEACH; a school admin, to any class of the school
(question 1). A co-teacher of the class who is not an editor SEES the course, read only (question 2). Several targets add
up (Group A + Sam); a student reached twice gets the course once.

The whole class and groups are LIVE: who is in them NOW gets the course; a student who leaves loses access (their results
are kept). Chosen students are a fixed list (still only while they are active in the class).

Dates per target: available from / until. After "until": read-only (default, question 3) or closed. The course must also
be published: a draft or hidden course gives nothing (giving a draft prepares it). Nothing here gives a licence: a lesson
from Our content still needs the student's own licence (5d), and the teacher is warned when students have none."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import datetime

from fastapi import status
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import teaching
from app.api.errors import CodedError
from app.class_groups import active_ids
from app.models import (
    Class, ClassGroup, ClassGroupMember, ClassStudent, ClassTeacher, ContentCourse, ContentGrant, ContentLicence, CourseAssignment,
    TeachingCourse, TeachingItem, User,
)
from app.school_access import Actor

MAX_ASSIGNMENTS = 300  # per course


def _err(code: int, error: str, detail: str) -> CodedError:
    return CodedError(code, error, detail)


def taught_classes(actor: Actor):
    return select(ClassTeacher.class_id).where(ClassTeacher.school_id == actor.school.id, ClassTeacher.teacher_id == actor.user.id)


async def give_choices(session: AsyncSession, actor: Actor, course_id: uuid.UUID) -> list[dict]:
    """The classes this person may give the course to (live classes only)."""
    acc = await teaching.access(session, actor, course_id)
    if not acc.can_edit:
        return []
    q = select(Class.id, Class.name).where(Class.school_id == actor.school.id, Class.archived_at.is_(None))
    if not actor.is_admin:
        q = q.where(Class.id.in_(taught_classes(actor)))
    return [{"id": i, "name": n} for i, n in (await session.execute(q.order_by(func.lower(Class.name), Class.id))).all()]


async def _may_give_to(session: AsyncSession, actor: Actor, class_id: uuid.UUID) -> bool:
    if actor.is_admin:
        return True
    return (await session.execute(taught_classes(actor).where(ClassTeacher.class_id == class_id))).first() is not None


def window_state(a: CourseAssignment, now: datetime) -> str:
    """open / upcoming / read_only / closed for one target at ``now``."""
    if a.available_from and a.available_from > now:
        return "upcoming"
    if a.available_until and a.available_until <= now:
        return "read_only" if a.after_until == "read_only" else "closed"
    return "open"


# --- The teacher's side -------------------------------------------------------------------------------------------------

async def list_given(session: AsyncSession, actor: Actor, course_id: uuid.UUID) -> dict:
    acc = await teaching.access(session, actor, course_id)
    now = teaching.now_utc()
    rows = (await session.execute(
        select(CourseAssignment, Class, ClassGroup, User)
        .join(Class, Class.id == CourseAssignment.class_id)
        .outerjoin(ClassGroup, ClassGroup.id == CourseAssignment.group_id)
        .outerjoin(User, User.id == CourseAssignment.student_id)
        .where(CourseAssignment.course_id == acc.course.id)
        .order_by(func.lower(Class.name), Class.id, CourseAssignment.target, func.lower(func.coalesce(ClassGroup.name, User.display_name, "")),
                  CourseAssignment.id))).all()
    taught = set((await session.execute(taught_classes(actor))).scalars())
    out = []
    for a, cls, grp, stu in rows:
        out.append({
            "id": a.id, "class_id": cls.id, "class_name": cls.name, "class_archived": cls.archived_at is not None,
            "target": a.target, "group_id": a.group_id, "group_name": grp.name if grp else None,
            "group_archived": bool(grp and grp.archived_at), "student_id": a.student_id,
            "student_name": stu.display_name if stu else None,
            "available_from": a.available_from, "available_until": a.available_until, "after_until": a.after_until,
            "state": window_state(a, now),
            "can_change": acc.can_edit and (actor.is_admin or cls.id in taught),
        })
    return {"assignments": out, "warnings": await licence_warnings(session, acc.course), "reached": await _reach_count(session, acc.course)}


def _reach_condition(course_id: uuid.UUID):
    """SQL condition on (CourseAssignment a, ClassStudent cs): the student cs is reached by a (not counting dates)."""
    member = exists().where(ClassGroupMember.group_id == CourseAssignment.group_id,
                            ClassGroupMember.student_id == ClassStudent.student_id)
    live_group = exists().where(ClassGroup.id == CourseAssignment.group_id, ClassGroup.archived_at.is_(None))
    return and_(CourseAssignment.course_id == course_id, ClassStudent.class_id == CourseAssignment.class_id,
                ClassStudent.status == "active",
                or_(CourseAssignment.target == "class",
                    and_(CourseAssignment.target == "student", CourseAssignment.student_id == ClassStudent.student_id),
                    and_(CourseAssignment.target == "group", live_group, member)))


def _reached_students(course: TeachingCourse):
    return (select(ClassStudent.student_id).distinct()
            .join(CourseAssignment, _reach_condition(course.id))
            .join(Class, and_(Class.id == ClassStudent.class_id, Class.archived_at.is_(None))))


async def _reach_count(session: AsyncSession, course: TeachingCourse) -> int:
    return (await session.execute(select(func.count()).select_from(_reached_students(course).subquery()))).scalar_one()


async def licence_warnings(session: AsyncSession, course: TeachingCourse) -> list[dict]:
    """For each course of Our content a lesson item uses: how many students the course reaches have NO live student
    licence for it ("12 of 25 students have no licence for Capacitors")."""
    ids = set()
    for p in (await session.execute(select(TeachingItem.payload).where(TeachingItem.course_id == course.id,
                                                                       TeachingItem.kind == "lesson"))).scalars():
        cid = teaching._uuid((p or {}).get("content_course_id"))
        if cid:
            ids.add(cid)
    if not ids:
        return []
    reached = _reached_students(course).subquery()
    total = (await session.execute(select(func.count()).select_from(reached))).scalar_one()
    if not total:
        return []
    out = []
    for cid, title in (await session.execute(select(ContentCourse.id, ContentCourse.title).where(ContentCourse.id.in_(ids))
                                              .order_by(func.lower(ContentCourse.title)))).all():
        with_licence = select(ContentLicence.user_id).where(
            ContentLicence.school_id == course.school_id, ContentLicence.role == "student", ContentLicence.state == "live",
            ContentLicence.grant_id.in_(select_grants(cid, course.school_id)))
        missing = (await session.execute(select(func.count()).select_from(reached).where(
            reached.c.student_id.not_in(with_licence)))).scalar_one()
        if missing:
            out.append({"content_course_id": cid, "title": title, "missing": missing, "total": total})
    return out


def select_grants(content_course_id: uuid.UUID, school_id: uuid.UUID):
    return select(ContentGrant.id).where(ContentGrant.course_id == content_course_id, ContentGrant.school_id == school_id)


@dataclass
class Window:
    available_from: datetime | None
    available_until: datetime | None
    after_until: str


async def give(session: AsyncSession, actor: Actor, course_id: uuid.UUID, class_id: uuid.UUID, whole_class: bool,
               group_ids: list[uuid.UUID], student_ids: list[uuid.UUID], window: Window) -> int:
    """Give the course to targets of ONE class. A target that already has it gets the new dates. Returns how many
    targets were added or changed."""
    course = await teaching.editable(session, actor, course_id)
    teaching._check_dates(window.available_from, window.available_until)
    cls = (await session.execute(select(Class).where(Class.id == class_id, Class.school_id == actor.school.id))).scalar_one_or_none()
    if cls is None or not await _may_give_to(session, actor, class_id):
        raise _err(status.HTTP_403_FORBIDDEN, "not_your_class", "give a course only to a class you teach")
    if cls.archived_at is not None:
        raise _err(status.HTTP_409_CONFLICT, "class_archived", "this class is archived")
    group_ids, student_ids = list(dict.fromkeys(group_ids)), list(dict.fromkeys(student_ids))
    if not whole_class and not group_ids and not student_ids:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "no_target", "choose the whole class, groups or students")
    if group_ids:
        ok = set((await session.execute(select(ClassGroup.id).where(
            ClassGroup.class_id == class_id, ClassGroup.archived_at.is_(None), ClassGroup.id.in_(group_ids)))).scalars())
        if set(group_ids) - ok:
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "group_not_found", "every group must be a live group of this class")
    if student_ids:
        ok = set((await session.execute(active_ids(class_id).where(ClassStudent.student_id.in_(student_ids)))).scalars())
        if set(student_ids) - ok:
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "not_in_class", "every student must be in this class")
    existing = list((await session.execute(select(CourseAssignment).where(
        CourseAssignment.course_id == course.id, CourseAssignment.class_id == class_id))).scalars())
    wanted = ([("class", None, None)] if whole_class else []) + [("group", g, None) for g in group_ids] \
        + [("student", None, s) for s in student_ids]
    have = {(a.target, a.group_id, a.student_id): a for a in existing}
    n_all = (await session.execute(select(func.count()).where(CourseAssignment.course_id == course.id))).scalar_one()
    if n_all + sum(1 for k in wanted if k not in have) > MAX_ASSIGNMENTS:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "too_many", f"a course is given to at most {MAX_ASSIGNMENTS} targets")
    now = teaching.now_utc()
    for key in wanted:
        a = have.get(key)
        if a is None:
            a = CourseAssignment(course_id=course.id, school_id=course.school_id, class_id=class_id, target=key[0],
                                 group_id=key[1], student_id=key[2], created_by=actor.user.id)
            session.add(a)
        a.available_from, a.available_until, a.after_until = window.available_from, window.available_until, window.after_until
        a.updated_at = now
    teaching._touch(course)
    await session.flush()
    return len(wanted)


async def _assignment(session: AsyncSession, actor: Actor, course_id: uuid.UUID, assignment_id: uuid.UUID) -> CourseAssignment:
    course = await teaching.editable(session, actor, course_id)
    a = (await session.execute(select(CourseAssignment).where(CourseAssignment.id == assignment_id,
                                                              CourseAssignment.course_id == course.id))).scalar_one_or_none()
    if a is None:
        raise _err(status.HTTP_404_NOT_FOUND, "assignment_not_found", "not found")
    if not await _may_give_to(session, actor, a.class_id):
        raise _err(status.HTTP_403_FORBIDDEN, "not_your_class", "only a teacher of this class or a school admin changes this")
    teaching._touch(course)
    return a


async def change(session: AsyncSession, actor: Actor, course_id: uuid.UUID, assignment_id: uuid.UUID, window: Window) -> None:
    a = await _assignment(session, actor, course_id, assignment_id)
    teaching._check_dates(window.available_from, window.available_until)
    a.available_from, a.available_until, a.after_until = window.available_from, window.available_until, window.after_until
    a.updated_at = teaching.now_utc()


async def take_back(session: AsyncSession, actor: Actor, course_id: uuid.UUID, assignment_id: uuid.UUID) -> None:
    """The target no longer gets the course. What students did is kept (item_progress, the LRS)."""
    await session.delete(await _assignment(session, actor, course_id, assignment_id))


async def given_to_names(session: AsyncSession, course_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    """Course -> the names of the (live) classes it is given to, for the courses list."""
    out: dict[uuid.UUID, list[str]] = {c: [] for c in course_ids}
    if course_ids:
        rows = await session.execute(select(CourseAssignment.course_id, Class.name).distinct()
                                     .join(Class, Class.id == CourseAssignment.class_id)
                                     .where(CourseAssignment.course_id.in_(course_ids), Class.archived_at.is_(None)))
        for cid, name in rows.all():
            out[cid].append(name)
    return {c: sorted(v, key=str.lower) for c, v in out.items()}


# --- The student's side -------------------------------------------------------------------------------------------------

RANK = {"open": 0, "read_only": 1, "upcoming": 2, "closed": 3}


async def student_courses(session: AsyncSession, school_id: uuid.UUID, student_id: uuid.UUID,
                          now: datetime | None = None) -> dict[uuid.UUID, dict]:
    """Every PUBLISHED teacher's course this student is reached by now, with the best window of all their targets:
    course id -> {course, state, available_from, available_until}. Closed ones are left out."""
    now = now or teaching.now_utc()
    rows = (await session.execute(
        select(CourseAssignment, TeachingCourse)
        .join(TeachingCourse, TeachingCourse.id == CourseAssignment.course_id)
        .join(ClassStudent, _reach_condition(CourseAssignment.course_id))
        .join(Class, and_(Class.id == ClassStudent.class_id, Class.archived_at.is_(None)))
        .where(CourseAssignment.school_id == school_id, ClassStudent.student_id == student_id,
               TeachingCourse.state == "published"))).all()
    best: dict[uuid.UUID, dict] = {}
    for a, course in rows:
        st = window_state(a, now)
        cur = best.get(course.id)
        if cur is None or RANK[st] < RANK[cur["state"]]:
            best[course.id] = {"course": course, "state": st, "available_from": a.available_from, "available_until": a.available_until}
        elif RANK[st] == RANK[cur["state"]]:  # same state: the widest window
            if st == "upcoming" and a.available_from < cur["available_from"]:
                cur["available_from"] = a.available_from
            if st == "open" and cur["available_until"] is not None and (a.available_until is None or a.available_until > cur["available_until"]):
                cur["available_until"] = a.available_until
    return {k: v for k, v in best.items() if v["state"] != "closed"}
