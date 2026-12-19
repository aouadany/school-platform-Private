"""Group 6b: a student's "My courses" and Open / Continue (a REAL, counted cmi5 launch). Students only: the owner, school
admins, teachers, coordinators and parents get 403 (they use "Test (tracked)" from 6a). 7b: the teachers' own courses
given to the student (/my-courses/teaching/...), rules in app/my_teaching.py."""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app import content_preview as preview
from app import my_courses, my_teaching, teaching
from app.api import school_teaching as staff
from app.api.errors import CodedError
from app.api.schemas import MyCourseOut, PreviewLinkOut
from app.db import get_session
from content_server import tokens
from app.school_access import Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}/my-courses", tags=["my courses"])

_ANY = school_actor("student")


async def student(actor: Actor = Depends(_ANY)) -> Actor:
    if actor.is_owner or "student" not in actor.roles:
        raise CodedError(status.HTTP_403_FORBIDDEN, "students_only", "only students have My courses")
    return actor


@router.get("", response_model=list[MyCourseOut])
async def list_my_courses(actor: Actor = Depends(student), session: AsyncSession = Depends(get_session)) -> list[MyCourseOut]:
    return [MyCourseOut(**c) for c in await my_courses.my_courses(session, actor.school, actor.user)]


@router.post("/{course_id}/open", response_model=PreviewLinkOut)
async def open_my_course(course_id: uuid.UUID, au: int | None = Query(default=None, ge=1, le=10000),
                         actor: Actor = Depends(student), session: AsyncSession = Depends(get_session)) -> Response:
    """A one-time link to the lesson; everything the lesson sends counts in the student's progress."""
    body = PreviewLinkOut(**await my_courses.open_course(session, actor.school, actor.user, course_id, au))
    return Response(body.model_dump_json(), media_type="application/json", headers={"Cache-Control": "no-store"})


# --- The teachers' own courses given to the student (7b) ----------------------------------------------------------------


class MyTeachingRowOut(BaseModel):
    course_id: uuid.UUID
    title: str
    description: str | None
    language: str
    state: Literal["open", "read_only", "upcoming"]
    available_from: datetime | None
    available_until: datetime | None
    items_done: int
    items_counted: int


class MyLessonOut(BaseModel):
    course_title: str | None
    au_title: str | None
    available: bool
    licensed: bool
    status: str


class MyItemOut(BaseModel):
    id: uuid.UUID
    section_id: uuid.UUID
    kind: str
    title: str
    language: str | None = None
    file: staff.FileOut | None = None
    url: str | None = None
    lesson: MyLessonOut | None = None
    viewed: bool
    done: bool
    completion_rule: str = "viewed"  # 7c
    status: str = "not_started"  # excused / complete / failed / started / not_started
    complete: bool = False
    counted: bool = True
    locked: bool = False
    reasons: list[dict] = []  # why it is locked, in codes the screen turns into words
    can_mark: bool = False


class MySectionOut(BaseModel):
    id: uuid.UUID
    title: str
    locked: bool = False
    reasons: list[dict] = []
    items: list[MyItemOut]


class MyTeachingOut(BaseModel):
    course_id: uuid.UUID
    title: str
    description: str | None
    language: str
    state: Literal["open", "read_only"]
    available_until: datetime | None
    sections: list[MySectionOut]


class MyPageOut(BaseModel):
    id: uuid.UUID
    title: str
    language: str
    doc: dict
    media_base: str
    images: dict[str, str]
    files: dict[str, staff.PageFileOut] = {}
    html_blocks: bool = True


def _no_store(body: BaseModel) -> Response:
    return Response(body.model_dump_json(), media_type="application/json", headers={"Cache-Control": "no-store"})


@router.get("/teaching", response_model=list[MyTeachingRowOut])
async def my_teaching_courses(actor: Actor = Depends(student), session: AsyncSession = Depends(get_session)) -> list[MyTeachingRowOut]:
    """The teachers' courses given to this student (published, through their class, a group or by name)."""
    return [MyTeachingRowOut(**c) for c in await my_teaching.list_courses(session, actor.school, actor.user)]


@router.get("/teaching/{course_id}", response_model=MyTeachingOut)
async def my_teaching_course(course_id: uuid.UUID, actor: Actor = Depends(student),
                             session: AsyncSession = Depends(get_session)) -> MyTeachingOut:
    return MyTeachingOut(**await my_teaching.detail(session, actor.school, actor.user, course_id))


async def _record(session: AsyncSession, actor: Actor, reach: dict, it, done: bool) -> None:
    statements = await my_teaching.record(session, actor.school, actor.user, reach, it, done)
    await session.commit()
    await my_teaching.send(statements)


@router.get("/teaching/{course_id}/items/{item_id}/page", response_model=MyPageOut)
async def my_page(course_id: uuid.UUID, item_id: uuid.UUID, actor: Actor = Depends(student),
                  session: AsyncSession = Depends(get_session)) -> Response:
    """A page to read (records "viewed" the first time, while the course is open)."""
    reach, it = await my_teaching.visible_item(session, actor.school, actor.user, course_id, item_id)
    if it.kind != "page":
        raise CodedError(status.HTTP_404_NOT_FOUND, "item_not_found", "item not found")
    course = reach["course"]
    doc = it.payload.get("doc") or {"type": "doc", "content": [{"type": "paragraph"}]}
    body = MyPageOut(id=it.id, title=it.title, language=it.payload.get("language") or course.language, doc=doc,
                     media_base=staff._media_base(course), images={str(f.id): staff._rel(f) for f in await staff._images(session, course)},
                     files=await staff.page_files(session, course, doc), html_blocks=actor.school.html_blocks_enabled)
    await _record(session, actor, reach, it, False)
    return _no_store(body)


@router.post("/teaching/{course_id}/items/{item_id}/open", response_model=staff.OpenOut)
async def my_open(course_id: uuid.UUID, item_id: uuid.UUID, actor: Actor = Depends(student),
                  session: AsyncSession = Depends(get_session)) -> Response:
    """A one-time link: a file (records "viewed") or a lesson of Our content (a real, counted launch; needs a licence)."""
    reach, it = await my_teaching.visible_item(session, actor.school, actor.user, course_id, item_id)
    course = reach["course"]
    fid = teaching._uuid((it.payload or {}).get("file_id"))
    if it.kind == "file" and fid is not None:
        f = await teaching.file_row(session, course, fid)
        token = tokens.make_launch(teaching.course_prefix(course), str(course.id), staff._rel(f))
        body = staff.OpenOut(url=f"{preview.content_origin()}/launch?t={token}",
                             opens="download" if f.ext in teaching.DOWNLOADED else "viewer", expires_in=tokens.LAUNCH_SECONDS)
        await _record(session, actor, reach, it, False)
        return _no_store(body)
    if it.kind == "lesson":
        link = await my_teaching.open_lesson(session, actor.school, actor.user, it)
        await session.commit()
        return _no_store(staff.OpenOut(url=link["url"], opens="lesson", expires_in=link["expires_in"]))
    raise CodedError(status.HTTP_409_CONFLICT, "cannot_open", "this item cannot be opened now")


@router.post("/teaching/{course_id}/items/{item_id}/viewed", status_code=status.HTTP_204_NO_CONTENT)
async def my_viewed(course_id: uuid.UUID, item_id: uuid.UUID, actor: Actor = Depends(student),
                    session: AsyncSession = Depends(get_session)) -> Response:
    """A link the student opened (the platform never sees the outside page itself)."""
    reach, it = await my_teaching.visible_item(session, actor.school, actor.user, course_id, item_id)
    await _record(session, actor, reach, it, False)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/teaching/{course_id}/items/{item_id}/done", response_model=MyTeachingOut)
async def my_done(course_id: uuid.UUID, item_id: uuid.UUID, actor: Actor = Depends(student),
                  session: AsyncSession = Depends(get_session)) -> MyTeachingOut:
    """"Mark as done" (page, file, link), once and for good in 7b."""
    reach, it = await my_teaching.visible_item(session, actor.school, actor.user, course_id, item_id)
    await _record(session, actor, reach, it, True)
    return MyTeachingOut(**await my_teaching.detail(session, actor.school, actor.user, course_id))
