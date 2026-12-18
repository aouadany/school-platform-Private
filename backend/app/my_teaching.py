"""The student's side of the teachers' courses (group 7b): the courses given to them, the course page, opening items, and
"viewed" / "Mark as done" recorded (item_progress + platform xAPI statements, docs/TRACKING-SPEC.md "teacher's own items").

What a student sees of a course given to them (app/teaching_give.py decides which courses and their window):
- open: the published sections and items inside their own dates (locks and rules come in 7c); opening a page, file or link
  records "viewed" the first time; "Mark as done" (page, file, link) records "done", once and for good in 7b;
- read_only (after "until", the default): the same page, items still open, nothing recorded, no "Mark as done";
- upcoming: listed with its opening date, nothing to open.
A lesson from Our content is a REAL launch of that course (my_courses.open_course): it needs the student's own licence
(5d) and is tracked by cmi5; its status comes from that registration."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import cmi5, lrs, my_courses, teaching
from app import content_grants as grants
from app import teaching_give as give
from app.api.errors import CodedError
from app.cmi5_launch import homepage
from app.models import (
    Cmi5Registration, ContentGrant, ContentLicence, ItemProgress, ProgressAu, School, TeachingFile, TeachingItem, TeachingSection, User,
)

EXPERIENCED = "http://adlnet.gov/expapi/verbs/experienced"
COMPLETED = "http://adlnet.gov/expapi/verbs/completed"
RECORDED_KINDS = ("page", "file", "link")


def not_found() -> CodedError:
    return CodedError(status.HTTP_404_NOT_FOUND, "course_not_found", "course not found")


def _open_now(x, now: datetime) -> bool:
    if x.state != "published":
        return False
    if x.available_from and x.available_from > now:
        return False
    return not (x.available_until and x.available_until <= now)


async def list_courses(session: AsyncSession, school: School, user: User) -> list[dict]:
    reached = await give.student_courses(session, school.id, user.id)
    out = []
    for cid, r in reached.items():
        c = r["course"]
        total = done = 0
        if r["state"] != "upcoming":
            items = await _visible_items(session, c.id, teaching.now_utc())
            counted = [i for i in items if i.kind in RECORDED_KINDS]
            total = len(counted)
            if counted:
                done = len((await session.execute(select(ItemProgress.item_id).where(
                    ItemProgress.student_id == user.id, ItemProgress.item_id.in_([i.id for i in counted]),
                    ItemProgress.done_at.is_not(None)))).all())
        out.append({"course_id": cid, "title": c.title, "description": c.description, "language": c.language,
                    "state": r["state"], "available_from": r["available_from"], "available_until": r["available_until"],
                    "items_done": done, "items_counted": total})
    order = {"open": 0, "read_only": 1, "upcoming": 2}
    out.sort(key=lambda x: (order[x["state"]], x["title"].lower(), str(x["course_id"])))
    return out


async def _reach(session: AsyncSession, school: School, user: User, course_id: uuid.UUID) -> dict:
    r = (await give.student_courses(session, school.id, user.id)).get(course_id)
    if r is None or r["state"] not in ("open", "read_only"):
        raise not_found()
    return r


async def _visible(session: AsyncSession, course_id: uuid.UUID, now: datetime) -> list[tuple[TeachingSection, list[TeachingItem]]]:
    sections = [s for s in (await session.execute(select(TeachingSection).where(TeachingSection.course_id == course_id)
                                                  .order_by(TeachingSection.position, TeachingSection.id))).scalars()
                if _open_now(s, now)]
    if not sections:
        return []
    items = (await session.execute(select(TeachingItem).where(TeachingItem.section_id.in_([s.id for s in sections]))
                                   .order_by(TeachingItem.position, TeachingItem.id))).scalars()
    by: dict[uuid.UUID, list[TeachingItem]] = {s.id: [] for s in sections}
    for it in items:
        if _open_now(it, now):
            by[it.section_id].append(it)
    return [(s, by[s.id]) for s in sections]


async def _visible_items(session: AsyncSession, course_id: uuid.UUID, now: datetime) -> list[TeachingItem]:
    return [it for _, its in await _visible(session, course_id, now) for it in its]


async def _lesson_info(session: AsyncSession, school: School, user: User, items: list[TeachingItem]) -> dict[tuple, dict]:
    """(content course, AU id) -> available (the school may use it now), licensed (the student has a live licence),
    status of the student's own work on that activity."""
    wanted = {(str(i.payload.get("content_course_id")), str(i.payload.get("au_id"))) for i in items if i.kind == "lesson"}
    if not wanted:
        return {}
    usable = {str(c.id) for c, *_ in await grants.school_courses(session, school.id)}
    cids = [uuid.UUID(c) for c, _ in wanted if teaching._uuid(c)]
    licensed = {str(x) for x in (await session.execute(
        select(ContentGrant.course_id).join(ContentLicence, ContentLicence.grant_id == ContentGrant.id).where(
            ContentLicence.school_id == school.id, ContentLicence.user_id == user.id, ContentLicence.role == "student",
            ContentLicence.state == "live"))).scalars()}
    regs = {str(r.course_id): r for r in (await session.execute(select(Cmi5Registration).where(
        Cmi5Registration.user_id == user.id, Cmi5Registration.is_test.is_(False), Cmi5Registration.course_id.in_(cids)))).scalars()}
    out = {}
    for cid, au in wanted:
        st = "not_started"
        reg = regs.get(cid)
        if reg is not None:
            p = await session.get(ProgressAu, (reg.id, au))
            if p is not None:
                st = ("passed" if p.passed_at else "failed" if p.failed_at else "completed" if p.completed_at else "in_progress")
        out[(cid, au)] = {"available": cid in usable, "licensed": cid in licensed, "status": st}
    return out


async def detail(session: AsyncSession, school: School, user: User, course_id: uuid.UUID) -> dict:
    r = await _reach(session, school, user, course_id)
    c = r["course"]
    now = teaching.now_utc()
    shown = await _visible(session, c.id, now)
    items = [it for _, its in shown for it in its]
    files = {f.id: f for f in (await session.execute(select(TeachingFile).where(TeachingFile.course_id == c.id))).scalars()}
    progress = {p.item_id: p for p in (await session.execute(select(ItemProgress).where(
        ItemProgress.student_id == user.id, ItemProgress.course_id == c.id))).scalars()}
    lessons = await _lesson_info(session, school, user, items)
    sections = []
    for s, its in shown:
        out_items = []
        for it in its:
            d = teaching.item_out(it, files, {})
            d.pop("state"), d.pop("available_from"), d.pop("available_until")
            p = progress.get(it.id)
            d["viewed"] = bool(p and p.viewed_at)
            d["done"] = bool(p and p.done_at)
            if it.kind == "lesson":
                info = lessons.get((str(it.payload.get("content_course_id")), str(it.payload.get("au_id"))), {})
                d["lesson"] = {"course_title": it.payload.get("course_title"), "au_title": it.payload.get("au_title"),
                               "available": bool(info.get("available")), "licensed": bool(info.get("licensed")),
                               "status": info.get("status", "not_started")}
            out_items.append(d)
        sections.append({"id": s.id, "title": s.title, "items": out_items})
    return {"course_id": c.id, "title": c.title, "description": c.description, "language": c.language, "state": r["state"],
            "available_until": r["available_until"], "sections": sections}


async def visible_item(session: AsyncSession, school: School, user: User, course_id: uuid.UUID,
                       item_id: uuid.UUID) -> tuple[dict, TeachingItem]:
    """The reach of the course and one item the student may open now, or 404."""
    r = await _reach(session, school, user, course_id)
    it = next((i for i in await _visible_items(session, course_id, teaching.now_utc()) if i.id == item_id), None)
    if it is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "item_not_found", "item not found")
    return r, it


async def open_lesson(session: AsyncSession, school: School, user: User, it: TeachingItem) -> dict:
    p = it.payload or {}
    cid = teaching._uuid(p.get("content_course_id"))
    if cid is None:
        raise CodedError(status.HTTP_409_CONFLICT, "cannot_open", "this item cannot be opened now")
    from app.api.school_teaching import _au_position  # noqa: PLC0415 (one helper, kept with the staff route)
    position = await _au_position(session, str(cid), str(p.get("au_id")))
    try:
        return await my_courses.open_course(session, school, user, cid, position)
    except CodedError as exc:
        if exc.error_code == "course_not_found":
            raise CodedError(status.HTTP_409_CONFLICT, "no_licence",
                             "you have no place for this lesson yet: ask your teacher") from None
        raise


async def record(session: AsyncSession, school: School, user: User, reach: dict, it: TeachingItem, done: bool) -> list[dict]:
    """viewed (and done) for a page, file or link, while the course is OPEN to the student. Returns the statements to
    send after the commit (only facts recorded for the first time)."""
    if it.kind not in RECORDED_KINDS:
        if done:
            raise CodedError(status.HTTP_409_CONFLICT, "cannot_mark", "this item is not marked done by hand")
        return []
    if reach["state"] != "open":
        if done:
            raise CodedError(status.HTTP_409_CONFLICT, "course_closed", "this course is read only now")
        return []
    now = teaching.now_utc()
    p = await session.get(ItemProgress, (user.id, it.id), with_for_update=True)
    if p is None:
        p = ItemProgress(student_id=user.id, item_id=it.id, course_id=it.course_id, school_id=school.id)
        session.add(p)
    out = []
    if p.viewed_at is None:
        p.viewed_at = now
        out.append(_statement(user, it, EXPERIENCED, "experienced"))
    if done and p.done_at is None:
        p.done_at = now
        out.append(_statement(user, it, COMPLETED, "completed"))
    await session.flush()
    return out


def course_iri(course_id: uuid.UUID) -> str:
    return f"{homepage().rstrip('/')}/xapi/activities/tcourse/{course_id}"


def _statement(user: User, it: TeachingItem, verb: str, display: str) -> dict:
    st = {
        "id": str(uuid.uuid4()),
        "actor": cmi5.actor_for(homepage(), user.tracking_id),
        "verb": {"id": verb, "display": {"en-US": display}},
        "object": {"objectType": "Activity", "id": f"{course_iri(it.course_id)}/item/{it.id}"},
        "context": {"contextActivities": {"parent": [{"id": course_iri(it.course_id)}]}},
        "timestamp": cmi5.now_iso(),
    }
    if verb == COMPLETED:
        st["result"] = {"completion": True}
    return st


async def send(statements: list[dict]) -> None:
    """After the commit. The LRS being away is not the student's problem: item_progress keeps the fact."""
    if not statements:
        return
    try:
        await lrs.send_statements(statements)
    except lrs.LrsUnavailable:
        pass
