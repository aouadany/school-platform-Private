"""Password history: one row each time a password is set, never the password. Source: learnstick e820849e
backend/app/models/password_events.py.

kind: account_created (an admin made the account with a temporary password), admin_reset (someone else set a temporary
password), staff_reset (a teacher or coordinator did, from a class roster; added in 0003), own_change (My account), first_sign_in_change (the person replaced a temporary password). actor_id is who did it."""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Text, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, uuid_pk

PASSWORD_EVENT_KINDS = ("account_created", "admin_reset", "staff_reset", "own_change", "first_sign_in_change")


class PasswordEvent(Base):
    __tablename__ = "password_events"
    __table_args__ = (
        CheckConstraint("kind IN ('account_created', 'admin_reset', 'staff_reset', 'own_change', 'first_sign_in_change')", name="kind"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"),
                                               nullable=False, index=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
