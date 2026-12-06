"""A person's role in a school (owner 2026-12-06: school roles live here, users.role is only the platform level).

One person may hold several rows (teacher + coordinator in school A, admin in school B). "parent" is NOT a membership
role: parenthood comes from parent_links.

Group 2 has no schools yet, so school_id is NULL = "no school yet" (pending). Group 3 adds the schools table, fills the
column, adds the foreign key and makes it NOT NULL."""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

SCHOOL_ROLES = ("school_admin", "coordinator", "teacher", "student")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        CheckConstraint("role IN ('school_admin', 'coordinator', 'teacher', 'student')", name="role"),
        # NULL school ("pending") counts as one value, so the same role cannot be given twice before group 3.
        UniqueConstraint("user_id", "school_id", "role", name="uq_memberships_user_school_role",
                         postgresql_nulls_not_distinct=True),
        Index("ix_memberships_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    school_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
