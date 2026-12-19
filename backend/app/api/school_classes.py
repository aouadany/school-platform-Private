"""Classes of ONE school (group 4a). Every route depends on ``school_actor`` (the single door); the rules about who sees
and changes what are in app/classes.py.

- school admin / owner: every class; create, edit, archive, set the teachers, add and remove students.
- teacher: creates a class of their own (becomes its teacher); edits and fills the classes they teach; resets passwords of
  their active students (see app/classes.py).
- coordinator: read only, for the classes of their assigned teachers; may reset those students' passwords.
- student: sees their active classes and the teachers, never the other students.
Anything outside the school or outside the person's reach is a 404."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import classes as rules
from app import class_groups, class_progress, licences, people
from app.api.schemas import (
    ClassProgressOut,
    AssignTeachersIn,
    ClassCourseOut,
    ClassDetailOut,
    ClassIn,
    ClassOut,
    ClassPatchIn,
    ClassStudentsIn,
    PasswordResetOut,
    ResetPasswordIn,
    StudentChoiceOut,
)
from app.db import get_session
from app.models import Class, ClassStudent, ClassTeacher, Membership, User
from app.school_access import ADMIN, Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}", tags=["school classes"])

ANY_MEMBER = school_actor(ADMIN, "teacher", "coordinator", "student")
MAKERS = school_actor(ADMIN, "teacher")
NAME_TAKEN = "a class with this name already exists in this school"


async def _detail(session: AsyncSession, actor: Actor, acc: rules.ClassAccess) -> ClassDetailOut:
    base = (await rules.class_outs(session, actor, [acc.cls]))[0]
    students = await rules.roster(session, actor, acc) if acc.can_roster else None
    licensed = ([ClassCourseOut(course_id=c, title=t, waiting=n) for c, t, n in await licences.class_courses(session, acc.cls.id)]
                if acc.can_roster else None)
    mine = (await class_groups.my_visible_groups(session, acc.cls.id, actor.user.id)
            if not acc.can_roster and "student" in actor.roles else None)
    return ClassDetailOut(**base.model_dump(), students=students, licensed_for=licensed, my_groups=mine)


async def _members(session: AsyncSession, actor: Actor, ids: list[uuid.UUID], role: str) -> None:
    """Every id must hold ``role`` in the actor's school, or the whole request is refused."""
    wanted = set(ids)
    ok = set((await session.execute(select(Membership.user_id).where(
        Membership.school_id == actor.school.id, Membership.role == role, Membership.user_id.in_(wanted)))).scalars())
    if wanted - ok:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"every chosen person must be a {role} of this school")


@router.get("/classes", response_model=list[ClassOut])
async def list_classes(include_archived: bool = False, teacher_id: uuid.UUID | None = None, actor: Actor = Depends(ANY_MEMBER),
                       session: AsyncSession = Depends(get_session)) -> list[ClassOut]:
    stmt = select(Class).where(Class.school_id == actor.school.id)
    cond = rules.visible_filter(actor)
    if cond is not None:
        stmt = stmt.where(cond)
    if not include_archived:
        stmt = stmt.where(Class.archived_at.is_(None))
    if teacher_id:  # "this teacher's classes" (a coordinator still only sees what the filter above allows)
        stmt = stmt.where(Class.id.in_(select(ClassTeacher.class_id).where(
            ClassTeacher.school_id == actor.school.id, ClassTeacher.teacher_id == teacher_id)))
    rows = list((await session.execute(stmt.order_by(Class.name, Class.id).limit(500))).scalars())
    return await rules.class_outs(session, actor, rows)


@router.post("/classes", response_model=ClassDetailOut, status_code=status.HTTP_201_CREATED)
async def create_class(body: ClassIn, actor: Actor = Depends(MAKERS), session: AsyncSession = Depends(get_session)) -> ClassDetailOut:
    teacher_ids = list(dict.fromkeys(body.teacher_ids)) if actor.is_admin else [actor.user.id]
    if teacher_ids:
        await _members(session, actor, teacher_ids, "teacher")
    cls = Class(school_id=actor.school.id, name=body.name, grade=body.grade, subject=body.subject, created_by=actor.user.id)
    session.add(cls)
    try:
        await session.flush()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, NAME_TAKEN)
    for tid in teacher_ids:
        session.add(ClassTeacher(class_id=cls.id, school_id=actor.school.id, teacher_id=tid, created_by=actor.user.id))
    await session.commit()
    return await _detail(session, actor, await rules.access(session, actor, cls.id))


@router.get("/classes/{class_id}", response_model=ClassDetailOut)
async def get_class(class_id: uuid.UUID, actor: Actor = Depends(ANY_MEMBER), session: AsyncSession = Depends(get_session)) -> ClassDetailOut:
    return await _detail(session, actor, await rules.access(session, actor, class_id))


@router.patch("/classes/{class_id}", response_model=ClassDetailOut)
async def edit_class(class_id: uuid.UUID, body: ClassPatchIn, actor: Actor = Depends(ANY_MEMBER),
                     session: AsyncSession = Depends(get_session)) -> ClassDetailOut:
    acc = await rules.access(session, actor, class_id)
    if not acc.can_edit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only a teacher of this class or a school admin can change it")
    fields = body.model_fields_set
    if body.name is not None:
        acc.cls.name = body.name
    if "grade" in fields:
        acc.cls.grade = " ".join(body.grade.split()) or None if body.grade else None
    if "subject" in fields:
        acc.cls.subject = " ".join(body.subject.split()) or None if body.subject else None
    if body.archived is not None:
        if body.archived and acc.cls.archived_at is None:
            await licences.class_archived(session, actor.user.id, acc.cls.id)  # 5d: its class licences go off
        acc.cls.archived_at = datetime.now(timezone.utc) if body.archived else None
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, NAME_TAKEN)
    return await _detail(session, actor, await rules.access(session, actor, class_id))


@router.put("/classes/{class_id}/teachers", response_model=ClassDetailOut)
async def set_class_teachers(class_id: uuid.UUID, body: AssignTeachersIn, actor: Actor = Depends(school_actor(ADMIN)),
                             session: AsyncSession = Depends(get_session)) -> ClassDetailOut:
    """Replace the teachers of a class (school admin only; a teacher cannot hand a class over or take one)."""
    acc = await rules.access(session, actor, class_id)
    wanted = set(body.teacher_ids)
    if wanted:
        await _members(session, actor, list(wanted), "teacher")
    have = {r.teacher_id: r for r in (await session.execute(select(ClassTeacher).where(ClassTeacher.class_id == class_id))).scalars()}
    for tid, row in have.items():
        if tid not in wanted:
            await session.delete(row)
    for tid in wanted - set(have):
        session.add(ClassTeacher(class_id=class_id, school_id=actor.school.id, teacher_id=tid, created_by=actor.user.id))
    await session.commit()
    return await _detail(session, actor, await rules.access(session, actor, acc.cls.id))


@router.get("/classes/{class_id}/addable-students", response_model=list[StudentChoiceOut])
async def addable_students(class_id: uuid.UUID, q: str = "", actor: Actor = Depends(ANY_MEMBER),
                           session: AsyncSession = Depends(get_session)) -> list[StudentChoiceOut]:
    """Students of this school who are not (yet) active in this class, found by name. Needs two letters and returns at
    most 20, with name and username only (no email), so a teacher cannot page through the school's students."""
    acc = await rules.access(session, actor, class_id)
    if not acc.can_edit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only a teacher of this class or a school admin can add students")
    q = " ".join(q.split()).lower()
    if len(q) < 2:
        return []
    like = "%" + q.replace("\\", "").replace("%", "").replace("_", "\\_") + "%"
    from sqlalchemy import func
    rows = (await session.execute(
        select(User.id, User.display_name, User.username).where(
            User.active.is_(True),
            User.id.in_(select(Membership.user_id).where(Membership.school_id == actor.school.id, Membership.role == "student")),
            User.id.not_in(select(ClassStudent.student_id).where(ClassStudent.class_id == class_id, ClassStudent.status == "active")),
            func.lower(User.display_name).like(like) | func.lower(func.coalesce(User.username, "")).like(like))
        .order_by(User.display_name, User.id).limit(20))).all()
    return [StudentChoiceOut(id=i, display_name=n, username=un) for i, n, un in rows]


@router.post("/classes/{class_id}/students", response_model=ClassDetailOut)
async def add_students(class_id: uuid.UUID, body: ClassStudentsIn, actor: Actor = Depends(ANY_MEMBER),
                       session: AsyncSession = Depends(get_session)) -> ClassDetailOut:
    acc = await rules.access(session, actor, class_id)
    if not acc.can_edit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only a teacher of this class or a school admin can add students")
    if acc.cls.archived_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "this class is archived")
    ids = list(dict.fromkeys(body.student_ids))
    await _members(session, actor, ids, "student")
    have = {r.student_id: r for r in (await session.execute(select(ClassStudent).where(ClassStudent.class_id == class_id))).scalars()}
    now = datetime.now(timezone.utc)
    for sid in ids:
        row = have.get(sid)
        if row is None:
            session.add(ClassStudent(class_id=class_id, school_id=actor.school.id, student_id=sid, status="active",
                                     decided_by=actor.user.id, decided_at=now, added_by=actor.user.id))
        elif row.status != "active":
            row.status, row.decided_by, row.decided_at, row.added_by = "active", actor.user.id, now, actor.user.id
    for sid in ids:  # 5d: a licensed class gives them a licence (or a waiting place)
        await licences.sync_student(session, actor.school.id, sid, actor.user.id)
    await session.commit()
    return await _detail(session, actor, await rules.access(session, actor, class_id))


@router.delete("/classes/{class_id}/students/{student_id}", response_model=ClassDetailOut)
async def remove_student(class_id: uuid.UUID, student_id: uuid.UUID, actor: Actor = Depends(ANY_MEMBER),
                         session: AsyncSession = Depends(get_session)) -> ClassDetailOut:
    """The student leaves the class (the row stays as history with status 'left')."""
    acc = await rules.access(session, actor, class_id)
    if not acc.can_edit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only a teacher of this class or a school admin can remove students")
    row = (await session.execute(select(ClassStudent).where(
        ClassStudent.class_id == class_id, ClassStudent.student_id == student_id, ClassStudent.status == "active"))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "this student is not in this class")
    row.status, row.decided_by, row.decided_at = "left", actor.user.id, datetime.now(timezone.utc)
    await session.flush()
    await class_groups.drop_leavers(session, class_id)  # 7b: leaving the class = leaving its groups
    await licences.sync_student(session, actor.school.id, student_id, actor.user.id)  # 5d: the class licence ends
    await session.commit()
    return await _detail(session, actor, await rules.access(session, actor, class_id))


@router.post("/classes/{class_id}/students/{student_id}/reset-password", response_model=PasswordResetOut)
async def reset_student_password(class_id: uuid.UUID, student_id: uuid.UUID, body: ResetPasswordIn,
                                 actor: Actor = Depends(ANY_MEMBER), session: AsyncSession = Depends(get_session)) -> PasswordResetOut:
    """A temporary password for a student of this class, by the class's teacher, the coordinator of that teacher, or a
    school admin. Recorded in the password history with the actor. Rules: app/classes.py (may_reset_student)."""
    acc = await rules.access(session, actor, class_id)
    if not acc.can_roster:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "you may not reset passwords in this class")
    in_class = (await session.execute(select(ClassStudent.id).where(
        ClassStudent.class_id == class_id, ClassStudent.student_id == student_id, ClassStudent.status == "active"))).first()
    student = await session.get(User, student_id) if in_class else None
    if student is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "this student is not in this class")
    if not await rules.may_reset_student(session, actor, acc, student):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "you may not reset this account")
    kind = "admin_reset" if actor.is_admin else "staff_reset"  # a teacher or coordinator is told apart in the history
    return PasswordResetOut(temporary_password=await people.reset_password(session, actor.user, student, body.new_password, kind))


@router.get("/classes/{class_id}/progress", response_model=ClassProgressOut)
async def class_progress_table(class_id: uuid.UUID, actor: Actor = Depends(ANY_MEMBER),
                               session: AsyncSession = Depends(get_session)) -> ClassProgressOut:
    """6c: the people who see the class's students (school admin, teachers of the class, coordinators of its teacher)."""
    acc = await rules.access(session, actor, class_id)
    if not acc.can_roster:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only the class's teachers, coordinators and school admins see its progress")
    return ClassProgressOut(**await class_progress.table(session, acc.cls))


# --- Groups inside a class (7b) ----------------------------------------------------------------------------------------


def _group_name(v: str) -> str:
    v = " ".join(v.split())
    if not v:
        raise ValueError("a name is needed")
    return v


class GroupMemberOut(BaseModel):
    id: uuid.UUID
    display_name: str


class GroupOut(BaseModel):
    id: uuid.UUID
    name: str
    visible_to_members: bool
    archived: bool
    members: list[GroupMemberOut]
    can_edit: bool


class GroupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    student_ids: list[uuid.UUID] = Field(default=[], max_length=500)
    visible_to_members: bool = False

    @field_validator("name")
    @classmethod
    def _n(cls, v: str) -> str:
        return _group_name(v)


class GroupPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    student_ids: list[uuid.UUID] | None = Field(default=None, max_length=500)
    visible_to_members: bool | None = None
    archived: bool | None = None

    @field_validator("name")
    @classmethod
    def _n(cls, v: str | None) -> str | None:
        return v if v is None else _group_name(v)


class SplitIn(BaseModel):
    count: int = Field(ge=2, le=class_groups.MAX_SPLIT)
    prefix: str = Field(default="Group", min_length=1, max_length=60)

    @field_validator("prefix")
    @classmethod
    def _p(cls, v: str) -> str:
        return _group_name(v)


class CopyGroupsIn(BaseModel):
    from_class_id: uuid.UUID


async def _groups(session: AsyncSession, actor: Actor, class_id: uuid.UUID, include_archived: bool = False) -> list[GroupOut]:
    return [GroupOut(**g) for g in await class_groups.list_groups(session, actor, class_id, include_archived)]


@router.get("/classes/{class_id}/groups", response_model=list[GroupOut])
async def list_groups(class_id: uuid.UUID, include_archived: bool = False, actor: Actor = Depends(ANY_MEMBER),
                      session: AsyncSession = Depends(get_session)) -> list[GroupOut]:
    """The class's teachers, coordinators of its teacher and school admins (never a student: groups are not shown to
    students, except the names of their own visible groups on the class page)."""
    return await _groups(session, actor, class_id, include_archived)


@router.post("/classes/{class_id}/groups", response_model=list[GroupOut], status_code=status.HTTP_201_CREATED)
async def create_group(class_id: uuid.UUID, body: GroupIn, include_archived: bool = False, actor: Actor = Depends(ANY_MEMBER),
                       session: AsyncSession = Depends(get_session)) -> list[GroupOut]:
    await class_groups.create(session, actor, class_id, body.name, body.student_ids, body.visible_to_members)
    await session.commit()
    return await _groups(session, actor, class_id, include_archived)


@router.patch("/classes/{class_id}/groups/{group_id}", response_model=list[GroupOut])
async def change_group(class_id: uuid.UUID, group_id: uuid.UUID, body: GroupPatch, include_archived: bool = False,
                       actor: Actor = Depends(ANY_MEMBER), session: AsyncSession = Depends(get_session)) -> list[GroupOut]:
    changes = {k: v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    await class_groups.update(session, actor, class_id, group_id, changes)
    await session.commit()
    return await _groups(session, actor, class_id, include_archived)


@router.post("/classes/{class_id}/groups/split", response_model=list[GroupOut], status_code=status.HTTP_201_CREATED)
async def split_groups(class_id: uuid.UUID, body: SplitIn, include_archived: bool = False, actor: Actor = Depends(ANY_MEMBER),
                       session: AsyncSession = Depends(get_session)) -> list[GroupOut]:
    await class_groups.split(session, actor, class_id, body.count, body.prefix)
    await session.commit()
    return await _groups(session, actor, class_id, include_archived)


@router.post("/classes/{class_id}/groups/copy", response_model=list[GroupOut], status_code=status.HTTP_201_CREATED)
async def copy_groups(class_id: uuid.UUID, body: CopyGroupsIn, include_archived: bool = False, actor: Actor = Depends(ANY_MEMBER),
                      session: AsyncSession = Depends(get_session)) -> list[GroupOut]:
    await class_groups.copy_from(session, actor, class_id, body.from_class_id)
    await session.commit()
    return await _groups(session, actor, class_id, include_archived)
