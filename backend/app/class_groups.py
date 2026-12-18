"""Groups inside a class (group 7b). Plan: docs/GROUP-7-PLAN.md decision 6.

- A group belongs to ONE class. The class's teachers and the school admin make and change groups; a coordinator of the
  class's teacher reads them; a student sees only the names of the groups they are in that the teacher made visible.
- Members are ACTIVE students of the class. A student who leaves the class leaves its groups (``drop_leavers``); one who
  joins is in no group until added.
- Groups are archived, never deleted: what was given to a group keeps its meaning. An archived group gives nothing.
- Three ways to make groups: tick students; "split the class at random into N groups"; "copy the groups of another class I
  teach" (names only)."""

from __future__ import annotations

import random
import uuid
from datetime import datetime, timezone

from fastapi import status
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import classes as class_rules
from app.api.errors import CodedError
from app.models import ClassGroup, ClassGroupMember, ClassStudent, User
from app.school_access import Actor

MAX_GROUPS = 50  # live groups per class
MAX_SPLIT = 20


def _err(code: int, error: str, detail: str) -> CodedError:
    return CodedError(code, error, detail)


async def readable(session: AsyncSession, actor: Actor, class_id: uuid.UUID) -> class_rules.ClassAccess:
    acc = await class_rules.access(session, actor, class_id)
    if not acc.can_roster:
        raise _err(status.HTTP_403_FORBIDDEN, "not_allowed", "only the class's teachers, coordinators and school admins see its groups")
    return acc


async def changeable(session: AsyncSession, actor: Actor, class_id: uuid.UUID) -> class_rules.ClassAccess:
    acc = await class_rules.access(session, actor, class_id)
    if not acc.can_edit:
        raise _err(status.HTTP_403_FORBIDDEN, "not_allowed", "only a teacher of this class or a school admin changes its groups")
    if acc.cls.archived_at is not None:
        raise _err(status.HTTP_409_CONFLICT, "class_archived", "this class is archived")
    return acc


def active_ids(class_id: uuid.UUID):
    return select(ClassStudent.student_id).where(ClassStudent.class_id == class_id, ClassStudent.status == "active")


async def _group(session: AsyncSession, class_id: uuid.UUID, group_id: uuid.UUID) -> ClassGroup:
    g = (await session.execute(select(ClassGroup).where(ClassGroup.id == group_id, ClassGroup.class_id == class_id)
                               .with_for_update())).scalar_one_or_none()
    if g is None:
        raise _err(status.HTTP_404_NOT_FOUND, "group_not_found", "group not found")
    return g


async def list_groups(session: AsyncSession, actor: Actor, class_id: uuid.UUID, include_archived: bool) -> list[dict]:
    acc = await readable(session, actor, class_id)
    q = select(ClassGroup).where(ClassGroup.class_id == class_id)
    if not include_archived:
        q = q.where(ClassGroup.archived_at.is_(None))
    groups = list((await session.execute(q.order_by(ClassGroup.archived_at.is_not(None), func.lower(ClassGroup.name),
                                                    ClassGroup.id))).scalars())
    members: dict[uuid.UUID, list[dict]] = {g.id: [] for g in groups}
    if groups:
        rows = await session.execute(
            select(ClassGroupMember.group_id, User.id, User.display_name).join(User, User.id == ClassGroupMember.student_id)
            .where(ClassGroupMember.group_id.in_(members), ClassGroupMember.student_id.in_(active_ids(class_id)))
            .order_by(func.lower(User.display_name), User.id))
        for gid, uid, name in rows.all():
            members[gid].append({"id": uid, "display_name": name})
    can_edit = acc.can_edit and acc.cls.archived_at is None
    return [{"id": g.id, "name": g.name, "visible_to_members": g.visible_to_members, "archived": g.archived_at is not None,
             "members": members[g.id], "can_edit": can_edit} for g in groups]


async def _check_students(session: AsyncSession, class_id: uuid.UUID, ids: list[uuid.UUID]) -> list[uuid.UUID]:
    wanted = list(dict.fromkeys(ids))
    ok = set((await session.execute(active_ids(class_id).where(ClassStudent.student_id.in_(wanted)))).scalars())
    if set(wanted) - ok:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "not_in_class", "every member must be a student of this class")
    return wanted


async def _live_count(session: AsyncSession, class_id: uuid.UUID) -> int:
    return (await session.execute(select(func.count()).where(ClassGroup.class_id == class_id,
                                                             ClassGroup.archived_at.is_(None)))).scalar_one()


async def _flush_name(session: AsyncSession) -> None:
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise _err(status.HTTP_409_CONFLICT, "name_taken", "this class already has a group with this name") from None


async def _set_members(session: AsyncSession, actor: Actor, g: ClassGroup, ids: list[uuid.UUID]) -> None:
    have = {m.student_id: m for m in (await session.execute(select(ClassGroupMember).where(
        ClassGroupMember.group_id == g.id))).scalars()}
    for sid, row in have.items():
        if sid not in ids:
            await session.delete(row)
    for sid in ids:
        if sid not in have:
            session.add(ClassGroupMember(group_id=g.id, class_id=g.class_id, school_id=g.school_id, student_id=sid,
                                         added_by=actor.user.id))


async def create(session: AsyncSession, actor: Actor, class_id: uuid.UUID, name: str, student_ids: list[uuid.UUID],
                 visible: bool) -> ClassGroup:
    acc = await changeable(session, actor, class_id)
    if await _live_count(session, class_id) >= MAX_GROUPS:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "too_many_groups", f"a class has at most {MAX_GROUPS} groups")
    ids = await _check_students(session, class_id, student_ids)
    g = ClassGroup(class_id=class_id, school_id=acc.cls.school_id, name=name, visible_to_members=visible, created_by=actor.user.id)
    session.add(g)
    await _flush_name(session)
    await _set_members(session, actor, g, ids)
    return g


async def update(session: AsyncSession, actor: Actor, class_id: uuid.UUID, group_id: uuid.UUID, changes: dict) -> None:
    await changeable(session, actor, class_id)
    g = await _group(session, class_id, group_id)
    if "name" in changes:
        g.name = changes["name"]
    if "visible_to_members" in changes:
        g.visible_to_members = changes["visible_to_members"]
    if "archived" in changes:
        if changes["archived"]:
            g.archived_at = g.archived_at or datetime.now(timezone.utc)
        elif g.archived_at is not None:
            if await _live_count(session, class_id) >= MAX_GROUPS:
                raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "too_many_groups", f"a class has at most {MAX_GROUPS} groups")
            g.archived_at = None
    await _flush_name(session)
    if "student_ids" in changes:
        if g.archived_at is not None:
            raise _err(status.HTTP_409_CONFLICT, "group_archived", "restore the group before changing its students")
        await _set_members(session, actor, g, await _check_students(session, class_id, changes["student_ids"]))


async def split(session: AsyncSession, actor: Actor, class_id: uuid.UUID, count: int, prefix: str) -> list[ClassGroup]:
    """N new groups "<prefix> 1".."<prefix> N" with the active students shuffled into them (sizes differ by at most one)."""
    acc = await changeable(session, actor, class_id)
    students = list((await session.execute(active_ids(acc.cls.id))).scalars())
    if not 2 <= count <= MAX_SPLIT:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "split_count", f"between 2 and {MAX_SPLIT} groups")
    if count > len(students):
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "split_count", "more groups than students")
    if await _live_count(session, class_id) + count > MAX_GROUPS:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "too_many_groups", f"a class has at most {MAX_GROUPS} groups")
    random.SystemRandom().shuffle(students)
    made = []
    for n in range(count):
        g = ClassGroup(class_id=class_id, school_id=acc.cls.school_id, name=f"{prefix} {n + 1}", created_by=actor.user.id)
        session.add(g)
        await _flush_name(session)
        await _set_members(session, actor, g, students[n::count])
        made.append(g)
    return made


async def copy_from(session: AsyncSession, actor: Actor, class_id: uuid.UUID, from_class_id: uuid.UUID) -> int:
    """The live group names of another class the actor may change (names only; students are not copied). Names this
    class already has are skipped. Returns how many groups were made."""
    acc = await changeable(session, actor, class_id)
    src = await class_rules.access(session, actor, from_class_id)
    if not src.can_edit or src.cls.id == acc.cls.id:
        raise _err(status.HTTP_403_FORBIDDEN, "not_allowed", "copy from a class you teach")
    names = list((await session.execute(select(ClassGroup.name).where(
        ClassGroup.class_id == from_class_id, ClassGroup.archived_at.is_(None)).order_by(func.lower(ClassGroup.name)))).scalars())
    have = {n.lower() for n in (await session.execute(select(ClassGroup.name).where(
        ClassGroup.class_id == class_id, ClassGroup.archived_at.is_(None)))).scalars()}
    new = [n for n in names if n.lower() not in have]
    if await _live_count(session, class_id) + len(new) > MAX_GROUPS:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "too_many_groups", f"a class has at most {MAX_GROUPS} groups")
    for n in new:
        session.add(ClassGroup(class_id=class_id, school_id=acc.cls.school_id, name=n, created_by=actor.user.id))
    await _flush_name(session)
    return len(new)


async def drop_leavers(session: AsyncSession, class_id: uuid.UUID) -> None:
    """A student who is no longer active in the class leaves all its groups (called when someone leaves the class)."""
    await session.execute(delete(ClassGroupMember).where(ClassGroupMember.class_id == class_id,
                                                         ClassGroupMember.student_id.not_in(active_ids(class_id))))


async def my_visible_groups(session: AsyncSession, class_id: uuid.UUID, student_id: uuid.UUID) -> list[str]:
    """The names a STUDENT may see: groups of this class they are in, live, made visible by the teacher."""
    rows = await session.execute(select(ClassGroup.name).join(ClassGroupMember, ClassGroupMember.group_id == ClassGroup.id).where(
        ClassGroup.class_id == class_id, ClassGroup.archived_at.is_(None), ClassGroup.visible_to_members.is_(True),
        ClassGroupMember.student_id == student_id).order_by(func.lower(ClassGroup.name)))
    return list(rows.scalars())
