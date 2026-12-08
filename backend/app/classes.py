"""Class rules in ONE place (group 4a): who sees which class, who may change it, who may reset a student's password.

Who sees a class in a school (a person with several roles gets the union):
- school admin (and the owner): every class of the school.
- teacher: the classes they teach.
- coordinator: the classes that one of THEIR assigned teachers teaches (read only).
- student: the classes they are an ACTIVE member of (not archived).
Everyone else: the class does not exist (404). A class of another school is never visible: every query filters on
the actor's school and the database keeps the children inside it.

Password resets by a teacher or coordinator (owner 2026-12-07): only for a student who is ACTIVE in a class the actor
may reach (teacher: their own class; coordinator: a class of their assigned teachers), the class is not archived, the
person holds ONLY the Student role in this school and belongs to no other school, and is not the actor. The power is
recomputed on every request, so it ends at once when the student leaves, the class is archived, or the teacher is
unassigned or removed from the class. A school admin (or the owner) keeps the general rule of can_manage_account."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas import ChildOut, ClassOut, RosterRowOut
from app.models import Class, ClassStudent, ClassTeacher, CoordinatorTeacher, User
from app.school_access import Actor, can_manage_account, roles_in_school, schools_of


def _taught_by_my_teachers(actor: Actor):
    """Class ids taught by a teacher assigned to this coordinator."""
    return select(ClassTeacher.class_id).where(
        ClassTeacher.school_id == actor.school.id,
        ClassTeacher.teacher_id.in_(select(CoordinatorTeacher.teacher_id).where(
            CoordinatorTeacher.school_id == actor.school.id, CoordinatorTeacher.coordinator_id == actor.user.id)))


def visible_filter(actor: Actor):
    """SQL condition on Class for the classes this actor sees (None = all of the school's classes)."""
    if actor.is_admin:
        return None
    parts = []
    if "teacher" in actor.roles:
        parts.append(Class.id.in_(select(ClassTeacher.class_id).where(
            ClassTeacher.school_id == actor.school.id, ClassTeacher.teacher_id == actor.user.id)))
    if "coordinator" in actor.roles:
        parts.append(Class.id.in_(_taught_by_my_teachers(actor)))
    if "student" in actor.roles:
        parts.append(Class.id.in_(select(ClassStudent.class_id).where(
            ClassStudent.school_id == actor.school.id, ClassStudent.student_id == actor.user.id,
            ClassStudent.status == "active")) & Class.archived_at.is_(None))
    if not parts:
        return Class.id.in_([])  # nothing
    cond = parts[0]
    for p in parts[1:]:
        cond = cond | p
    return cond


@dataclass
class ClassAccess:
    cls: Class
    can_edit: bool  # admin or a teacher of the class
    can_roster: bool  # may see the student list: admin, teacher of the class, coordinator of the class's teacher
    is_teacher: bool
    is_coordinator: bool


async def access(session: AsyncSession, actor: Actor, class_id: uuid.UUID) -> ClassAccess:
    """The class and what the actor may do with it, or 404 (the same answer for 'no such class' and 'not yours')."""
    cls = (await session.execute(select(Class).where(Class.id == class_id, Class.school_id == actor.school.id))).scalar_one_or_none()
    if cls is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "class not found")
    is_teacher = "teacher" in actor.roles and (await session.execute(select(ClassTeacher.id).where(
        ClassTeacher.class_id == cls.id, ClassTeacher.teacher_id == actor.user.id))).first() is not None
    is_coord = "coordinator" in actor.roles and cls.id in set((await session.execute(_taught_by_my_teachers(actor))).scalars())
    is_student = "student" in actor.roles and cls.archived_at is None and (await session.execute(select(ClassStudent.id).where(
        ClassStudent.class_id == cls.id, ClassStudent.student_id == actor.user.id, ClassStudent.status == "active"))).first() is not None
    if not (actor.is_admin or is_teacher or is_coord or is_student):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "class not found")
    return ClassAccess(cls, actor.is_admin or is_teacher, actor.is_admin or is_teacher or is_coord, is_teacher, is_coord)


async def class_outs(session: AsyncSession, actor: Actor, classes: list[Class]) -> list[ClassOut]:
    ids = [c.id for c in classes]
    teachers: dict[uuid.UUID, list[ChildOut]] = {i: [] for i in ids}
    counts: dict[uuid.UUID, int] = {i: 0 for i in ids}
    mine: set[uuid.UUID] = set()
    pending: dict[uuid.UUID, int] = {}
    if ids:
        for cid, tid, name in await session.execute(
                select(ClassTeacher.class_id, User.id, User.display_name).join(User, User.id == ClassTeacher.teacher_id)
                .where(ClassTeacher.class_id.in_(ids)).order_by(User.display_name, User.id)):
            teachers[cid].append(ChildOut(id=tid, display_name=name))
            if tid == actor.user.id:
                mine.add(cid)
        for cid, n in await session.execute(
                select(ClassStudent.class_id, func.count()).where(ClassStudent.class_id.in_(ids), ClassStudent.status == "active")
                .group_by(ClassStudent.class_id)):
            counts[cid] = n
        for cid, n in await session.execute(
                select(ClassStudent.class_id, func.count()).where(ClassStudent.class_id.in_(ids), ClassStudent.status == "pending")
                .group_by(ClassStudent.class_id)):
            pending[cid] = n
    can_roster_counts = actor.is_admin or "teacher" in actor.roles or "coordinator" in actor.roles
    return [ClassOut(id=c.id, name=c.name, grade=c.grade, subject=c.subject, archived=c.archived_at is not None,
                     teachers=teachers[c.id], student_count=counts[c.id] if can_roster_counts else 0,
                     can_edit=actor.is_admin or c.id in mine,
                     pending_count=pending.get(c.id, 0) if (actor.is_admin or c.id in mine) else 0) for c in classes]


async def roster(session: AsyncSession, actor: Actor, acc: ClassAccess) -> list[RosterRowOut]:
    """The active students, each with ``can_reset``: the SAME rule the reset route enforces (may_reset_student), so the
    screen shows the button only where the server would accept it."""
    rows = list((await session.execute(
        select(User).join(ClassStudent, ClassStudent.student_id == User.id)
        .where(ClassStudent.class_id == acc.cls.id, ClassStudent.status == "active")
        .order_by(User.display_name, User.id))).scalars())
    return [RosterRowOut(id=u.id, display_name=u.display_name, email=u.email, username=u.username,
                         can_reset=await may_reset_student(session, actor, acc, u)) for u in rows]


async def may_reset_student(session: AsyncSession, actor: Actor, acc: ClassAccess, student: User) -> bool:
    """May the actor reset this student's password through this class? (See the module note for the rules.)"""
    if student.role == "owner" or student.id == actor.user.id:
        return False
    if actor.is_admin and await can_manage_account(session, actor, student):
        return True
    if acc.cls.archived_at is not None or not (acc.is_teacher or acc.is_coordinator):
        return False
    if await schools_of(session, student.id) - {actor.school.id}:
        return False
    return await roles_in_school(session, student.id, actor.school.id) == {"student"}
