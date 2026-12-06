"""The ONE door to a school's data (group 3). Every route under /api/schools/{school_id} depends on ``school_actor(...)``.

Who is who inside a school:
- The owner acts as a school admin in every school.
- Anyone else acts with the roles their memberships give them IN THAT SCHOOL. No membership there = the school does
  not exist for them (404, so its existence is not revealed). A membership with the wrong role = 403.
- A person a school may see ("in the school") has a membership there, or was created by that school (home school), or
  is the parent of a student of that school. Out of scope = 404.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.security import get_current_user
from app.db import get_session
from app.models import Membership, ParentLink, School, User

ADMIN = "school_admin"
STAFF = (ADMIN, "coordinator")  # who may use the people screens


@dataclass
class Actor:
    user: User
    school: School
    roles: set[str]  # roles held in THIS school; the owner holds school_admin everywhere

    @property
    def is_owner(self) -> bool:
        return self.user.role == "owner"

    @property
    def is_admin(self) -> bool:
        return ADMIN in self.roles


async def roles_in_school(session: AsyncSession, user_id: uuid.UUID, school_id: uuid.UUID) -> set[str]:
    rows = await session.execute(select(Membership.role).where(Membership.user_id == user_id, Membership.school_id == school_id))
    return set(rows.scalars())


def school_actor(*allowed: str):
    """Dependency factory: the caller must act in ``{school_id}`` with one of ``allowed`` (the owner always passes)."""
    wanted = frozenset(allowed)

    async def _dep(school_id: uuid.UUID, user: User = Depends(get_current_user),
                   session: AsyncSession = Depends(get_session)) -> Actor:
        school = await session.get(School, school_id)
        if user.role == "owner":
            if school is None:
                raise HTTPException(status.HTTP_404_NOT_FOUND, "school not found")
            return Actor(user, school, {ADMIN})
        held = await roles_in_school(session, user.id, school_id) if school is not None else set()
        if school is None or not held:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "school not found")
        if not school.active:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "this school is turned off")
        if not held & wanted:
            raise HTTPException(status.HTTP_403_FORBIDDEN, f"role required: {', '.join(sorted(wanted))}")
        return Actor(user, school, held)

    _dep.__name__ = "school_actor_" + "_or_".join(sorted(wanted))
    return _dep


def in_school(school_id: uuid.UUID):
    """SQL condition on ``User``: the person is one the school may see (the owner is never in a school)."""
    child_of_school = (select(ParentLink.parent_id).join(Membership, Membership.user_id == ParentLink.child_id)
                       .where(Membership.school_id == school_id, Membership.role == "student"))
    return (User.role != "owner") & or_(
        User.id.in_(select(Membership.user_id).where(Membership.school_id == school_id)),
        User.home_school_id == school_id,
        User.id.in_(child_of_school),
    )


async def get_person(session: AsyncSession, actor: Actor, user_id: uuid.UUID) -> User:
    """A person the actor's school may see, or 404 (the same answer for 'no such person' and 'another school's person')."""
    person = (await session.execute(select(User).where(User.id == user_id, in_school(actor.school.id)))).scalar_one_or_none()
    if person is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "person not found")
    return person


async def schools_of(session: AsyncSession, user_id: uuid.UUID) -> set[uuid.UUID]:
    """Every school a person touches: memberships, the school that created them, the schools of their children."""
    found = set((await session.execute(select(Membership.school_id).where(Membership.user_id == user_id))).scalars())
    home = (await session.execute(select(User.home_school_id).where(User.id == user_id))).scalar_one_or_none()
    if home:
        found.add(home)
    found |= set((await session.execute(
        select(Membership.school_id).join(ParentLink, ParentLink.child_id == Membership.user_id)
        .where(ParentLink.parent_id == user_id, Membership.role == "student"))).scalars())
    return found


async def can_manage_account(session: AsyncSession, actor: Actor, target: User) -> bool:
    """May the actor reset this person's password or turn their account on or off? (An account is one thing across all
    schools, so a school may only act on people who belong to NO other school.)
    - owner: anyone but the owner account.   - never yourself (use Change password).
    - school admin: people who belong only to this school.
    - coordinator: such people whose ONLY role anywhere is student."""
    if target.role == "owner" or target.id == actor.user.id:
        return False
    if actor.is_owner:
        return True
    if await schools_of(session, target.id) - {actor.school.id}:
        return False
    if actor.is_admin:
        return True
    held = set((await session.execute(select(Membership.role).where(Membership.user_id == target.id))).scalars())
    return held == {"student"}
