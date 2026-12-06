"""What a person is allowed to be. ONE place that answers it (owner 2026-12-06):

- users.role is the platform level: "owner" or "user".
- School roles (school_admin, coordinator, teacher, student, parent) all come from memberships; a person may hold several.
  "parent" is an explicit role like the others; which children a parent sees comes from parent_links.

Guards, sessions and the API read these helpers, never users.role, for anything below the owner."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Membership, User


async def school_roles(session: AsyncSession, user_id: uuid.UUID) -> set[str]:
    rows = await session.execute(select(Membership.role).where(Membership.user_id == user_id))
    return set(rows.scalars())


async def held_roles(session: AsyncSession, user: User) -> set[str]:
    """Every role the person holds that a guard can name (the owner is checked separately: require_owner)."""
    return await school_roles(session, user.id)


async def is_student_only(session: AsyncSession, user: User) -> bool:
    """Their ONLY school role is student. These people are held to one live session; everyone else may have several."""
    return user.role != "owner" and await school_roles(session, user.id) == {"student"}


async def summaries(session: AsyncSession, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, list[str]]:
    """{user id: sorted school roles} for a list of people, in one query."""
    ids = list(user_ids)
    roles: dict[uuid.UUID, set[str]] = {i: set() for i in ids}
    if ids:
        for uid, role in (await session.execute(select(Membership.user_id, Membership.role).where(Membership.user_id.in_(ids)))):
            roles[uid].add(role)
    return {i: sorted(r) for i, r in roles.items()}
