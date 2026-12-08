"""Join codes (group 4b): making them, redeeming them, and recording decisions.

Rules (owner 2026-12-07, changed 2026-12-08): the code decides the school. It works only for a signed-in person who holds the
Student role in the class's school, whichever school the screen has selected.
Redeeming makes a 'pending' place; a teacher of the class or a school admin approves or refuses. Every bad code (unknown,
expired, revoked, used up, archived class, wrong school, not a student, previously refused) gives the SAME answer, so a
code's existence is never revealed. The code itself is never logged; the throttle counts failed tries per account and
per IP in its own buckets ("join:account", "join:ip")."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import auth_throttle
from app.models import Class, ClassCode, ClassStudent, JoinEvent, Membership, School

# No 0/O, 1/I/L: a code read from a board or a phone is not misread.
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 8
NOT_VALID = "this code is not valid"


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def normalise(raw: str) -> str:
    """What a student typed -> the stored form: capitals, no spaces or dashes."""
    return "".join(ch for ch in raw.upper() if ch not in " -\t\r\n")


def state_of(c: ClassCode, now: datetime) -> str:
    if c.status == "revoked":
        return "revoked"
    if c.expires_at <= now:
        return "expired"
    if c.max_uses is not None and c.uses >= c.max_uses:
        return "used_up"
    return "active"


def event(session: AsyncSession, cls: Class, student_id: uuid.UUID, action: str, actor_id: uuid.UUID | None,
          code_id: uuid.UUID | None = None) -> None:
    session.add(JoinEvent(class_id=cls.id, school_id=cls.school_id, student_id=student_id, code_id=code_id,
                          action=action, actor_id=actor_id))


async def create_code(session: AsyncSession, cls: Class, creator_id: uuid.UUID, days: int, max_uses: int | None) -> ClassCode:
    for _ in range(5):  # a clash on the unique code is astronomically unlikely; retry anyway
        code = ClassCode(class_id=cls.id, school_id=cls.school_id, code=new_code(), max_uses=max_uses,
                         expires_at=datetime.now(timezone.utc) + timedelta(days=days), created_by=creator_id)
        session.add(code)
        try:
            await session.commit()
            return code
        except IntegrityError:
            await session.rollback()
    raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "could not make a code, try again")


async def redeem(session: AsyncSession, *, student_id: uuid.UUID, raw: str, ip: str) -> tuple[str, str]:
    """Returns ("waiting" | "already_in", class name) or raises 404 NOT_VALID / 429. Failed tries count against the
    throttle; a good one gives its slot back."""
    try:
        slot = await auth_throttle.reserve(email=str(student_id), ip=ip, scope="join")
    except auth_throttle.Throttled as exc:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "too many attempts; please wait and try again",
                            headers={"Retry-After": str(exc.retry_after)})
    code_text = normalise(raw)
    now = datetime.now(timezone.utc)
    code = None
    if len(code_text) == CODE_LENGTH:
        # The row is locked until commit, so two requests redeeming the last use cannot both win.
        code = (await session.execute(select(ClassCode).where(ClassCode.code == code_text).with_for_update())).scalar_one_or_none()
    cls = await session.get(Class, code.class_id) if code is not None else None
    # The CODE decides the school: the request is made there if the student holds the Student role in it (and the school is
    # on); otherwise it is "not valid", whatever school the screen has selected.
    school = await session.get(School, cls.school_id) if cls is not None else None
    is_student = school is not None and school.active and (await session.execute(select(Membership.id).where(
        Membership.user_id == student_id, Membership.school_id == school.id, Membership.role == "student"))).first() is not None
    if code is None or cls is None or not is_student or cls.archived_at is not None:
        await session.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_VALID)
    row = (await session.execute(select(ClassStudent).where(
        ClassStudent.class_id == cls.id, ClassStudent.student_id == student_id).with_for_update())).scalar_one_or_none()
    if row is not None and row.status in ("active", "pending"):
        # Their own place in this class: say so, whatever the code's state now (a student who used the last use and
        # presses the button again is not told "not valid"). No second row, no second use.
        # "already_in" / "already_asked": nothing new is sent, and the message says so
        result, name = ("already_in" if row.status == "active" else "already_asked"), cls.name  # read before the rollback expires them
        await session.rollback()
        await auth_throttle.release(slot)
        return result, name
    # One use per student per code: a student who already used THIS code (asked, withdrew, asks again) is not counted again,
    # and is not turned away because the others have since used it up. The history (join_events) is the record.
    counted = (await session.execute(select(JoinEvent.id).where(
        JoinEvent.code_id == code.id, JoinEvent.student_id == student_id, JoinEvent.action == "requested").limit(1))).first() is not None
    state = state_of(code, now)
    if (state != "active" and not (state == "used_up" and counted)) or (row is not None and row.status == "refused"):
        # expired, revoked, used up (for someone new), or a refusal that stands (the teacher can still add the student by hand)
        await session.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_VALID)
    if row is None:
        session.add(ClassStudent(class_id=cls.id, school_id=cls.school_id, student_id=student_id, status="pending", requested_at=now))
    else:  # 'left' (withdrew or was removed): ask again
        row.status, row.requested_at, row.decided_by, row.decided_at, row.added_by = "pending", now, None, None, None
    name = cls.name
    if not counted:
        code.uses += 1
    event(session, cls, student_id, "requested", student_id, code.id)
    try:
        await session.commit()
    except IntegrityError:  # not a student of this school (the database says so), or a parallel request won
        await session.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, NOT_VALID)
    await auth_throttle.release(slot)
    return "waiting", name
