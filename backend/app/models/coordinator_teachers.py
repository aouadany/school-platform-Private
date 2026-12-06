"""Which teachers a coordinator looks after, per school (owner decision 2026-12-06, group 3).

The database itself enforces "both must have the right role in that school": two composite foreign keys point at the
memberships row (user, school, 'coordinator') and (user, school, 'teacher'). Removing either role removes the assignment
(ON DELETE CASCADE), so a coordinator can never keep a teacher the school no longer has."""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, ForeignKeyConstraint, Index, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk


class CoordinatorTeacher(Base):
    __tablename__ = "coordinator_teachers"
    __table_args__ = (
        UniqueConstraint("school_id", "coordinator_id", "teacher_id", name="uq_coordinator_teachers_pair"),
        CheckConstraint("coordinator_role = 'coordinator'", name="coordinator_role"),
        CheckConstraint("teacher_role = 'teacher'", name="teacher_role"),
        CheckConstraint("coordinator_id <> teacher_id", name="not_self"),
        ForeignKeyConstraint(["coordinator_id", "school_id", "coordinator_role"],
                             ["memberships.user_id", "memberships.school_id", "memberships.role"],
                             ondelete="CASCADE", name="fk_coordinator_teachers_coordinator_membership"),
        ForeignKeyConstraint(["teacher_id", "school_id", "teacher_role"],
                             ["memberships.user_id", "memberships.school_id", "memberships.role"],
                             ondelete="CASCADE", name="fk_coordinator_teachers_teacher_membership"),
        Index("ix_coordinator_teachers_teacher", "school_id", "teacher_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    coordinator_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    teacher_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    coordinator_role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'coordinator'"))
    teacher_role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'teacher'"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
