"""Owner-only, platform-wide views of people (the "All people" screen), plus what a parent sees. Source: learnstick
e820849e backend/app/api/admin.py (the user reset-password / password-history parts only), adapted.

Group 3: creating people, roles and parent links now live in the school routes (app/api/school_people.py), where a school
admin or coordinator is limited to their school. The owner uses those too, in any school. What stays here is what only
the owner can do across schools: see everybody, give a person a role in ANY school, reset or turn off any account."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import people
from app.api.schemas import (
    ChildOut,
    MembershipOut,
    OwnerRoleIn,
    PasswordEventOut,
    PasswordResetOut,
    ResetPasswordIn,
    UserOut,
    UserPatchIn,
)
from app.api.security import require_owner, require_parent
from app.db import get_session
from app.models import Membership, ParentLink, PasswordEvent, School, User
from app.school_access import ADMIN, Actor

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_owner)])
parent_router = APIRouter(prefix="/api/parent", tags=["parent"])


async def _person(session: AsyncSession, user_id: uuid.UUID) -> User:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "user not found")
    if user.role == "owner":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "the owner account cannot be changed here")
    return user


@router.get("/users", response_model=list[UserOut])
async def list_users(role: str | None = None, q: str | None = None,
                     session: AsyncSession = Depends(get_session)) -> list[UserOut]:
    """Everybody on the platform, with every membership (the owner's All people screen)."""
    stmt = select(User).order_by(User.display_name, User.id).limit(500)
    if role == "owner":
        stmt = stmt.where(User.role == "owner")
    elif role == "none":  # people with no role anywhere
        stmt = stmt.where(User.role != "owner", User.id.notin_(select(Membership.user_id)))
    elif role:
        stmt = stmt.where(User.id.in_(select(Membership.user_id).where(Membership.role == role)))
    if q:
        like = "%" + q.strip().lower().replace("%", "").replace("_", "\\_") + "%"
        stmt = stmt.where(func.lower(User.display_name).like(like) | func.lower(func.coalesce(User.email, "")).like(like)
                          | func.lower(func.coalesce(User.username, "")).like(like))
    outs = await people.user_outs(session, list((await session.execute(stmt)).scalars()))
    for out in outs:
        out.can_manage = out.role != "owner"  # the owner may manage every account except the owner account (see _person)
    return outs


@router.patch("/users/{user_id}", response_model=UserOut)
async def patch_user(user_id: uuid.UUID, body: UserPatchIn, session: AsyncSession = Depends(get_session)) -> UserOut:
    user = await _person(session, user_id)
    if body.first_name is not None:
        user.first_name = body.first_name.strip()
    if body.last_name is not None:
        user.last_name = body.last_name.strip() or None
    if body.first_name is not None or body.last_name is not None:
        user.display_name = " ".join(x for x in (user.first_name, user.last_name) if x)
    if body.active is not None:
        await people.set_active(session, user, body.active)
    await session.commit()
    out = await people.user_out(session, user)
    out.can_manage = True
    return out


@router.post("/users/{user_id}/reset-password", response_model=PasswordResetOut)
async def reset_password(user_id: uuid.UUID, body: ResetPasswordIn, owner: User = Depends(require_owner),
                         session: AsyncSession = Depends(get_session)) -> PasswordResetOut:
    """Replace the person's password with a TEMPORARY one (shown once). Their sessions end now."""
    user = await _person(session, user_id)
    return PasswordResetOut(temporary_password=await people.reset_password(session, owner, user, body.new_password))


@router.get("/users/{user_id}/password-history", response_model=list[PasswordEventOut])
async def password_history_of(user_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> list[PasswordEventOut]:
    """Date, kind and who: never the password."""
    await _person(session, user_id)
    rows = (await session.execute(select(PasswordEvent).where(PasswordEvent.user_id == user_id)
                                  .order_by(PasswordEvent.created_at.desc(), PasswordEvent.id))).scalars()
    return [PasswordEventOut(kind=r.kind, actor_id=r.actor_id, created_at=r.created_at.isoformat()) for r in rows]


@router.post("/users/{user_id}/memberships", response_model=list[MembershipOut], status_code=status.HTTP_201_CREATED)
async def owner_add_role(user_id: uuid.UUID, body: OwnerRoleIn, owner: User = Depends(require_owner),
                         session: AsyncSession = Depends(get_session)) -> list[MembershipOut]:
    """The owner gives a person a role in ANY school (including a person who is in no school yet)."""
    user = await _person(session, user_id)
    school = await session.get(School, body.school_id)
    if school is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "school not found")
    await people.add_role(session, Actor(owner, school, {ADMIN}), user, body.role)
    return (await people.user_out(session, user)).memberships


@router.get("/users/{user_id}/class-places")
async def owner_class_places(user_id: uuid.UUID, school_id: uuid.UUID, session: AsyncSession = Depends(get_session)) -> dict[str, int]:
    """Class places (any status) of a person in one school: the warning before removing their Student role."""
    user = await _person(session, user_id)
    return {"count": await people.class_place_count(session, user.id, school_id)}


@router.delete("/users/{user_id}/memberships/{membership_id}", response_model=list[MembershipOut])
async def owner_remove_role(user_id: uuid.UUID, membership_id: uuid.UUID, owner: User = Depends(require_owner),
                            session: AsyncSession = Depends(get_session)) -> list[MembershipOut]:
    user = await _person(session, user_id)
    m = await session.get(Membership, membership_id)
    if m is None or m.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "role not found")
    school = await session.get(School, m.school_id)
    await people.remove_role(session, Actor(owner, school, {ADMIN}), user, membership_id)
    return (await people.user_out(session, user)).memberships


@parent_router.get("/children", response_model=list[ChildOut])
async def my_children(parent: User = Depends(require_parent),
                      session: AsyncSession = Depends(get_session)) -> list[ChildOut]:
    """A parent sees ONLY their own linked children (name only, for now)."""
    rows = (await session.execute(select(User.id, User.display_name).join(ParentLink, ParentLink.child_id == User.id)
                                  .where(ParentLink.parent_id == parent.id).order_by(User.display_name))).all()
    return [ChildOut(id=i, display_name=n) for i, n in rows]

