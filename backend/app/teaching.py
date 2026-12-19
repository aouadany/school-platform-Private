"""The teacher's course builder (group 7a). Rules in ONE place; plan: docs/GROUP-7-PLAN.md, decisions 2, 3 and 5.

Who sees and changes a course of a school (a person with several roles gets the union; recomputed on every request):
- school admin (and the owner acting in the school): every course; edit, delete, choose co-editors.
- teacher: creates courses (becomes the author); the author and the co-editors edit; only the author (or a school admin)
  deletes the course or chooses co-editors. Rights hold only while the person is a teacher of the school.
- coordinator: reads the courses whose author is one of THEIR assigned teachers.
- 7b: a teacher of a class the course is given to READS it (and who it is given to); editing needs the author to add them.
- 7c: rules on sections and items (completion rule, conditions to open, "only for", hide when locked; app/item_rules.py).
  Conditions that make items wait for each other are refused; an item or section a condition uses is not deleted.
- students and parents: no door here (students see the courses given to them through app/my_teaching.py).
Anything else is a 404, also another school's course.

Items (decision 3): page (structured JSON, app/teaching_page.py), file (this course's upload), link (https), lesson
(an activity of a course the school may use now). New things are drafts (decision 5). A course that has ever been
published is never deleted: it is hidden."""

from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import UploadFile, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import content_grants as grants
from app import item_rules as rules
from app import teaching_page as pages
from app.api.errors import CodedError
from app.content_store import get_store
from app.models import (
    ClassGroup, ClassStudent, ClassTeacher, ContentAu, ContentCourse, ContentVersion, CoordinatorTeacher, CourseAssignment, ItemProgress, Membership,
    TeachingCourse, TeachingCourseEditor, TeachingFile, TeachingItem, TeachingSection, User,
)
from app.school_access import Actor

MAX_FILE = 50 * 1024 * 1024
MAX_IMAGE = 10 * 1024 * 1024
MAX_SECTIONS = 100
MAX_ITEMS = 500
CHUNK = 1024 * 1024

# What a teacher may upload (decision 3). Shown in the protected viewer, or downloaded (office files). Never HTML, SVG or
# anything that runs.
VIEWED = {"pdf", "png", "jpg", "jpeg", "gif", "webp", "mp3", "m4a", "ogg", "wav", "mp4", "webm", "txt"}
DOWNLOADED = {"docx", "pptx", "xlsx", "odt", "odp", "ods"}
IMAGE_TYPES = {"png", "jpg", "jpeg", "gif", "webp"}
_SAFE = re.compile(r"[^A-Za-z0-9._-]+")
_URL = re.compile(r"^https://[^\s<>\"']{4,2000}$", re.IGNORECASE)


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def _err(code: int, error: str, detail: str) -> CodedError:
    return CodedError(code, error, detail)


def not_found() -> CodedError:
    return _err(status.HTTP_404_NOT_FOUND, "course_not_found", "course not found")


# --- Who may do what ---------------------------------------------------------------------------------------------------

@dataclass
class Access:
    course: TeachingCourse
    can_edit: bool    # sections, items, files, publish / hide
    can_manage: bool  # delete, co-editors


def is_teacher(actor: Actor) -> bool:
    return "teacher" in actor.roles


async def _editor_ids(session: AsyncSession, course_ids: list[uuid.UUID]) -> dict[uuid.UUID, list[uuid.UUID]]:
    out: dict[uuid.UUID, list[uuid.UUID]] = {c: [] for c in course_ids}
    if course_ids:
        rows = await session.execute(select(TeachingCourseEditor.course_id, TeachingCourseEditor.teacher_id)
                                     .where(TeachingCourseEditor.course_id.in_(course_ids)))
        for c, t in rows.all():
            out[c].append(t)
    return out


def visible_filter(actor: Actor):
    """SQL condition on TeachingCourse for the courses this actor may see in their school (None: all of them)."""
    if actor.is_admin:
        return None
    conds = []
    if is_teacher(actor):
        conds.append(TeachingCourse.author_id == actor.user.id)
        conds.append(TeachingCourse.id.in_(select(TeachingCourseEditor.course_id).where(
            TeachingCourseEditor.school_id == actor.school.id, TeachingCourseEditor.teacher_id == actor.user.id)))
        conds.append(TeachingCourse.id.in_(select(CourseAssignment.course_id).where(  # 7b: given to a class they teach
            CourseAssignment.school_id == actor.school.id, CourseAssignment.class_id.in_(select(ClassTeacher.class_id).where(
                ClassTeacher.school_id == actor.school.id, ClassTeacher.teacher_id == actor.user.id)))))
    if "coordinator" in actor.roles:
        conds.append(TeachingCourse.author_id.in_(select(CoordinatorTeacher.teacher_id).where(
            CoordinatorTeacher.school_id == actor.school.id, CoordinatorTeacher.coordinator_id == actor.user.id)))
    return or_(*conds) if conds else TeachingCourse.id.is_(None)


async def access(session: AsyncSession, actor: Actor, course_id: uuid.UUID, *, lock: bool = False) -> Access:
    q = select(TeachingCourse).where(TeachingCourse.id == course_id, TeachingCourse.school_id == actor.school.id)
    cond = visible_filter(actor)
    if cond is not None:
        q = q.where(cond)
    if lock:
        q = q.with_for_update()
    course = (await session.execute(q)).scalar_one_or_none()
    if course is None:
        raise not_found()
    if actor.is_admin:
        return Access(course, True, True)
    author = is_teacher(actor) and course.author_id == actor.user.id
    editor = is_teacher(actor) and actor.user.id in (await _editor_ids(session, [course.id]))[course.id]
    return Access(course, author or editor, author)


async def editable(session: AsyncSession, actor: Actor, course_id: uuid.UUID) -> TeachingCourse:
    acc = await access(session, actor, course_id, lock=True)
    if not acc.can_edit:
        raise _err(status.HTTP_403_FORBIDDEN, "read_only", "you may read this course, not change it")
    return acc.course


def can_create(actor: Actor) -> bool:
    return actor.is_admin or is_teacher(actor)


# --- Reading -----------------------------------------------------------------------------------------------------------

async def list_courses(session: AsyncSession, actor: Actor) -> list[dict]:
    q = select(TeachingCourse).where(TeachingCourse.school_id == actor.school.id)
    cond = visible_filter(actor)
    if cond is not None:
        q = q.where(cond)
    rows = list((await session.execute(q.order_by(func.lower(TeachingCourse.title), TeachingCourse.id).limit(1000))).scalars())
    ids = [c.id for c in rows]
    editors = await _editor_ids(session, ids)
    counts: dict[uuid.UUID, tuple[int, int]] = {i: (0, 0) for i in ids}
    if ids:
        secs = dict((await session.execute(select(TeachingSection.course_id, func.count()).where(
            TeachingSection.course_id.in_(ids)).group_by(TeachingSection.course_id))).all())
        its = dict((await session.execute(select(TeachingItem.course_id, func.count()).where(
            TeachingItem.course_id.in_(ids)).group_by(TeachingItem.course_id))).all())
        counts = {i: (secs.get(i, 0), its.get(i, 0)) for i in ids}
    names = await _names(session, [c.author_id for c in rows if c.author_id])
    from app.teaching_give import given_to_names  # noqa: PLC0415 (7b module builds on this one)
    given = await given_to_names(session, ids)
    out = []
    for c in rows:
        mine = c.author_id == actor.user.id and is_teacher(actor)
        editing = is_teacher(actor) and actor.user.id in editors[c.id]
        out.append(dict(_course_fields(c), author_name=names.get(c.author_id), sections=counts[c.id][0], items=counts[c.id][1],
                        given_to=given[c.id], can_edit=actor.is_admin or mine or editing, can_manage=actor.is_admin or mine))
    return out


def _course_fields(c: TeachingCourse) -> dict:
    return dict(id=c.id, title=c.title, description=c.description, language=c.language, state=c.state,
                ever_published=c.first_published_at is not None, author_id=c.author_id, updated_at=c.updated_at)


async def _names(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    if not ids:
        return {}
    return dict((await session.execute(select(User.id, User.display_name).where(User.id.in_(set(ids))))).all())


async def detail(session: AsyncSession, actor: Actor, course_id: uuid.UUID) -> dict:
    acc = await access(session, actor, course_id)
    c = acc.course
    sections = list((await session.execute(select(TeachingSection).where(TeachingSection.course_id == c.id)
                                           .order_by(TeachingSection.position, TeachingSection.id))).scalars())
    items = list((await session.execute(select(TeachingItem).where(TeachingItem.course_id == c.id)
                                        .order_by(TeachingItem.position, TeachingItem.id))).scalars())
    files = {f.id: f for f in (await session.execute(select(TeachingFile).where(TeachingFile.course_id == c.id))).scalars()}
    lessons = await _lesson_titles(session, actor, items)
    editor_ids = (await _editor_ids(session, [c.id]))[c.id]
    names = await _names(session, [*editor_ids, *([c.author_id] if c.author_id else [])])
    by_section: dict[uuid.UUID, list[dict]] = {s.id: [] for s in sections}
    for it in items:
        by_section[it.section_id].append(item_out(it, files, lessons))
    audience = await audience_names(session, c.school_id, [x.conditions for x in [*sections, *items]])
    return dict(_course_fields(c), author_name=names.get(c.author_id), can_edit=acc.can_edit, can_manage=acc.can_manage,
                audience_names=audience,
                editors=[{"id": e, "display_name": names.get(e, "")} for e in editor_ids],
                sections=[dict(section_fields(s), items=by_section[s.id]) for s in sections])


def section_fields(s: TeachingSection) -> dict:
    return dict(id=s.id, title=s.title, state=s.state, available_from=s.available_from, available_until=s.available_until,
                in_order=s.in_order, conditions=s.conditions or {})


async def audience_names(session: AsyncSession, school_id: uuid.UUID, trees: list[dict]) -> dict[str, str]:
    """id -> what to show for the groups ("Group A, 7A Maths") and students named in "only for"."""
    gids, sids = set(), set()
    for t in trees:
        only = (t or {}).get("only") or {}
        gids |= set(only.get("group_ids", []))
        sids |= set(only.get("student_ids", []))
    out: dict[str, str] = {}
    if gids:
        from app.models import Class  # noqa: PLC0415
        for g, name, cls in (await session.execute(select(ClassGroup.id, ClassGroup.name, Class.name).join(
                Class, Class.id == ClassGroup.class_id).where(ClassGroup.school_id == school_id,
                                                              ClassGroup.id.in_([uuid.UUID(x) for x in gids])))).all():
            out[str(g)] = f"{name}, {cls}"
    if sids:
        for u, name in (await session.execute(select(User.id, User.display_name).where(
                User.id.in_([uuid.UUID(x) for x in sids])))).all():
            out[str(u)] = name
    return out


def item_out(it: TeachingItem, files: dict[uuid.UUID, TeachingFile], lessons: dict[tuple, dict]) -> dict:
    p = it.payload or {}
    out = dict(id=it.id, section_id=it.section_id, kind=it.kind, title=it.title, state=it.state,
               available_from=it.available_from, available_until=it.available_until,
               completion_rule=rules.rule_of(it), conditions=it.conditions or {}, hide_when_locked=it.hide_when_locked)
    if it.kind == "page":
        out["language"] = p.get("language")
    elif it.kind == "file":
        f = files.get(_uuid(p.get("file_id")))
        out["file"] = None if f is None else dict(id=f.id, name=f.name, ext=f.ext, size=f.size,
                                                  opens="download" if f.ext in DOWNLOADED else "viewer")
    elif it.kind == "link":
        out["url"] = p.get("url")
    elif it.kind == "lesson":
        info = lessons.get((p.get("content_course_id"), p.get("au_id")), {})
        out["lesson"] = dict(content_course_id=p.get("content_course_id"), au_id=p.get("au_id"),
                             course_title=info.get("course_title") or p.get("course_title"),
                             au_title=info.get("au_title") or p.get("au_title"), available=bool(info))
    return out


def _uuid(raw: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(raw))
    except (ValueError, TypeError):
        return None


async def lesson_choices(session: AsyncSession, actor: Actor) -> list[dict]:
    """The activities a lesson item may point at: those of the courses the school may use now ("Our content"; a teacher
    who is not an admin: those they hold a teacher licence for, 5d)."""
    teacher_id = None if actor.is_admin else actor.user.id
    out = []
    for course, _grant, _number, _n in await grants.school_courses(session, actor.school.id, teacher_id=teacher_id):
        version = (await session.execute(select(ContentVersion).where(
            ContentVersion.course_id == course.id, ContentVersion.status == "published"))).scalar_one()
        aus = (await session.execute(select(ContentAu).where(ContentAu.version_id == version.id)
                                     .order_by(ContentAu.position))).scalars()
        out.append(dict(content_course_id=str(course.id), title=course.title,
                        aus=[dict(au_id=a.au_id, title=a.title, position=a.position) for a in aus]))
    return out


async def _lesson_titles(session: AsyncSession, actor: Actor, items: list[TeachingItem]) -> dict[tuple, dict]:
    """(content course id, AU id) -> titles, for the lesson items whose activity the school may use NOW (any staff
    member's view: no teacher-licence filter, the licence is checked when someone opens it)."""
    wanted = {(i.payload.get("content_course_id"), i.payload.get("au_id")) for i in items if i.kind == "lesson"}
    if not wanted:
        return {}
    out: dict[tuple, dict] = {}
    for course, _grant, _number, _n in await grants.school_courses(session, actor.school.id):
        if not any(cid == str(course.id) for cid, _ in wanted):
            continue
        version = (await session.execute(select(ContentVersion).where(
            ContentVersion.course_id == course.id, ContentVersion.status == "published"))).scalar_one()
        for a in (await session.execute(select(ContentAu).where(ContentAu.version_id == version.id))).scalars():
            if (str(course.id), a.au_id) in wanted:
                out[(str(course.id), a.au_id)] = {"course_title": course.title, "au_title": a.title, "position": a.position}
    return out


# --- Courses -----------------------------------------------------------------------------------------------------------

def _touch(c: TeachingCourse) -> None:
    c.updated_at = now_utc()


def _set_state(c: TeachingCourse, state: str) -> None:
    c.state = state
    if state == "published" and c.first_published_at is None:
        c.first_published_at = now_utc()


async def create_course(session: AsyncSession, actor: Actor, title: str, description: str | None, language: str) -> TeachingCourse:
    if not can_create(actor):
        raise _err(status.HTTP_403_FORBIDDEN, "not_allowed", "only teachers and school admins make courses")
    c = TeachingCourse(school_id=actor.school.id, title=title, description=description, language=language,
                       author_id=actor.user.id)
    session.add(c)
    await session.flush()
    return c


async def update_course(session: AsyncSession, actor: Actor, course_id: uuid.UUID, changes: dict) -> None:
    c = await editable(session, actor, course_id)
    for key in ("title", "description", "language"):
        if key in changes:
            setattr(c, key, changes[key])
    if "state" in changes:
        _set_state(c, changes["state"])
    _touch(c)


async def delete_course(session: AsyncSession, actor: Actor, course_id: uuid.UUID) -> None:
    acc = await access(session, actor, course_id, lock=True)
    if not acc.can_manage:
        raise _err(status.HTTP_403_FORBIDDEN, "not_allowed", "only the author or a school admin deletes a course")
    if acc.course.first_published_at is not None:
        raise _err(status.HTTP_409_CONFLICT, "was_published", "a course that was published is hidden, never deleted")
    prefix = course_prefix(acc.course)
    await session.delete(acc.course)
    await session.flush()
    get_store().delete_prefix(prefix)


async def set_editors(session: AsyncSession, actor: Actor, course_id: uuid.UUID, teacher_ids: list[uuid.UUID]) -> None:
    acc = await access(session, actor, course_id, lock=True)
    if not acc.can_manage:
        raise _err(status.HTTP_403_FORBIDDEN, "not_allowed", "only the author or a school admin chooses co-editors")
    wanted = set(teacher_ids) - ({acc.course.author_id} if acc.course.author_id else set())
    ok = set((await session.execute(select(Membership.user_id).where(
        Membership.school_id == actor.school.id, Membership.role == "teacher", Membership.user_id.in_(wanted)))).scalars())
    if wanted - ok:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "editor_not_teacher", "every co-editor must be a teacher of this school")
    current = {e.teacher_id: e for e in (await session.execute(select(TeachingCourseEditor).where(
        TeachingCourseEditor.course_id == acc.course.id))).scalars()}
    for tid, row in current.items():
        if tid not in wanted:
            await session.delete(row)
    for tid in wanted - set(current):
        session.add(TeachingCourseEditor(course_id=acc.course.id, school_id=actor.school.id, teacher_id=tid, created_by=actor.user.id))
    _touch(acc.course)


async def teachers_of_school(session: AsyncSession, actor: Actor) -> list[dict]:
    rows = await session.execute(select(User.id, User.display_name).join(Membership, Membership.user_id == User.id).where(
        Membership.school_id == actor.school.id, Membership.role == "teacher").order_by(func.lower(User.display_name), User.id))
    return [{"id": i, "display_name": n} for i, n in rows.all()]


async def copy_course(session: AsyncSession, actor: Actor, course_id: uuid.UUID, title: str) -> TeachingCourse:
    """"Make a copy": a new DRAFT course of the same school, authored by the person copying, with every section, item and
    file (new ids). No co-editors, nothing about students."""
    if not can_create(actor):
        raise _err(status.HTTP_403_FORBIDDEN, "not_allowed", "only teachers and school admins make courses")
    src = (await access(session, actor, course_id)).course
    new = TeachingCourse(school_id=actor.school.id, title=title, description=src.description, language=src.language,
                         author_id=actor.user.id, copied_from=src.id)
    session.add(new)
    await session.flush()
    store = get_store()
    mapping: dict[str, str] = {}
    for f in (await session.execute(select(TeachingFile).where(TeachingFile.course_id == src.id))).scalars():
        nf = TeachingFile(id=uuid.uuid4(), course_id=new.id, school_id=actor.school.id, kind=f.kind, name=f.name, ext=f.ext,
                          size=f.size, created_by=actor.user.id, storage_key="")
        nf.storage_key = _file_key(new, nf.id, f.storage_key.rsplit("/", 1)[-1])
        store.put(nf.storage_key, store.get(f.storage_key))
        session.add(nf)
        mapping[str(f.id)] = str(nf.id)
    sections = list((await session.execute(select(TeachingSection).where(TeachingSection.course_id == src.id))).scalars())
    section_map: dict[uuid.UUID, uuid.UUID] = {}
    new_sections: list[TeachingSection] = []
    for s in sections:
        ns = TeachingSection(id=uuid.uuid4(), course_id=new.id, school_id=actor.school.id, position=s.position, title=s.title,
                             state=s.state, available_from=s.available_from, available_until=s.available_until,
                             in_order=s.in_order, conditions=s.conditions or {})
        section_map[s.id] = ns.id
        new_sections.append(ns)
        session.add(ns)
    await session.flush()
    src_items = list((await session.execute(select(TeachingItem).where(TeachingItem.course_id == src.id))).scalars())
    item_map = {it.id: uuid.uuid4() for it in src_items}
    new_items: list[TeachingItem] = []
    for it in src_items:
        payload = dict(it.payload or {})
        if it.kind == "file" and payload.get("file_id") in mapping:
            payload["file_id"] = mapping[payload["file_id"]]
        if it.kind == "page" and isinstance(payload.get("doc"), dict):
            payload["doc"] = pages.rewrite_images(payload["doc"], mapping)
            write_embeds(new, pages.embeds(payload["doc"]))  # 8a: the copy gets its own HTML block pages
        ni = TeachingItem(id=item_map[it.id], section_id=section_map[it.section_id], course_id=new.id, school_id=actor.school.id,
                          position=it.position, kind=it.kind, title=it.title, state=it.state,
                          available_from=it.available_from, available_until=it.available_until, payload=payload,
                          completion_rule=it.completion_rule, conditions=it.conditions or {},
                          hide_when_locked=it.hide_when_locked, created_by=actor.user.id)
        new_items.append(ni)
        session.add(ni)
    # 7c: the rules follow the copy (new ids); "only for" names students and groups of classes, so it is not copied.
    smap = {str(k): str(v) for k, v in section_map.items()}
    imap = {str(k): str(v) for k, v in item_map.items()}
    for x in [*new_sections, *new_items]:
        x.conditions = _remap(x.conditions, imap, smap)
    await session.flush()
    return new


def _remap(cond: dict, imap: dict[str, str], smap: dict[str, str]) -> dict:
    if not cond or not cond.get("rules"):
        return {}
    out = []
    for r in cond["rules"]:
        r = dict(r)
        if r.get("type") == "item" and r.get("item_id") in imap:
            r["item_id"] = imap[r["item_id"]]
        elif r.get("type") == "section" and r.get("section_id") in smap:
            r["section_id"] = smap[r["section_id"]]
        else:
            continue
        out.append(r)
    return {"op": cond.get("op", "all"), "rules": out} if out else {}


# --- Sections ----------------------------------------------------------------------------------------------------------

async def _section(session: AsyncSession, course: TeachingCourse, section_id: uuid.UUID) -> TeachingSection:
    s = (await session.execute(select(TeachingSection).where(TeachingSection.id == section_id,
                                                             TeachingSection.course_id == course.id))).scalar_one_or_none()
    if s is None:
        raise _err(status.HTTP_404_NOT_FOUND, "section_not_found", "section not found")
    return s


def _check_dates(start: datetime | None, end: datetime | None) -> None:
    if start and end and start >= end:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "dates", "the closing date must come after the opening date")


async def add_section(session: AsyncSession, actor: Actor, course_id: uuid.UUID, title: str) -> TeachingSection:
    c = await editable(session, actor, course_id)
    n = (await session.execute(select(func.count()).where(TeachingSection.course_id == c.id))).scalar_one()
    if n >= MAX_SECTIONS:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "too_many", f"a course has at most {MAX_SECTIONS} sections")
    top = (await session.execute(select(func.max(TeachingSection.position)).where(TeachingSection.course_id == c.id))).scalar()
    s = TeachingSection(course_id=c.id, school_id=c.school_id, position=(top + 1) if top is not None else 0, title=title)
    session.add(s)
    _touch(c)
    await session.flush()
    return s


async def update_section(session: AsyncSession, actor: Actor, course_id: uuid.UUID, section_id: uuid.UUID, changes: dict) -> TeachingSection:
    c = await editable(session, actor, course_id)
    s = await _section(session, c, section_id)
    for key in ("title", "state", "available_from", "available_until", "in_order"):
        if key in changes:
            setattr(s, key, changes[key])
    _check_dates(s.available_from, s.available_until)
    if "conditions" in changes:
        s.conditions = await _conditions(session, c, changes["conditions"], ("section", s.id), None)
    if "conditions" in changes or "in_order" in changes:
        await _refuse_loops(session, c)
    s.updated_at = now_utc()
    _touch(c)
    return s


async def _conditions(session: AsyncSession, c: TeachingCourse, raw: dict | None, own: tuple[str, uuid.UUID],
                      section_id: uuid.UUID | None) -> dict:
    """7c: checked conditions, with the groups and students of "only for" checked against the school."""
    items = {i.id: i for i in (await session.execute(select(TeachingItem).where(TeachingItem.course_id == c.id))).scalars()}
    sections = {s.id: s for s in (await session.execute(select(TeachingSection).where(TeachingSection.course_id == c.id))).scalars()}
    try:
        out = rules.check_conditions(raw, own=own, section_id=section_id, items=items, sections=sections)
    except rules.RuleError as exc:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.code, str(exc)) from None
    only = out.get("only") or {}
    gids = [uuid.UUID(x) for x in only.get("group_ids", [])]
    sids = [uuid.UUID(x) for x in only.get("student_ids", [])]
    if gids and len(set((await session.execute(select(ClassGroup.id).where(
            ClassGroup.school_id == c.school_id, ClassGroup.id.in_(gids)))).scalars())) != len(gids):
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "group_not_found", "a group is not one of this school's")
    if sids and len(set((await session.execute(select(ClassStudent.student_id).where(
            ClassStudent.school_id == c.school_id, ClassStudent.student_id.in_(sids)))).scalars())) != len(sids):
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "not_in_class", "a student is not in a class of this school")
    return out


async def _refuse_loops(session: AsyncSession, c: TeachingCourse) -> None:
    await session.flush()
    sections = list((await session.execute(select(TeachingSection).where(TeachingSection.course_id == c.id))).scalars())
    items = list((await session.execute(select(TeachingItem).where(TeachingItem.course_id == c.id))).scalars())
    loop = rules.find_loop(sections, items)
    if loop:
        raise CodedError(status.HTTP_422_UNPROCESSABLE_ENTITY, "condition_loop",
                         "these items wait for each other, so nobody could open them", extra={"titles": loop[:10]})


async def _refuse_if_referenced(session: AsyncSession, c: TeachingCourse, item_ids: set[uuid.UUID],
                                section_id: uuid.UUID | None = None) -> None:
    """7c (decision 5): an item or section that a condition uses is not deleted; the answer lists who uses it."""
    wanted_items = {str(i) for i in item_ids}
    users: list[str] = []
    sections = list((await session.execute(select(TeachingSection).where(TeachingSection.course_id == c.id))).scalars())
    items = list((await session.execute(select(TeachingItem).where(TeachingItem.course_id == c.id))).scalars())
    for x in [*sections, *items]:
        if x.id in item_ids or x.id == section_id or (isinstance(x, TeachingItem) and x.section_id == section_id):
            continue
        its, secs = rules.referenced(x.conditions)
        if its & wanted_items or (section_id is not None and str(section_id) in secs):
            users.append(x.title)
    if users:
        raise CodedError(status.HTTP_409_CONFLICT, "used_by_condition",
                         "a condition uses it: change that condition first", extra={"titles": users[:10]})


async def _refuse_if_used(session: AsyncSession, item_ids: list[uuid.UUID]) -> None:
    """7b (decision 5): an item a student has opened is hidden, never deleted (its results are kept)."""
    if item_ids and (await session.execute(select(ItemProgress.item_id).where(ItemProgress.item_id.in_(item_ids)).limit(1))).first():
        raise _err(status.HTTP_409_CONFLICT, "has_results", "students have opened it: hide it instead")


async def delete_section(session: AsyncSession, actor: Actor, course_id: uuid.UUID, section_id: uuid.UUID) -> None:
    c = await editable(session, actor, course_id)
    s = await _section(session, c, section_id)
    items = list((await session.execute(select(TeachingItem).where(TeachingItem.section_id == s.id))).scalars())
    await _refuse_if_used(session, [it.id for it in items])
    await _refuse_if_referenced(session, c, {it.id for it in items}, s.id)
    for it in items:
        await _forget_files(session, c, it)
    await session.delete(s)
    _touch(c)


# --- Items -------------------------------------------------------------------------------------------------------------

async def _item(session: AsyncSession, course: TeachingCourse, item_id: uuid.UUID) -> TeachingItem:
    it = (await session.execute(select(TeachingItem).where(TeachingItem.id == item_id,
                                                           TeachingItem.course_id == course.id))).scalar_one_or_none()
    if it is None:
        raise _err(status.HTTP_404_NOT_FOUND, "item_not_found", "item not found")
    return it


async def _payload(session: AsyncSession, actor: Actor, course: TeachingCourse, kind: str, raw: dict) -> dict:
    """The stored payload of an item of ``kind`` from what the client sent; refuses anything wrong."""
    if kind == "page":
        language = raw.get("language") or course.language
        if language not in ("en", "fr", "ar"):
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "page_invalid", "unknown page language")
        try:
            doc, images = pages.check(raw.get("doc") or pages.empty())
        except pages.PageError as exc:
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "page_invalid", str(exc)) from None
        if images:
            found = set((await session.execute(select(TeachingFile.id).where(
                TeachingFile.course_id == course.id, TeachingFile.kind == "image", TeachingFile.id.in_(images)))).scalars())
            if images - found:
                raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "page_invalid", "an image is not one of this course's images")
        attached = pages.attachments(doc)
        if attached:
            found = set((await session.execute(select(TeachingFile.id).where(
                TeachingFile.course_id == course.id, TeachingFile.kind == "file", TeachingFile.id.in_(attached)))).scalars())
            if attached - found:
                raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "page_invalid", "an attached file is not one of this course's files")
        blocks = pages.embeds(doc)
        if blocks and not actor.school.html_blocks_enabled:
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "html_blocks_off", "this school has turned HTML blocks off")
        write_embeds(course, blocks)
        return {"language": language, "doc": doc}
    if kind == "file":
        fid = _uuid(raw.get("file_id"))
        f = None if fid is None else (await session.execute(select(TeachingFile).where(
            TeachingFile.id == fid, TeachingFile.course_id == course.id, TeachingFile.kind == "file"))).scalar_one_or_none()
        if f is None:
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "file_missing", "upload the file first")
        return {"file_id": str(f.id)}
    if kind == "link":
        url = str(raw.get("url") or "").strip()
        if not _URL.match(url):
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "link_invalid", "a link must start with https://")
        return {"url": url}
    if kind == "lesson":
        cid, au_id = str(raw.get("content_course_id") or ""), str(raw.get("au_id") or "")
        for choice in await lesson_choices(session, actor):
            if choice["content_course_id"] == cid:
                for au in choice["aus"]:
                    if au["au_id"] == au_id:
                        return {"content_course_id": cid, "au_id": au_id, "course_title": choice["title"], "au_title": au["title"]}
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "lesson_not_available", "this lesson is not available to you now")
    raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "bad_kind", "unknown item type")


async def add_item(session: AsyncSession, actor: Actor, course_id: uuid.UUID, section_id: uuid.UUID, kind: str, title: str,
                   raw: dict) -> TeachingItem:
    c = await editable(session, actor, course_id)
    s = await _section(session, c, section_id)
    n = (await session.execute(select(func.count()).where(TeachingItem.course_id == c.id))).scalar_one()
    if n >= MAX_ITEMS:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "too_many", f"a course has at most {MAX_ITEMS} items")
    payload = await _payload(session, actor, c, kind, raw)
    top = (await session.execute(select(func.max(TeachingItem.position)).where(TeachingItem.section_id == s.id))).scalar()
    it = TeachingItem(section_id=s.id, course_id=c.id, school_id=c.school_id, position=(top + 1) if top is not None else 0,
                      kind=kind, title=title, payload=payload, created_by=actor.user.id)
    session.add(it)
    _touch(c)
    await session.flush()
    return it


async def update_item(session: AsyncSession, actor: Actor, course_id: uuid.UUID, item_id: uuid.UUID, changes: dict) -> TeachingItem:
    c = await editable(session, actor, course_id)
    it = await _item(session, c, item_id)
    for key in ("title", "state", "available_from", "available_until", "hide_when_locked"):
        if key in changes:
            setattr(it, key, changes[key])
    _check_dates(it.available_from, it.available_until)
    if "completion_rule" in changes:
        try:
            it.completion_rule = rules.check_rule(it.kind, changes["completion_rule"])
        except rules.RuleError as exc:
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, exc.code, str(exc)) from None
    if "conditions" in changes:
        it.conditions = await _conditions(session, c, changes["conditions"], ("item", it.id), it.section_id)
    if "conditions" in changes or "completion_rule" in changes:
        await _refuse_loops(session, c)
    if changes.get("payload") is not None:
        old_files = _files_of(it)
        it.payload = await _payload(session, actor, c, it.kind, changes["payload"])
        await _drop_files(session, c, old_files - _files_of(it))
    it.updated_at = now_utc()
    _touch(c)
    return it


async def delete_item(session: AsyncSession, actor: Actor, course_id: uuid.UUID, item_id: uuid.UUID) -> None:
    c = await editable(session, actor, course_id)
    it = await _item(session, c, item_id)
    await _refuse_if_used(session, [it.id])
    await _refuse_if_referenced(session, c, {it.id})
    await _forget_files(session, c, it)
    await session.delete(it)
    _touch(c)


async def reorder(session: AsyncSession, actor: Actor, course_id: uuid.UUID, order: list[tuple[uuid.UUID, list[uuid.UUID]]]) -> None:
    """The whole order in one go: every section once, every item once (an item may move to another section)."""
    c = await editable(session, actor, course_id)
    sections = {s.id: s for s in (await session.execute(select(TeachingSection).where(TeachingSection.course_id == c.id))).scalars()}
    items = {i.id: i for i in (await session.execute(select(TeachingItem).where(TeachingItem.course_id == c.id))).scalars()}
    sent_sections = [s for s, _ in order]
    sent_items = [i for _, its in order for i in its]
    if (len(sent_sections) != len(set(sent_sections)) or set(sent_sections) != set(sections)
            or len(sent_items) != len(set(sent_items)) or set(sent_items) != set(items)):
        raise _err(status.HTTP_409_CONFLICT, "order_changed", "the course changed meanwhile: reload it")
    for pos, (sid, its) in enumerate(order):
        sections[sid].position = pos
        for ipos, iid in enumerate(its):
            items[iid].section_id, items[iid].position = sid, ipos
    await _refuse_loops(session, c)  # 7c: "in order" sections and conditions after the move
    _touch(c)


async def page(session: AsyncSession, actor: Actor, course_id: uuid.UUID, item_id: uuid.UUID) -> dict:
    acc = await access(session, actor, course_id)
    it = await _item(session, acc.course, item_id)
    if it.kind != "page":
        raise _err(status.HTTP_404_NOT_FOUND, "item_not_found", "item not found")
    return {"id": it.id, "title": it.title, "language": it.payload.get("language") or acc.course.language,
            "doc": it.payload.get("doc") or pages.empty(), "can_edit": acc.can_edit}


# --- Files -------------------------------------------------------------------------------------------------------------

def course_prefix(course: TeachingCourse) -> str:
    return f"schools/{course.school_id}/tcourses/{course.id}"


def _file_key(course: TeachingCourse, file_id: uuid.UUID, stored_name: str) -> str:
    return f"{course_prefix(course)}/files/{file_id}/{stored_name}"


def stored_name(original: str, ext: str) -> str:
    base = original.rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    base = base.rsplit(".", 1)[0] if "." in base else base
    slug = _SAFE.sub("-", base).strip("-.")[:80] or "file"
    return f"{slug}.{ext}"


def _looks_like(ext: str, head: bytes, data_len: int) -> bool:
    """A light check that the bytes are what the name says (a renamed web page is refused)."""
    if ext == "pdf":
        return head.startswith(b"%PDF-")
    if ext == "png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == "gif":
        return head.startswith((b"GIF87a", b"GIF89a"))
    if ext == "webp":
        return head[:4] == b"RIFF" and head[8:12] == b"WEBP"
    if ext == "wav":
        return head[:4] == b"RIFF" and head[8:12] == b"WAVE"
    if ext == "ogg":
        return head.startswith(b"OggS")
    if ext == "webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    if ext in ("mp4", "m4a"):
        return head[4:8] == b"ftyp"
    if ext == "mp3":
        return head.startswith(b"ID3") or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0)
    if ext in DOWNLOADED:
        return head.startswith(b"PK\x03\x04")
    if ext == "txt":
        low = head.lstrip().lower()
        return b"\x00" not in head and not low.startswith((b"<!doctype", b"<html", b"<script", b"<svg"))
    return False


async def upload(session: AsyncSession, actor: Actor, course_id: uuid.UUID, file: UploadFile, kind: str) -> TeachingFile:
    c = await editable(session, actor, course_id)
    original = (file.filename or "").strip()
    ext = original.rsplit(".", 1)[-1].lower() if "." in original else ""
    allowed = IMAGE_TYPES if kind == "image" else VIEWED | DOWNLOADED
    if ext not in allowed:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "file_type", "this type of file cannot be added")
    limit = MAX_IMAGE if kind == "image" else MAX_FILE
    chunks: list[bytes] = []
    total = 0
    while True:
        part = await file.read(CHUNK)
        if not part:
            break
        total += len(part)
        if total > limit:
            raise _err(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "file_too_big", f"at most {limit // (1024 * 1024)} MB")
        chunks.append(part)
    data = b"".join(chunks)
    if not data:
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "file_empty", "the file is empty")
    if ext == "txt":
        try:
            data.decode("utf-8")
        except UnicodeDecodeError:
            raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "file_mismatch", "this file is not what its name says") from None
    if not _looks_like(ext, data[:64], len(data)):
        raise _err(status.HTTP_422_UNPROCESSABLE_ENTITY, "file_mismatch", "this file is not what its name says")
    name = (original.rsplit("/", 1)[-1].rsplit("\\", 1)[-1] or "file")[:200]
    f = TeachingFile(id=uuid.uuid4(), course_id=c.id, school_id=c.school_id, kind=kind, name=name, ext=ext, size=len(data),
                     created_by=actor.user.id, storage_key="")
    f.storage_key = _file_key(c, f.id, stored_name(name, ext))
    get_store().put(f.storage_key, data)
    session.add(f)
    _touch(c)
    await session.flush()
    return f


def _files_of(it: TeachingItem) -> set[str]:
    p = it.payload or {}
    if it.kind == "file" and p.get("file_id"):
        return {str(p["file_id"])}
    if it.kind == "page" and isinstance(p.get("doc"), dict):
        return pages.files_used(p["doc"])  # images and (8a) attachments
    return set()


def embed_rel(embed_id: str) -> str:
    """Where an HTML block is under the course's media address (the content server serves it with its own rules)."""
    return f"embeds/{embed_id}.html"


def write_embeds(course: TeachingCourse, blocks: dict[str, str]) -> None:
    """8a: each HTML block becomes its own page on the content server (named by its content, so unchanged blocks are
    not written again). Old blocks are left: they are a few KB, unreachable without the course's 3-hour address, and
    removed with the course's folder."""
    store = get_store()
    for eid, html in blocks.items():
        key = f"{course_prefix(course)}/files/{embed_rel(eid)}"
        if not store.exists(key):
            store.put(key, pages.embed_page(html))


async def _drop_files(session: AsyncSession, course: TeachingCourse, ids: set[str]) -> None:
    """Delete files no item of the course uses any more (a copied page may share nothing: copies have their own files)."""
    if not ids:
        return
    still = set()
    for other in (await session.execute(select(TeachingItem).where(TeachingItem.course_id == course.id))).scalars():
        still |= _files_of(other)
    store = get_store()
    for fid in ids - still:
        f = (await session.execute(select(TeachingFile).where(TeachingFile.id == _uuid(fid),
                                                              TeachingFile.course_id == course.id))).scalar_one_or_none()
        if f is not None:
            store.delete_prefix(f.storage_key.rsplit("/", 1)[0])
            await session.delete(f)


async def _forget_files(session: AsyncSession, course: TeachingCourse, it: TeachingItem) -> None:
    ids = _files_of(it)
    it.payload = {}
    await session.flush()
    await _drop_files(session, course, ids)


async def file_row(session: AsyncSession, course: TeachingCourse, file_id: uuid.UUID) -> TeachingFile:
    f = (await session.execute(select(TeachingFile).where(TeachingFile.id == file_id,
                                                          TeachingFile.course_id == course.id))).scalar_one_or_none()
    if f is None:
        raise _err(status.HTTP_404_NOT_FOUND, "file_not_found", "file not found")
    return f
