"""Password history (owner 2026-12-04, migration 0176): who set whose password, what kind, when. Never the password."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PASSWORD_EVENT_KINDS, PasswordEvent, User


async def history_of(session: AsyncSession, user_id: uuid.UUID) -> list[dict]:
    """Newest first: date, kind and who did it (a display name). Never any password."""
    rows = (await session.execute(
        select(PasswordEvent, User.display_name).outerjoin(User, User.id == PasswordEvent.actor_id)
        .where(PasswordEvent.user_id == user_id).order_by(PasswordEvent.created_at.desc(), PasswordEvent.id))).all()
    return [{"kind": e.kind, "actor_id": e.actor_id, "actor_name": name, "created_at": e.created_at.isoformat()}
            for e, name in rows]


def record(session: AsyncSession, *, user_id: uuid.UUID, actor_id: uuid.UUID | None, kind: str) -> None:
    """Add one history line to the caller's transaction (it commits with the password change itself)."""
    assert kind in PASSWORD_EVENT_KINDS, kind
    session.add(PasswordEvent(user_id=user_id, actor_id=actor_id, kind=kind))
