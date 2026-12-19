"""The teacher's grid for a course given to a class (group 7c, plan decision 12): the students the course reaches through
that class x the published items, each cell a status in words and icons, "why is this locked for Sam?" from the same
rules the student sees (app/item_rules.py), and the teacher's overrides per student and item.

Who reads it: a person who may see the course (app/teaching.py) AND the class's students (its teachers, the coordinator
of its teacher, a school admin). Who overrides: the people who may change who the course is given to in that class (an
editor of the course who teaches the class, or a school admin). Overrides: ``complete`` (counts as done whatever the
rule) and ``excused`` (no longer counts for this student); both are kept when a rule changes, and nothing the student
did is ever rewritten (findings, mistake 4)."""

from __future__ import annotations

import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import item_rules, teaching
from app import classes as class_rules
from app.api.errors import CodedError
from app.models import Class, ClassGroup, ClassGroupMember, ClassStudent, CourseAssignment, ItemProgress, User
from app.school_access import Actor
from app.teaching_give import _reach_condition, taught_classes

OVERRIDES = ("complete", "excused")


def _err(code: int, error: str, detail: str) -> CodedError:
    return CodedError(code, error, detail)


async def _classes(session: AsyncSession, actor: Actor, course_id: uuid.UUID) -> list[dict]:
    """The classes the course is given to whose students this person may see."""
    rows = (await session.execute(select(Class).where(Class.id.in_(select(CourseAssignment.class_id).where(
        CourseAssignment.course_id == course_id))).order_by(func.lower(Class.name), Class.id))).scalars().all()
    out = []
    for c in rows:
        try:
            acc = await class_rules.access(session, actor, c.id)
        except HTTPException:  # 404 from the class rules: not theirs
            continue
        if acc.can_roster:
            out.append({"id": c.id, "name": c.name, "archived": c.archived_at is not None})
    return out


async def _students(session: AsyncSession, course_id: uuid.UUID, class_id: uuid.UUID) -> list[tuple[uuid.UUID, str]]:
    q = (select(ClassStudent.student_id, User.display_name).distinct()
         .select_from(ClassStudent)
         .join(CourseAssignment, _reach_condition(course_id))
         .join(User, User.id == ClassStudent.student_id)
         .where(ClassStudent.class_id == class_id))
    return sorted(((i, n) for i, n in (await session.execute(q)).all()), key=lambda x: (x[1].lower(), str(x[0])))


async def _may_override(session: AsyncSession, actor: Actor, can_edit: bool, class_id: uuid.UUID) -> bool:
    if not can_edit:
        return False
    if actor.is_admin:
        return True
    return class_id in set((await session.execute(taught_classes(actor))).scalars())


async def grid(session: AsyncSession, actor: Actor, course_id: uuid.UUID, class_id: uuid.UUID | None) -> dict:
    acc = await teaching.access(session, actor, course_id)
    classes = await _classes(session, actor, acc.course.id)
    empty = {"classes": classes, "class_id": None, "can_override": False, "items": [], "groups": [], "students": []}
    if not classes:
        return empty
    if class_id is None:
        class_id = classes[0]["id"]
    elif class_id not in {c["id"] for c in classes}:
        raise _err(status.HTTP_404_NOT_FOUND, "class_not_found", "this course is not given to this class")
    rules = await item_rules.CourseRules.load(session, acc.course.id)
    items = rules.published_items()
    students = await _students(session, acc.course.id, class_id)
    ids = [s for s, _ in students]
    facts = await item_rules.load_facts(session, acc.course.id, items, ids)
    groups_of = await item_rules.load_groups(session, ids)
    overrides = {(p.student_id, p.item_id): p.override for p in (await session.execute(select(ItemProgress).where(
        ItemProgress.course_id == acc.course.id, ItemProgress.student_id.in_(ids), ItemProgress.override.is_not(None)))).scalars()} if ids else {}
    now = teaching.now_utc()
    rows = []
    for sid, name in students:
        views = rules.for_student(sid, groups_of[sid], facts[sid], now)
        cells = {}
        for sv in views:
            for v in sv.items:
                cells[str(v.item.id)] = {
                    "status": v.status if v.applies else "not_for", "locked": v.lock.locked and v.applies,
                    "reasons": v.lock.reasons if v.applies else [], "override": overrides.get((sid, v.item.id)),
                    "hidden": v.hidden and v.applies,
                }
        done, total = item_rules.counts(views)
        rows.append({"id": sid, "display_name": name, "done": done, "counted": total, "cells": cells})
    section_title = {s.id: s.title for s in rules.sections}
    groups = []
    for g in (await session.execute(select(ClassGroup).where(ClassGroup.class_id == class_id, ClassGroup.archived_at.is_(None))
                                    .order_by(func.lower(ClassGroup.name), ClassGroup.id))).scalars():
        members = set((await session.execute(select(ClassGroupMember.student_id).where(ClassGroupMember.group_id == g.id))).scalars())
        groups.append({"id": g.id, "name": g.name, "member_ids": [s for s in ids if s in members]})
    return {
        "classes": classes, "class_id": class_id,
        "can_override": await _may_override(session, actor, acc.can_edit, class_id),
        "items": [{"id": it.id, "title": it.title, "kind": it.kind, "section_title": section_title[it.section_id],
                   "completion_rule": item_rules.rule_of(it)} for it in items],
        "groups": groups, "students": rows,
    }


async def set_override(session: AsyncSession, actor: Actor, course_id: uuid.UUID, class_id: uuid.UUID, student_id: uuid.UUID,
                       item_id: uuid.UUID, override: str | None) -> None:
    acc = await teaching.access(session, actor, course_id)
    if class_id not in {c["id"] for c in await _classes(session, actor, acc.course.id)}:
        raise _err(status.HTTP_404_NOT_FOUND, "class_not_found", "this course is not given to this class")
    if not await _may_override(session, actor, acc.can_edit, class_id):
        raise _err(status.HTTP_403_FORBIDDEN, "not_allowed", "only an editor who teaches this class, or a school admin, changes results")
    if override is not None and override not in OVERRIDES:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "bad_override", "override is complete, excused or nothing")
    rules = await item_rules.CourseRules.load(session, acc.course.id)
    it = rules.by_id.get(item_id)
    if it is None:
        raise _err(status.HTTP_404_NOT_FOUND, "item_not_found", "item not found")
    if student_id not in {s for s, _ in await _students(session, acc.course.id, class_id)}:
        raise _err(status.HTTP_404_NOT_FOUND, "student_not_found", "this student does not have the course in this class")
    p = await session.get(ItemProgress, (student_id, item_id), with_for_update=True)
    if override is None:
        if p is not None and p.override is not None:
            p.override = p.override_by = p.override_at = None
            if p.viewed_at is None and p.done_at is None:
                await session.delete(p)
        return
    if p is None:
        p = ItemProgress(student_id=student_id, item_id=item_id, course_id=acc.course.id, school_id=acc.course.school_id)
        session.add(p)
    p.override, p.override_by, p.override_at = override, actor.user.id, teaching.now_utc()
    await session.flush()
