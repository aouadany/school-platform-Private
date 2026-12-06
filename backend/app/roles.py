"""What a person is allowed to be. ONE place that answers it (owner 2026-12-06):

- users.role is the platform level: "owner" or "user".
- School roles (school_admin, coordinator, teacher, student) come from memberships; a person may hold several.
- "parent" is not a membership role: a person is a parent when parent_links names them as the parent.

Guards, sessions and the API read these helpers, never users.role, for anything below the owner."""

from __future__ import annotations

import uuid
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Membership, ParentLink, User


async def school_roles(session: AsyncSession, user_id: uuid.UUID) -> set[str]:
    rows = await session.execute(select(Membership.role).where(Membership.user_id == user_id))
    return set(rows.scalars())


async def is_parent(session: AsyncSession, user_id: uuid.UUID) -> bool:
    return (await session.execute(select(ParentLink.id).where(ParentLink.parent_id == user_id).limit(1))).first() is not None


async def held_roles(session: AsyncSession, user: User) -> set[str]:
    """Every role the person holds that a guard can name: school roles, plus "parent" when they have linked children.
    The owner is checked separately (require_owner) and is not in this set."""
    held = await school_roles(session, user.id)
    if await is_parent(session, user.id):
        held.add("parent")
    return held


async def is_student_only(session: AsyncSession, user: User) -> bool:
    """Their ONLY school role is student. These people are held to one live session; everyone else may have several."""
    return user.role != "owner" and await school_roles(session, user.id) == {"student"}


async def summaries(session: AsyncSession, user_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, tuple[list[str], bool]]:
    """{user id: (sorted school roles, is a parent)} for a list of people, in two queries."""
    ids = list(user_ids)
    out: dict[uuid.UUID, tuple[list[str], bool]] = {i: ([], False) for i in ids}
    if not ids:
        return out
    roles: dict[uuid.UUID, set[str]] = {i: set() for i in ids}
    for uid, role in (await session.execute(select(Membership.user_id, Membership.role).where(Membership.user_id.in_(ids)))):
        roles[uid].add(role)
    parents = set((await session.execute(select(ParentLink.parent_id).where(ParentLink.parent_id.in_(ids)))).scalars())
    for i in ids:
        out[i] = (sorted(roles[i]), i in parents)
    return out
