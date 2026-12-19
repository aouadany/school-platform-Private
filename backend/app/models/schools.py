"""Schools (tenants) and what belongs to one. Group 3 (docs/GROUP-3-PLAN.md).

- ``schools``: one row per school. ``slug`` is reserved for the later address work (not used for routing yet).
- ``school_assets``: the small branding images (logo, favicon, sign-in image), PNG or WebP only, kept in the database
  for now (size-limited; moves to object storage with the content layer).
- ``membership_events``: who added or removed which role of whom, when (the audit trail of "Edit roles")."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, LargeBinary, Text, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

ASSET_KINDS = ("logo", "favicon", "sign_in_image")


class School(Base):
    __tablename__ = "schools"
    __table_args__ = (
        CheckConstraint("brand_color IS NULL OR brand_color ~ '^#[0-9a-f]{6}$'", name="brand_color"),
        CheckConstraint("slug IS NULL OR slug ~ '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$'", name="slug"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(Text, nullable=False)
    slug: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    # Per school, OFF by default (the Arabic is a preview until reviewed). ARABIC_ENABLED stays the master switch.
    arabic_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    brand_color: Mapped[str | None] = mapped_column(Text, nullable=True)  # "#rrggbb", lower case
    # 8a: teachers may add HTML blocks (embed codes) to pages; the school admin can turn them off (owner, 2026-12-19)
    html_blocks_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    created_at: Mapped[datetime] = created_at_column()


Index("uq_schools_slug_lower", func.lower(School.slug), unique=True, postgresql_where=School.slug.isnot(None))


class SchoolAsset(Base):
    __tablename__ = "school_assets"
    __table_args__ = (
        CheckConstraint("kind IN ('logo', 'favicon', 'sign_in_image')", name="kind"),
        CheckConstraint("content_type IN ('image/png', 'image/webp')", name="content_type"),
        CheckConstraint("octet_length(data) <= 2097152", name="data_size"),
    )

    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(Text, primary_key=True)
    content_type: Mapped[str] = mapped_column(Text, nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    width: Mapped[int] = mapped_column(Integer, nullable=False)
    height: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class MembershipEvent(Base):
    __tablename__ = "membership_events"
    __table_args__ = (
        CheckConstraint("action IN ('added', 'removed')", name="action"),
        CheckConstraint("role IN ('school_admin', 'coordinator', 'teacher', 'student', 'parent')", name="role"),
        Index("ix_membership_events_school_id", "school_id"),
        Index("ix_membership_events_user_id", "user_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    school_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="SET NULL"))
    role: Mapped[str] = mapped_column(Text, nullable=False)
    action: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = created_at_column()
