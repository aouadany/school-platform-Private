"""Join codes, join requests and approval (group 4b). Every route depends on ``school_actor`` (the single door).

- A teacher of the class or a school admin makes and revokes codes, sees the class's requests, approves or refuses.
- The coordinator has no part in this (read-only on classes).
- The student's side is NOT school-scoped (``student_router``, under /api): the CODE decides the school, so a student with
  two schools can use a code of either, whatever school the header shows. Every bad code gets the same answer
  (see app/join_codes.py)."""

import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import classes as rules
from app import join_codes, licences
from app.api.request_meta import client_ip
from app.api.schemas import CodeCreateIn, CodeOut, JoinIn, JoinOut, JoinRequestOut, MyJoinOut
from app.api.security import get_current_user
from app.db import get_session
from app.models import Class, ClassCode, ClassStudent, School, User
from app.school_access import ADMIN, Actor, school_actor

router = APIRouter(prefix="/api/schools/{school_id}", tags=["join codes"])
student_router = APIRouter(prefix="/api", tags=["join a class"])

ANY_MEMBER = school_actor(ADMIN, "teacher", "coordinator", "student")


def _code_out(c: ClassCode, now: datetime) -> CodeOut:
    return CodeOut(id=c.id, code=c.code, expires_at=c.expires_at.isoformat(), max_uses=c.max_uses, uses=c.uses,
                   state=join_codes.state_of(c, now))


async def _editable(session: AsyncSession, actor: Actor, class_id: uuid.UUID) -> rules.ClassAccess:
    acc = await rules.access(session, actor, class_id)
    if not acc.can_edit:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only a teacher of this class or a school admin can do this")
    return acc


# --- the teacher's side -------------------------------------------------------------------------------------------

@router.get("/classes/{class_id}/codes", response_model=list[CodeOut])
async def list_codes(class_id: uuid.UUID, actor: Actor = Depends(ANY_MEMBER), session: AsyncSession = Depends(get_session)) -> list[CodeOut]:
    acc = await _editable(session, actor, class_id)
    now = datetime.now(timezone.utc)
    rows = (await session.execute(select(ClassCode).where(ClassCode.class_id == acc.cls.id)
                                  .order_by(ClassCode.created_at.desc(), ClassCode.id).limit(50))).scalars()
    return [_code_out(c, now) for c in rows]


@router.post("/classes/{class_id}/codes", response_model=CodeOut, status_code=status.HTTP_201_CREATED)
async def make_code(class_id: uuid.UUID, body: CodeCreateIn, actor: Actor = Depends(ANY_MEMBER),
                    session: AsyncSession = Depends(get_session)) -> CodeOut:
    acc = await _editable(session, actor, class_id)
    if acc.cls.archived_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "this class is archived")
    code = await join_codes.create_code(session, acc.cls, actor.user.id, body.expires_in_days, body.max_uses)
    return _code_out(code, datetime.now(timezone.utc))


@router.delete("/classes/{class_id}/codes/{code_id}", response_model=CodeOut)
async def revoke_code(class_id: uuid.UUID, code_id: uuid.UUID, actor: Actor = Depends(ANY_MEMBER),
                      session: AsyncSession = Depends(get_session)) -> CodeOut:
    acc = await _editable(session, actor, class_id)
    code = (await session.execute(select(ClassCode).where(ClassCode.id == code_id, ClassCode.class_id == acc.cls.id))).scalar_one_or_none()
    if code is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "code not found")
    code.status = "revoked"
    await session.commit()
    return _code_out(code, datetime.now(timezone.utc))


@router.get("/classes/{class_id}/requests", response_model=list[JoinRequestOut])
async def list_requests(class_id: uuid.UUID, actor: Actor = Depends(ANY_MEMBER),
                        session: AsyncSession = Depends(get_session)) -> list[JoinRequestOut]:
    acc = await _editable(session, actor, class_id)
    rows = (await session.execute(
        select(User, ClassStudent.requested_at).join(ClassStudent, ClassStudent.student_id == User.id)
        .where(ClassStudent.class_id == acc.cls.id, ClassStudent.status == "pending")
        .order_by(ClassStudent.requested_at, User.display_name, User.id))).all()
    return [JoinRequestOut(student_id=u.id, display_name=u.display_name, username=u.username, class_id=acc.cls.id,
                           class_name=acc.cls.name, requested_at=at.isoformat() if at else None) for u, at in rows]


async def _decide(session: AsyncSession, actor: Actor, class_id: uuid.UUID, student_id: uuid.UUID, approve: bool) -> None:
    acc = await _editable(session, actor, class_id)
    if approve and acc.cls.archived_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "this class is archived")
    row = (await session.execute(select(ClassStudent).where(
        ClassStudent.class_id == acc.cls.id, ClassStudent.student_id == student_id, ClassStudent.status == "pending")
        .with_for_update())).scalar_one_or_none()
    if row is None:  # also: someone else decided a moment ago
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no waiting request from this student")
    row.status, row.decided_by, row.decided_at = ("active" if approve else "refused"), actor.user.id, datetime.now(timezone.utc)
    join_codes.event(session, acc.cls, student_id, "approved" if approve else "refused", actor.user.id)
    if approve:  # 5d: a licensed class gives a licence (or a waiting place)
        await licences.sync_student(session, acc.cls.school_id, student_id, actor.user.id)
    await session.commit()


@router.post("/classes/{class_id}/requests/{student_id}/approve", response_model=JoinOut)
async def approve(class_id: uuid.UUID, student_id: uuid.UUID, actor: Actor = Depends(ANY_MEMBER),
                  session: AsyncSession = Depends(get_session)) -> JoinOut:
    await _decide(session, actor, class_id, student_id, True)
    cls = await session.get(Class, class_id)
    return JoinOut(result="already_in", class_name=cls.name if cls else "")


@router.post("/classes/{class_id}/requests/{student_id}/refuse", response_model=JoinOut)
async def refuse(class_id: uuid.UUID, student_id: uuid.UUID, actor: Actor = Depends(ANY_MEMBER),
                 session: AsyncSession = Depends(get_session)) -> JoinOut:
    await _decide(session, actor, class_id, student_id, False)
    cls = await session.get(Class, class_id)
    return JoinOut(result="waiting", class_name=cls.name if cls else "")


# --- the student's side -------------------------------------------------------------------------------------------

@student_router.post("/join", response_model=JoinOut)
async def join(body: JoinIn, request: Request, user: User = Depends(get_current_user),
               session: AsyncSession = Depends(get_session)) -> JoinOut:
    """Redeem a code. The code decides the school (the student must hold the Student role there). Never logs the code.
    Anyone else, the owner included, gets the same answer as a bad code."""
    if user.role == "owner":
        raise HTTPException(status.HTTP_404_NOT_FOUND, join_codes.NOT_VALID)
    result, name = await join_codes.redeem(session, student_id=user.id, raw=body.code, ip=client_ip(request))
    return JoinOut(result=result, class_name=name)


async def _mine(session: AsyncSession, user: User) -> list[MyJoinOut]:
    """The person's own requests, in every school where they are a student: waiting, refused, approved, or added by the teacher (their place in
    the class came from a request). Archived classes and places that were left are not listed."""
    rows = (await session.execute(
        select(ClassStudent, Class, School.name).join(Class, Class.id == ClassStudent.class_id)
        .join(School, School.id == ClassStudent.school_id)
        .where(ClassStudent.student_id == user.id, ClassStudent.requested_at.is_not(None), Class.archived_at.is_(None),
               ClassStudent.status.in_(("pending", "refused", "active")))
        .order_by(ClassStudent.requested_at.desc(), Class.name).limit(50))).all()
    def label(cs: ClassStudent) -> str:
        if cs.status == "active":  # approved from the request, or put in by hand (a refusal later undone, or a waiting one skipped)
            return "added" if cs.added_by is not None else "approved"
        return "waiting" if cs.status == "pending" else "refused"
    return [MyJoinOut(class_id=c.id, class_name=c.name, school_id=cs.school_id, school_name=sn, status=label(cs),
                      requested_at=cs.requested_at.isoformat() if cs.requested_at else None) for cs, c, sn in rows]


@student_router.get("/join-requests", response_model=list[MyJoinOut])
async def my_requests(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> list[MyJoinOut]:
    return await _mine(session, user)


@student_router.delete("/join-requests/{class_id}", response_model=list[MyJoinOut])
async def withdraw(class_id: uuid.UUID, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)) -> list[MyJoinOut]:
    row = (await session.execute(select(ClassStudent).where(
        ClassStudent.class_id == class_id, ClassStudent.student_id == user.id, ClassStudent.status == "pending")
        .with_for_update())).scalar_one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no waiting request")
    cls = await session.get(Class, class_id)
    row.status, row.decided_by, row.decided_at = "left", user.id, datetime.now(timezone.utc)
    join_codes.event(session, cls, user.id, "withdrawn", user.id)
    await session.commit()
    return await _mine(session, user)
