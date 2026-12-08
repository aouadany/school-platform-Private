"""Join codes and their audit trail (group 4b).

A code belongs to ONE class (and so to one school: the pair (class_id, school_id) is a composite foreign key). It is
only ever redeemed by a signed-in student of that school; redeeming makes a 'pending' place that a teacher of the class
or a school admin approves. ``join_events`` is the history: who asked, who decided. Neither table ever holds a password."""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

CODE_STATUSES = ("active", "revoked")
JOIN_ACTIONS = ("requested", "approved", "refused", "withdrawn")


class ClassCode(Base):
    __tablename__ = "class_codes"
    __table_args__ = (
        UniqueConstraint("code", name="uq_class_codes_code"),
        CheckConstraint("status IN ('active', 'revoked')", name="status"),
        # Stored in capitals, from the alphabet without 0 O 1 I L (app/join_codes.py ALPHABET): the database refuses any other text.
        CheckConstraint("code ~ '^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{8}$'", name="code_format"),
        CheckConstraint("max_uses IS NULL OR max_uses BETWEEN 1 AND 1000", name="max_uses"),
        CheckConstraint("uses >= 0", name="uses"),
        ForeignKeyConstraint(["class_id", "school_id"], ["classes.id", "classes.school_id"], ondelete="CASCADE",
                             name="fk_class_codes_class_school"),
        Index("ix_class_codes_class", "class_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    code: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    max_uses: Mapped[int | None] = mapped_column(Integer)
    uses: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class JoinEvent(Base):
    __tablename__ = "join_events"
    __table_args__ = (
        CheckConstraint("action IN ('requested', 'approved', 'refused', 'withdrawn')", name="action"),
        ForeignKeyConstraint(["class_id", "school_id"], ["classes.id", "classes.school_id"], ondelete="RESTRICT",
                             name="fk_join_events_class_school"),
        Index("ix_join_events_class", "class_id"),
        Index("ix_join_events_student", "school_id", "student_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    code_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("class_codes.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(Text, nullable=False)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
