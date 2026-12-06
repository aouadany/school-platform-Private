"""Password history (owner 2026-12-04, migration 0176): who set whose password, what kind, when. Never the password."""

from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import PASSWORD_EVENT_KINDS, PasswordEvent


def record(session: AsyncSession, *, user_id: uuid.UUID, actor_id: uuid.UUID | None, kind: str) -> None:
    """Add one history line to the caller's transaction (it commits with the password change itself)."""
    assert kind in PASSWORD_EVENT_KINDS, kind
    session.add(PasswordEvent(user_id=user_id, actor_id=actor_id, kind=kind))
