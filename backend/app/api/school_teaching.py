"""The teacher's course builder (group 7a) and giving a course to classes, groups and students (7b):
/api/schools/{school_id}/teaching/... Behind ``school_actor`` like every school route; who may see and change what is in
app/teaching.py and app/teaching_give.py. Students and parents have no route here (theirs: app/api/my_courses.py)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import content_preview as preview
from app import teaching
from app import teaching_give as give
from app import teaching_page
from app import teaching_grid as grid_rules
from app.api.errors import CodedError
from app.db import get_session
from app.models import ContentAu, ContentVersion, TeachingFile
from app.school_access import ADMIN, Actor, school_actor
from content_server import tokens

router = APIRouter(prefix="/api/schools/{school_id}/teaching", tags=["teaching courses"])

STAFF = school_actor(ADMIN, "teacher", "coordinator")
State = Literal["draft", "published", "hidden"]
Language = Literal["en", "fr", "ar"]
Kind = Literal["page", "file", "link", "lesson"]


def _title(v: str) -> str:
    v = " ".join(v.split())
    if not v:
        raise ValueError("a title is needed")
    return v


# --- Shapes ------------------------------------------------------------------------------------------------------------

class CourseIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    language: Language = "en"

    @field_validator("title")
    @classmethod
    def _t(cls, v: str) -> str:
        return _title(v)


class CoursePatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    language: Language | None = None
    state: State | None = None

    @field_validator("title")
    @classmethod
    def _t(cls, v: str | None) -> str | None:
        return v if v is None else _title(v)


class CopyIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def _t(cls, v: str) -> str:
        return _title(v)


class EditorsIn(BaseModel):
    teacher_ids: list[uuid.UUID] = Field(default=[], max_length=50)


class SectionIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)

    @field_validator("title")
    @classmethod
    def _t(cls, v: str) -> str:
        return _title(v)


class SectionPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    state: State | None = None
    available_from: datetime | None = None
    available_until: datetime | None = None
    in_order: bool | None = None
    conditions: dict | None = None  # 7c

    @field_validator("title")
    @classmethod
    def _t(cls, v: str | None) -> str | None:
        return v if v is None else _title(v)


class ItemIn(BaseModel):
    section_id: uuid.UUID
    kind: Kind
    title: str = Field(min_length=1, max_length=200)
    payload: dict = Field(default_factory=dict)

    @field_validator("title")
    @classmethod
    def _t(cls, v: str) -> str:
        return _title(v)


class ItemPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    state: State | None = None
    available_from: datetime | None = None
    available_until: datetime | None = None
    payload: dict | None = None
    completion_rule: str | None = Field(default=None, max_length=20)  # 7c (empty = the default)
    conditions: dict | None = None  # 7c
    hide_when_locked: bool | None = None  # 7c

    @field_validator("title")
    @classmethod
    def _t(cls, v: str | None) -> str | None:
        return v if v is None else _title(v)


class OrderSection(BaseModel):
    id: uuid.UUID
    items: list[uuid.UUID] = Field(default=[], max_length=teaching.MAX_ITEMS)


class OrderIn(BaseModel):
    sections: list[OrderSection] = Field(max_length=teaching.MAX_SECTIONS)


class PersonOut(BaseModel):
    id: uuid.UUID
    display_name: str


class CourseRowOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    language: str
    state: str
    ever_published: bool
    author_id: uuid.UUID | None
    author_name: str | None
    updated_at: datetime
    sections: int
    items: int
    given_to: list[str] = []
    can_edit: bool
    can_manage: bool


class FileOut(BaseModel):
    id: uuid.UUID
    name: str
    ext: str
    size: int
    opens: Literal["viewer", "download"]


class LessonOut(BaseModel):
    content_course_id: str | None
    au_id: str | None
    course_title: str | None
    au_title: str | None
    available: bool


class ItemOut(BaseModel):
    id: uuid.UUID
    section_id: uuid.UUID
    kind: str
    title: str
    state: str
    available_from: datetime | None
    available_until: datetime | None
    language: str | None = None
    file: FileOut | None = None
    url: str | None = None
    lesson: LessonOut | None = None
    completion_rule: str = "viewed"
    conditions: dict = {}
    hide_when_locked: bool = False


class SectionOut(BaseModel):
    id: uuid.UUID
    title: str
    state: str
    available_from: datetime | None
    available_until: datetime | None
    in_order: bool
    conditions: dict = {}
    items: list[ItemOut] = []


class CourseOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    language: str
    state: str
    ever_published: bool
    author_id: uuid.UUID | None
    author_name: str | None
    updated_at: datetime
    can_edit: bool
    can_manage: bool
    audience_names: dict[str, str] = {}  # 7c: names of the groups and students in "only for"
    editors: list[PersonOut]
    sections: list[SectionOut]


class PageFileOut(BaseModel):
    """8a: a course file shown as an attachment card in a page."""
    path: str  # under media_base
    name: str
    ext: str
    size: int
    opens: Literal["viewer", "download"]


class PageOut(BaseModel):
    id: uuid.UUID
    title: str
    language: str
    doc: dict
    can_edit: bool
    media_base: str
    images: dict[str, str]
    files: dict[str, PageFileOut] = {}
    html_blocks: bool = True  # 8a: false when the school turned HTML blocks off (the page shows a notice instead)


class UploadOut(BaseModel):
    id: uuid.UUID
    name: str
    ext: str
    size: int
    kind: str
    path: str  # where it is under the course's media address (images in a page)


class OpenOut(BaseModel):
    url: str
    opens: Literal["viewer", "download", "lesson"]
    expires_in: int


class LessonAuChoice(BaseModel):
    au_id: str
    title: str
    position: int


class LessonChoice(BaseModel):
    content_course_id: str
    title: str
    aus: list[LessonAuChoice]


def _no_store(body: BaseModel) -> Response:
    return Response(body.model_dump_json(), media_type="application/json", headers={"Cache-Control": "no-store"})


def _media_base(course) -> str:
    return f"{preview.content_origin()}/s/{tokens.make_session(teaching.course_prefix(course), str(course.id))}/"


def _rel(f) -> str:
    return f.storage_key.split("/files/", 1)[1]


async def page_files(session: AsyncSession, course, doc: dict) -> dict[str, PageFileOut]:
    """The attachment cards of a page: only the files it names, only of this course."""
    ids = teaching_page.attachments(doc) if isinstance(doc, dict) else set()
    if not ids:
        return {}
    rows = (await session.execute(select(TeachingFile).where(TeachingFile.course_id == course.id, TeachingFile.kind == "file",
                                                             TeachingFile.id.in_(ids)))).scalars()
    return {str(f.id): PageFileOut(path=_rel(f), name=f.name, ext=f.ext, size=f.size,
                                   opens="download" if f.ext in teaching.DOWNLOADED else "viewer") for f in rows}


# --- Courses -----------------------------------------------------------------------------------------------------------

@router.get("/courses", response_model=list[CourseRowOut])
async def list_courses(actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> list[CourseRowOut]:
    return [CourseRowOut(**r) for r in await teaching.list_courses(session, actor)]


@router.post("/courses", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
async def create_course(body: CourseIn, actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> CourseOut:
    c = await teaching.create_course(session, actor, body.title, body.description, body.language)
    await session.commit()
    return CourseOut(**await teaching.detail(session, actor, c.id))


@router.get("/courses/{course_id}", response_model=CourseOut)
async def get_course(course_id: uuid.UUID, actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> CourseOut:
    return CourseOut(**await teaching.detail(session, actor, course_id))


@router.patch("/courses/{course_id}", response_model=CourseOut)
async def patch_course(course_id: uuid.UUID, body: CoursePatch, actor: Actor = Depends(STAFF),
                       session: AsyncSession = Depends(get_session)) -> CourseOut:
    changes = body.model_dump(exclude_unset=True)
    for key in ("title", "language", "state"):
        if key in changes and changes[key] is None:
            changes.pop(key)
    await teaching.update_course(session, actor, course_id, changes)
    await session.commit()
    return CourseOut(**await teaching.detail(session, actor, course_id))


@router.delete("/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_course(course_id: uuid.UUID, actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> Response:
    await teaching.delete_course(session, actor, course_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/courses/{course_id}/copy", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
async def copy_course(course_id: uuid.UUID, body: CopyIn, actor: Actor = Depends(STAFF),
                      session: AsyncSession = Depends(get_session)) -> CourseOut:
    c = await teaching.copy_course(session, actor, course_id, body.title)
    await session.commit()
    return CourseOut(**await teaching.detail(session, actor, c.id))


@router.put("/courses/{course_id}/editors", response_model=CourseOut)
async def set_editors(course_id: uuid.UUID, body: EditorsIn, actor: Actor = Depends(STAFF),
                      session: AsyncSession = Depends(get_session)) -> CourseOut:
    await teaching.set_editors(session, actor, course_id, body.teacher_ids)
    await session.commit()
    return CourseOut(**await teaching.detail(session, actor, course_id))


@router.get("/teachers", response_model=list[PersonOut])
async def teachers(actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> list[PersonOut]:
    """The school's teachers, to choose co-editors (only the author or a school admin may choose, see set_editors)."""
    if not teaching.can_create(actor):
        raise CodedError(status.HTTP_403_FORBIDDEN, "not_allowed", "teachers and school admins only")
    return [PersonOut(**t) for t in await teaching.teachers_of_school(session, actor)]


@router.get("/lessons", response_model=list[LessonChoice])
async def lessons(actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> list[LessonChoice]:
    if not teaching.can_create(actor):
        raise CodedError(status.HTTP_403_FORBIDDEN, "not_allowed", "teachers and school admins only")
    return [LessonChoice(**c) for c in await teaching.lesson_choices(session, actor)]


@router.put("/courses/{course_id}/order", response_model=CourseOut)
async def reorder(course_id: uuid.UUID, body: OrderIn, actor: Actor = Depends(STAFF),
                  session: AsyncSession = Depends(get_session)) -> CourseOut:
    await teaching.reorder(session, actor, course_id, [(s.id, s.items) for s in body.sections])
    await session.commit()
    return CourseOut(**await teaching.detail(session, actor, course_id))


# --- Sections and items ------------------------------------------------------------------------------------------------

@router.post("/courses/{course_id}/sections", response_model=CourseOut, status_code=status.HTTP_201_CREATED)
async def add_section(course_id: uuid.UUID, body: SectionIn, actor: Actor = Depends(STAFF),
                      session: AsyncSession = Depends(get_session)) -> CourseOut:
    await teaching.add_section(session, actor, course_id, body.title)
    await session.commit()
    return CourseOut(**await teaching.detail(session, actor, course_id))


@router.patch("/courses/{course_id}/sections/{section_id}", response_model=CourseOut)
async def patch_section(course_id: uuid.UUID, section_id: uuid.UUID, body: SectionPatch, actor: Actor = Depends(STAFF),
                        session: AsyncSession = Depends(get_session)) -> CourseOut:
    changes = body.model_dump(exclude_unset=True)
    for key in ("title", "state", "in_order"):
        if key in changes and changes[key] is None:
            changes.pop(key)
    if "conditions" in changes and changes["conditions"] is None:
        changes["conditions"] = {}
    await teaching.update_section(session, actor, course_id, section_id, changes)
    await session.commit()
    return CourseOut(**await teaching.detail(session, actor, course_id))


@router.delete("/courses/{course_id}/sections/{section_id}", response_model=CourseOut)
async def delete_section(course_id: uuid.UUID, section_id: uuid.UUID, actor: Actor = Depends(STAFF),
                         session: AsyncSession = Depends(get_session)) -> CourseOut:
    await teaching.delete_section(session, actor, course_id, section_id)
    await session.commit()
    return CourseOut(**await teaching.detail(session, actor, course_id))


@router.post("/courses/{course_id}/items", response_model=ItemOut, status_code=status.HTTP_201_CREATED)
async def add_item(course_id: uuid.UUID, body: ItemIn, actor: Actor = Depends(STAFF),
                   session: AsyncSession = Depends(get_session)) -> ItemOut:
    it = await teaching.add_item(session, actor, course_id, body.section_id, body.kind, body.title, body.payload)
    await session.commit()
    return await _item_out(session, actor, course_id, it.id)


@router.patch("/courses/{course_id}/items/{item_id}", response_model=ItemOut)
async def patch_item(course_id: uuid.UUID, item_id: uuid.UUID, body: ItemPatch, actor: Actor = Depends(STAFF),
                     session: AsyncSession = Depends(get_session)) -> ItemOut:
    changes = body.model_dump(exclude_unset=True)
    for key in ("title", "state", "hide_when_locked"):
        if key in changes and changes[key] is None:
            changes.pop(key)
    if "conditions" in changes and changes["conditions"] is None:
        changes["conditions"] = {}
    await teaching.update_item(session, actor, course_id, item_id, changes)
    await session.commit()
    return await _item_out(session, actor, course_id, item_id)


@router.delete("/courses/{course_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_item(course_id: uuid.UUID, item_id: uuid.UUID, actor: Actor = Depends(STAFF),
                      session: AsyncSession = Depends(get_session)) -> Response:
    await teaching.delete_item(session, actor, course_id, item_id)
    await session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


async def _item_out(session: AsyncSession, actor: Actor, course_id: uuid.UUID, item_id: uuid.UUID) -> ItemOut:
    d = await teaching.detail(session, actor, course_id)
    for s in d["sections"]:
        for it in s["items"]:
            if it["id"] == item_id:
                return ItemOut(**it)
    raise CodedError(status.HTTP_404_NOT_FOUND, "item_not_found", "item not found")


@router.get("/courses/{course_id}/items/{item_id}/page", response_model=PageOut)
async def get_page(course_id: uuid.UUID, item_id: uuid.UUID, actor: Actor = Depends(STAFF),
                   session: AsyncSession = Depends(get_session)) -> Response:
    """The page and a 3-hour address for its images on the content server (never the app's own origin)."""
    p = await teaching.page(session, actor, course_id, item_id)
    course = (await teaching.access(session, actor, course_id)).course
    files = {str(f.id): _rel(f) for f in await _images(session, course)}
    return _no_store(PageOut(**p, media_base=_media_base(course), images=files, files=await page_files(session, course, p["doc"]),
                             html_blocks=actor.school.html_blocks_enabled))


async def _images(session: AsyncSession, course) -> list:
    return list((await session.execute(select(TeachingFile).where(TeachingFile.course_id == course.id,
                                                                  TeachingFile.kind == "image"))).scalars())


# --- Files and opening -------------------------------------------------------------------------------------------------

@router.post("/courses/{course_id}/files", response_model=UploadOut, status_code=status.HTTP_201_CREATED)
async def upload(course_id: uuid.UUID, file: UploadFile = File(...), kind: Literal["file", "image"] = Form("file"),
                 actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> UploadOut:
    f = await teaching.upload(session, actor, course_id, file, kind)
    await session.commit()
    return UploadOut(id=f.id, name=f.name, ext=f.ext, size=f.size, kind=f.kind, path=_rel(f))


@router.get("/courses/{course_id}/media", response_model=dict)
async def media(course_id: uuid.UUID, actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> Response:
    """A fresh 3-hour address for this course's images (the page editor asks again when it has expired)."""
    course = (await teaching.access(session, actor, course_id)).course
    return Response(f'{{"media_base": "{_media_base(course)}"}}', media_type="application/json",
                    headers={"Cache-Control": "no-store"})


@router.post("/courses/{course_id}/items/{item_id}/open", response_model=OpenOut)
async def open_item(course_id: uuid.UUID, item_id: uuid.UUID, actor: Actor = Depends(STAFF),
                    session: AsyncSession = Depends(get_session)) -> Response:
    """A one-time address (60 seconds to start) for a file item or a lesson item. Staff preview: nothing is tracked."""
    acc = await teaching.access(session, actor, course_id)
    d = await teaching.detail(session, actor, course_id)
    item = next((it for s in d["sections"] for it in s["items"] if it["id"] == item_id), None)
    if item is None:
        raise CodedError(status.HTTP_404_NOT_FOUND, "item_not_found", "item not found")
    if item["kind"] == "file" and item.get("file"):
        f = await teaching.file_row(session, acc.course, item["file"]["id"])
        token = tokens.make_launch(teaching.course_prefix(acc.course), str(acc.course.id), _rel(f))
        return _no_store(OpenOut(url=f"{preview.content_origin()}/launch?t={token}", opens=item["file"]["opens"],
                                 expires_in=tokens.LAUNCH_SECONDS))
    if item["kind"] == "lesson" and item["lesson"]["available"]:
        lesson = item["lesson"]
        position = await _au_position(session, lesson["content_course_id"], lesson["au_id"])
        teacher_id = None if actor.is_admin else actor.user.id
        link = await preview.school_link(session, actor.user, actor.school, uuid.UUID(lesson["content_course_id"]), position,
                                         teacher_id)
        return _no_store(OpenOut(url=link["url"], opens="lesson", expires_in=link["expires_in"]))
    raise CodedError(status.HTTP_409_CONFLICT, "cannot_open", "this item cannot be opened now")


async def _au_position(session: AsyncSession, content_course_id: str, au_id: str) -> int | None:
    row = (await session.execute(select(ContentAu.position).join(ContentVersion, ContentVersion.id == ContentAu.version_id).where(
        ContentVersion.course_id == uuid.UUID(content_course_id), ContentVersion.status == "published",
        ContentAu.au_id == au_id))).scalar_one_or_none()
    return row



# --- Giving the course (7b) --------------------------------------------------------------------------------------------

AfterUntil = Literal["read_only", "closed"]


class WindowIn(BaseModel):
    available_from: datetime | None = None
    available_until: datetime | None = None
    after_until: AfterUntil = "read_only"

    def window(self) -> give.Window:
        return give.Window(self.available_from, self.available_until, self.after_until)


class GiveIn(WindowIn):
    class_id: uuid.UUID
    whole_class: bool = False
    group_ids: list[uuid.UUID] = Field(default=[], max_length=50)
    student_ids: list[uuid.UUID] = Field(default=[], max_length=300)


class AssignmentOut(BaseModel):
    id: uuid.UUID
    class_id: uuid.UUID
    class_name: str
    class_archived: bool
    target: Literal["class", "group", "student"]
    group_id: uuid.UUID | None
    group_name: str | None
    group_archived: bool
    student_id: uuid.UUID | None
    student_name: str | None
    available_from: datetime | None
    available_until: datetime | None
    after_until: AfterUntil
    state: Literal["open", "upcoming", "read_only", "closed"]
    can_change: bool


class LicenceWarningOut(BaseModel):
    content_course_id: uuid.UUID
    title: str
    missing: int
    total: int


class GivenOut(BaseModel):
    assignments: list[AssignmentOut]
    warnings: list[LicenceWarningOut]
    reached: int  # students the course reaches now (live classes and groups, chosen students still in the class)


class ClassChoiceOut(BaseModel):
    id: uuid.UUID
    name: str


async def _given(session: AsyncSession, actor: Actor, course_id: uuid.UUID) -> GivenOut:
    return GivenOut(**await give.list_given(session, actor, course_id))


@router.get("/courses/{course_id}/given", response_model=GivenOut)
async def given(course_id: uuid.UUID, actor: Actor = Depends(STAFF), session: AsyncSession = Depends(get_session)) -> GivenOut:
    return await _given(session, actor, course_id)


@router.get("/courses/{course_id}/give-classes", response_model=list[ClassChoiceOut])
async def give_classes(course_id: uuid.UUID, actor: Actor = Depends(STAFF),
                       session: AsyncSession = Depends(get_session)) -> list[ClassChoiceOut]:
    """The classes this person may give the course to: a school admin any live class, a teacher the classes they teach."""
    return [ClassChoiceOut(**c) for c in await give.give_choices(session, actor, course_id)]


@router.post("/courses/{course_id}/given", response_model=GivenOut)
async def give_course(course_id: uuid.UUID, body: GiveIn, actor: Actor = Depends(STAFF),
                      session: AsyncSession = Depends(get_session)) -> GivenOut:
    await give.give(session, actor, course_id, body.class_id, body.whole_class, body.group_ids, body.student_ids, body.window())
    await session.commit()
    return await _given(session, actor, course_id)


@router.patch("/courses/{course_id}/given/{assignment_id}", response_model=GivenOut)
async def change_given(course_id: uuid.UUID, assignment_id: uuid.UUID, body: WindowIn, actor: Actor = Depends(STAFF),
                       session: AsyncSession = Depends(get_session)) -> GivenOut:
    await give.change(session, actor, course_id, assignment_id, body.window())
    await session.commit()
    return await _given(session, actor, course_id)


@router.delete("/courses/{course_id}/given/{assignment_id}", response_model=GivenOut)
async def take_back(course_id: uuid.UUID, assignment_id: uuid.UUID, actor: Actor = Depends(STAFF),
                    session: AsyncSession = Depends(get_session)) -> GivenOut:
    await give.take_back(session, actor, course_id, assignment_id)
    await session.commit()
    return await _given(session, actor, course_id)


# --- 7c: the teacher's grid and overrides ---------------------------------------------------------------------------------

class GridClassOut(BaseModel):
    id: uuid.UUID
    name: str
    archived: bool


class GridItemOut(BaseModel):
    id: uuid.UUID
    title: str
    kind: str
    section_title: str
    completion_rule: str


class GridGroupOut(BaseModel):
    id: uuid.UUID
    name: str
    member_ids: list[uuid.UUID]


class GridCellOut(BaseModel):
    status: str  # excused / complete / failed / started / not_started / not_for
    locked: bool
    reasons: list[dict]
    override: Literal["complete", "excused"] | None
    hidden: bool


class GridStudentOut(BaseModel):
    id: uuid.UUID
    display_name: str
    done: int
    counted: int
    cells: dict[str, GridCellOut]


class GridOut(BaseModel):
    classes: list[GridClassOut]
    class_id: uuid.UUID | None
    can_override: bool
    items: list[GridItemOut]
    groups: list[GridGroupOut]
    students: list[GridStudentOut]


class OverrideIn(BaseModel):
    class_id: uuid.UUID
    student_id: uuid.UUID
    item_id: uuid.UUID
    override: Literal["complete", "excused"] | None


@router.get("/courses/{course_id}/grid", response_model=GridOut)
async def get_grid(course_id: uuid.UUID, class_id: uuid.UUID | None = None, actor: Actor = Depends(STAFF),
                   session: AsyncSession = Depends(get_session)) -> Response:
    body = GridOut(**await grid_rules.grid(session, actor, course_id, class_id))
    return Response(body.model_dump_json(), media_type="application/json", headers={"Cache-Control": "no-store"})


@router.put("/courses/{course_id}/grid/override", response_model=GridOut)
async def put_override(course_id: uuid.UUID, body: OverrideIn, actor: Actor = Depends(STAFF),
                       session: AsyncSession = Depends(get_session)) -> GridOut:
    await grid_rules.set_override(session, actor, course_id, body.class_id, body.student_id, body.item_id, body.override)
    await session.commit()
    return GridOut(**await grid_rules.grid(session, actor, course_id, body.class_id))
