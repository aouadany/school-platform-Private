"""Doing things to people inside a school: create, roles, turn off, password. The routes in app/api/school_people.py and
app/api/admin.py call these, so the rules live in ONE place (group 3)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app import accounts, password_history, sessions, usernames
from app.api.schemas import ChildOut, MembershipOut, UserCreateIn, UserOut
from app.api.security import generate_temp_password, hash_password, temp_password_fields
from app.models import Membership, MembershipEvent, ParentLink, School, User
from app.school_access import ADMIN, Actor

# What each kind of school staff may create (the owner and school admins: every role; coordinators: no admins/coordinators).
CREATABLE_BY = {
    ADMIN: ("school_admin", "coordinator", "teacher", "student", "parent"),
    "coordinator": ("teacher", "student", "parent"),
}


def creatable_roles(actor: Actor) -> tuple[str, ...]:
    return CREATABLE_BY[ADMIN] if actor.is_admin else CREATABLE_BY["coordinator"]


async def user_outs(session: AsyncSession, users: list[User], school_id: uuid.UUID | None = None) -> list[UserOut]:
    """People as the API shows them. In ONE school's view only that school's roles are shown; the owner's all-people
    view (school_id None) shows every membership."""
    ids = [u.id for u in users]
    by_user: dict[uuid.UUID, list[MembershipOut]] = {i: [] for i in ids}
    parents: set[uuid.UUID] = set()
    kids: dict[uuid.UUID, list[ChildOut]] = {i: [] for i in ids}
    dads: dict[uuid.UUID, list[ChildOut]] = {i: [] for i in ids}
    if ids:
        stmt = (select(Membership.id, Membership.user_id, Membership.school_id, School.name, Membership.role)
                .join(School, School.id == Membership.school_id).where(Membership.user_id.in_(ids))
                .order_by(School.name, Membership.role))
        if school_id:
            stmt = stmt.where(Membership.school_id == school_id)
        for mid, uid, sid, sname, role in await session.execute(stmt):
            by_user[uid].append(MembershipOut(id=mid, school_id=sid, school_name=sname, role=role))
        # Parent links of these people, with names. In one school's view only that school's students count as children.
        pu, cu = aliased(User), aliased(User)
        lstmt = (select(ParentLink.parent_id, ParentLink.child_id, pu.display_name, cu.display_name)
                 .join(pu, pu.id == ParentLink.parent_id).join(cu, cu.id == ParentLink.child_id)
                 .where(ParentLink.parent_id.in_(ids) | ParentLink.child_id.in_(ids))
                 .order_by(cu.display_name, pu.display_name))
        if school_id:
            lstmt = lstmt.where(ParentLink.child_id.in_(select(Membership.user_id).where(
                Membership.school_id == school_id, Membership.role == "student")))
        for parent_id, child_id, parent_name, child_name in await session.execute(lstmt):
            if parent_id in kids:
                kids[parent_id].append(ChildOut(id=child_id, display_name=child_name))
                parents.add(parent_id)
            if child_id in dads:
                dads[child_id].append(ChildOut(id=parent_id, display_name=parent_name))
    return [UserOut(id=u.id, email=u.email, username=u.username, role=u.role,
                    school_roles=sorted({m.role for m in by_user[u.id]}), memberships=by_user[u.id],
                    is_parent=u.id in parents, parent_account=u.parent_account, children=kids[u.id], parents=dads[u.id],
                    display_name=u.display_name, first_name=u.first_name,
                    last_name=u.last_name, active=u.active, must_change_password=u.must_change_password)
            for u in users]


async def user_out(session: AsyncSession, user: User, school_id: uuid.UUID | None = None) -> UserOut:
    return (await user_outs(session, [user], school_id))[0]


def _record(session: AsyncSession, *, actor_id, user_id, school_id, role: str, action: str) -> None:
    session.add(MembershipEvent(actor_id=actor_id, user_id=user_id, school_id=school_id, role=role, action=action))


async def create_person(session: AsyncSession, actor: Actor, body: UserCreateIn) -> tuple[User, str]:
    """A new account in the actor's school with a TEMPORARY password (shown once by the caller)."""
    if body.role not in creatable_roles(actor):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "you may not create this kind of person")
    first, last = body.first_name.strip(), body.last_name.strip()
    username = email = None
    if body.email:
        email = await accounts.require_free_email(session, body.email)
    else:
        if body.role != "student":  # only a student may have no email: they sign in with a generated username
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "an email is required for this role")
        username = await usernames.new_username(session, first, last)
    user, temp = accounts.new_account(
        email=email, role="user", display_name=" ".join(x for x in (first, last) if x), first_name=first,
        last_name=last or None, username=username, created_by=actor.user.id, home_school_id=actor.school.id,
        parent_account=body.role == "parent")
    session.add(user)
    try:
        await session.flush()
    except IntegrityError:  # a concurrent request took the same email/username
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, accounts.EMAIL_TAKEN)
    if body.role != "parent":  # a parent has no membership: they become one when a child is linked
        session.add(Membership(user_id=user.id, school_id=actor.school.id, role=body.role, created_by=actor.user.id))
        _record(session, actor_id=actor.user.id, user_id=user.id, school_id=actor.school.id, role=body.role, action="added")
    password_history.record(session, user_id=user.id, actor_id=actor.user.id, kind="account_created")
    await session.commit()
    return user, temp


async def _other_active_admins(session: AsyncSession, school_id: uuid.UUID, excluding: uuid.UUID) -> int:
    return (await session.execute(
        select(func.count()).select_from(Membership).join(User, User.id == Membership.user_id)
        .where(Membership.school_id == school_id, Membership.role == ADMIN, User.active.is_(True),
               Membership.user_id != excluding))).scalar_one()


LAST_ADMIN = "a school must keep at least one active school admin"


async def add_role(session: AsyncSession, actor: Actor, person: User, role: str) -> None:
    if not actor.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only a school admin can change roles")
    session.add(Membership(user_id=person.id, school_id=actor.school.id, role=role, created_by=actor.user.id))
    _record(session, actor_id=actor.user.id, user_id=person.id, school_id=actor.school.id, role=role, action="added")
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "this person already has this role in this school")


async def remove_role(session: AsyncSession, actor: Actor, person: User, membership_id: uuid.UUID) -> None:
    if not actor.is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "only a school admin can change roles")
    m = (await session.execute(select(Membership).where(
        Membership.id == membership_id, Membership.user_id == person.id,
        Membership.school_id == actor.school.id))).scalar_one_or_none()
    if m is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "role not found")
    if m.role == ADMIN and await _other_active_admins(session, m.school_id, person.id) == 0:
        raise HTTPException(status.HTTP_409_CONFLICT, LAST_ADMIN)
    _record(session, actor_id=actor.user.id, user_id=person.id, school_id=m.school_id, role=m.role, action="removed")
    await session.delete(m)
    await session.commit()


async def set_active(session: AsyncSession, person: User, active: bool) -> None:
    if active == person.active:
        return
    if not active:  # never turn off the last active admin of a school
        admin_schools = (await session.execute(select(Membership.school_id).where(
            Membership.user_id == person.id, Membership.role == ADMIN))).scalars().all()
        for sid in admin_schools:
            if await _other_active_admins(session, sid, person.id) == 0:
                raise HTTPException(status.HTTP_409_CONFLICT, LAST_ADMIN)
    person.active = active
    if not active:  # a deactivated account is signed out everywhere at once
        await sessions.revoke_all_for_user(session, user_id=person.id, now=datetime.now(timezone.utc))
    await session.commit()


async def reset_password(session: AsyncSession, actor_user: User, person: User, new_password: str | None) -> str:
    """Replace the password with a TEMPORARY one (returned to be shown once); their sessions end now; the history records it."""
    temp = new_password or generate_temp_password()
    person.password_hash = hash_password(temp)
    for k, v in temp_password_fields().items():
        setattr(person, k, v)
    password_history.record(session, user_id=person.id, actor_id=actor_user.id, kind="admin_reset")
    await sessions.revoke_all_for_user(session, user_id=person.id, now=datetime.now(timezone.utc))
    await session.commit()
    return temp
