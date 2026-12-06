"""Account management by the owner, and the parent-child link. Source: learnstick e820849e backend/app/api/admin.py (the
user create / reset-password / password-history parts only), adapted.

OWNER ONLY for now: there are no schools yet, so a school admin could not be limited to their own school. Group 3
(schools) widens this to school admins, scoped to their school, and adds the tests that prove the limit."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import accounts, password_history, roles, sessions, usernames
from app.api.schemas import (
    ChildOut,
    ParentLinkIn,
    PasswordEventOut,
    PasswordResetOut,
    ResetPasswordIn,
    UserCreatedOut,
    UserCreateIn,
    UserOut,
    UserPatchIn,
)
from app.api.security import generate_temp_password, hash_password, require_owner, require_parent, temp_password_fields
from app.db import get_session
from app.models import Membership, ParentLink, PasswordEvent, SCHOOL_ROLES, User
from datetime import datetime, timezone

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_owner)])
parent_router = APIRouter(prefix="/api/parent", tags=["parent"])


def _out(u: User, school_roles: list[str] | None = None, parent: bool = False) -> UserOut:
    return UserOut(id=u.id, email=u.email, username=u.username, role=u.role, school_roles=school_roles or [],
                   is_parent=parent, display_name=u.display_name,
                   first_name=u.first_name, last_name=u.last_name, active=u.active,
                   must_change_password=u.must_change_password)


async def _out_one(session: AsyncSession, u: User) -> UserOut:
    school_roles, parent = (await roles.summaries(session, [u.id]))[u.id]
    return _out(u, school_roles, parent)


async def _get_user(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    return user


@router.post("/users", response_model=UserCreatedOut, status_code=status.HTTP_201_CREATED)
async def create_user(body: UserCreateIn, owner: User = Depends(require_owner),
                      session: AsyncSession = Depends(get_session)) -> UserCreatedOut:
    first, last = body.first_name.strip(), body.last_name.strip()
    username = email = None
    if body.email:
        email = await accounts.require_free_email(session, body.email)
    else:
        # Only a student may be created without an email: they sign in with a generated username.
        if body.role != "student":
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "an email is required for this role")
        username = await usernames.new_username(session, first, last)
    user, temp = accounts.new_account(
        email=email, role="user", display_name=" ".join(x for x in (first, last) if x),
        first_name=first, last_name=last or None, username=username, created_by=owner.id)
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:  # a concurrent request took the same email/username
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, accounts.EMAIL_TAKEN)
    if body.role in SCHOOL_ROLES:  # "pending" membership: no school yet (group 3 adds schools)
        session.add(Membership(user_id=user.id, school_id=None, role=body.role, created_by=owner.id))
    password_history.record(session, user_id=user.id, actor_id=owner.id, kind="account_created")
    await session.commit()
    return UserCreatedOut(**(await _out_one(session, user)).model_dump(), temporary_password=temp)


@router.get("/users", response_model=list[UserOut])
async def list_users(role: str | None = None, q: str | None = None,
                     session: AsyncSession = Depends(get_session)) -> list[UserOut]:
    stmt = select(User).order_by(User.display_name, User.id).limit(500)
    if role == "parent":
        stmt = stmt.where(User.id.in_(select(ParentLink.parent_id)))
    elif role == "owner":
        stmt = stmt.where(User.role == "owner")
    elif role:  # a school role
        stmt = stmt.where(User.id.in_(select(Membership.user_id).where(Membership.role == role)))
    if q:
        like = "%" + q.strip().lower().replace("%", "").replace("_", "\\_") + "%"
        stmt = stmt.where(func.lower(User.display_name).like(like) | func.lower(func.coalesce(User.email, "")).like(like)
                          | func.lower(func.coalesce(User.username, "")).like(like))
    users = list((await session.execute(stmt)).scalars())
    info = await roles.summaries(session, [u.id for u in users])
    return [_out(u, *info[u.id]) for u in users]


@router.patch("/users/{user_id}", response_model=UserOut)
async def patch_user(user_id: uuid.UUID, body: UserPatchIn, owner: User = Depends(require_owner),
                     session: AsyncSession = Depends(get_session)) -> UserOut:
    user = await _get_user(session, user_id)
    if user.role == "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "the owner account cannot be changed here")
    if body.first_name is not None:
        user.first_name = body.first_name.strip()
    if body.last_name is not None:
        user.last_name = body.last_name.strip() or None
    if body.first_name is not None or body.last_name is not None:
        user.display_name = " ".join(x for x in (user.first_name, user.last_name) if x)
    if body.active is not None and body.active != user.active:
        user.active = body.active
        if not body.active:  # a deactivated account is signed out everywhere at once
            await sessions.revoke_all_for_user(session, user_id=user.id, now=datetime.now(timezone.utc))
    await session.commit()
    return await _out_one(session, user)


@router.post("/users/{user_id}/reset-password", response_model=PasswordResetOut)
async def reset_password(user_id: uuid.UUID, body: ResetPasswordIn, owner: User = Depends(require_owner),
                         session: AsyncSession = Depends(get_session)) -> PasswordResetOut:
    """Replace the person's password with a TEMPORARY one (shown once). Their sessions end now."""
    user = await _get_user(session, user_id)
    if user.role == "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "the owner account cannot be reset here")
    temp = body.new_password or generate_temp_password()
    user.password_hash = hash_password(temp)
    for k, v in temp_password_fields().items():
        setattr(user, k, v)
    password_history.record(session, user_id=user.id, actor_id=owner.id, kind="admin_reset")
    await sessions.revoke_all_for_user(session, user_id=user.id, now=datetime.now(timezone.utc))
    await session.commit()
    return PasswordResetOut(temporary_password=temp)


@router.get("/users/{user_id}/password-history", response_model=list[PasswordEventOut])
async def password_history_of(user_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> list[PasswordEventOut]:
    """Date, kind and who: never the password."""
    await _get_user(session, user_id)
    rows = (await session.execute(select(PasswordEvent).where(PasswordEvent.user_id == user_id)
                                  .order_by(PasswordEvent.created_at.desc(), PasswordEvent.id))).scalars()
    return [PasswordEventOut(kind=r.kind, actor_id=r.actor_id, created_at=r.created_at.isoformat()) for r in rows]


@router.post("/parent-links", status_code=status.HTTP_201_CREATED)
async def create_parent_link(body: ParentLinkIn, owner: User = Depends(require_owner),
                             session: AsyncSession = Depends(get_session)) -> dict[str, bool]:
    parent, child = await _get_user(session, body.parent_id), await _get_user(session, body.child_id)
    # Any account except the owner may be given a child (that is what makes them a parent); the child must be a student.
    if parent.role == "owner" or "student" not in await roles.school_roles(session, child.id):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "a link joins a parent account to a student account")
    session.add(ParentLink(parent_id=parent.id, child_id=child.id, created_by=owner.id))
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "this parent is already linked to this student")
    return {"ok": True}


@router.get("/parent-links", response_model=list[ChildOut])
async def list_parent_links(parent_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> list[ChildOut]:
    """The children linked to one parent (for the owner's Users page)."""
    await _get_user(session, parent_id)
    rows = (await session.execute(select(User.id, User.display_name).join(ParentLink, ParentLink.child_id == User.id)
                                  .where(ParentLink.parent_id == parent_id).order_by(User.display_name, User.id))).all()
    return [ChildOut(id=i, display_name=n) for i, n in rows]


@router.delete("/parent-links", status_code=status.HTTP_200_OK)
async def delete_parent_link(body: ParentLinkIn, session: AsyncSession = Depends(get_session)) -> dict[str, bool]:
    link = (await session.execute(select(ParentLink).where(
        ParentLink.parent_id == body.parent_id, ParentLink.child_id == body.child_id))).scalar_one_or_none()
    if link is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such link")
    await session.delete(link)
    await session.commit()
    return {"ok": True}


@parent_router.get("/children", response_model=list[ChildOut])
async def my_children(parent: User = Depends(require_parent),
                      session: AsyncSession = Depends(get_session)) -> list[ChildOut]:
    """A parent sees ONLY their own linked children (name only, for now)."""
    rows = (await session.execute(select(User.id, User.display_name).join(ParentLink, ParentLink.child_id == User.id)
                                  .where(ParentLink.parent_id == parent.id).order_by(User.display_name))).all()
    return [ChildOut(id=i, display_name=n) for i, n in rows]
