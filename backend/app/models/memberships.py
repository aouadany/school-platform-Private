"""A person's role in a school (owner 2026-12-06: school roles live here, users.role is only the platform level).

One person may hold several rows (teacher + coordinator in school A, admin in school B, teacher + parent). "parent" IS a
membership role (owner decision, group 3): a parent belongs to the school that created them, and may be linked to
students of that school.

Group 3: every membership belongs to a school (foreign key, NOT NULL)."""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

SCHOOL_ROLES = ("school_admin", "coordinator", "teacher", "student", "parent")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint("role IN ('school_admin', 'coordinator', 'teacher', 'student', 'parent')", name="role"),
        UniqueConstraint("user_id", "school_id", "role", name="uq_memberships_user_school_role"),
        Index("ix_memberships_user_id", "user_id"),
        Index("ix_memberships_school_id", "school_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
