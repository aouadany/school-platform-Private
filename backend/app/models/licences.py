"""Seats and licences (group 5d, migration 0006). Plan: docs/GROUP-5-PLAN.md section 12.

A grant may carry ``student_seats`` / ``teacher_seats`` (empty = unlimited): what the school bought. A LICENCE is one seat
given to one person for one grant. It is tied to the person's school membership with the role equal to its kind (exactly
like class_students), so a person of another school can never hold one and removing the role removes the licences.

- ``content_class_licences``: a whole class licensed for a grant; turned off = ``ended_at`` set (the row stays).
- ``content_licences``: state ``live`` (uses a seat), ``waiting`` (from a class licence when no seat was free; the
  oldest waits first) or ``ended`` (history: why, when, by whom). At most one not-ended row per (grant, person).
  Teachers' licences are only given by hand.
- ``content_licence_notices``: told to the school admin when the owner reduced seats below what was used and the newest
  licences ended; the ended licences point at their notice. Kept until an admin dismisses it.

Seat COUNTS are checked by the app inside one transaction that locks the grant row (two admins cannot pass the limit).
Progress (group 6) belongs to the person and the course, never to a licence or a class."""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

LICENCE_ROLES = ("student", "teacher")
LICENCE_SOURCES = ("person", "class")
LICENCE_STATES = ("live", "waiting", "ended")
LICENCE_END_REASONS = ("revoked", "left_class", "class_licence_off", "grant_revoked", "seats_reduced", "replaced")
NOTICE_KINDS = ("seats_reduced",)


class ContentClassLicence(Base):
    __tablename__ = "content_class_licences"
    __table_args__ = (
        ForeignKeyConstraint(["grant_id", "school_id"], ["content_grants.id", "content_grants.school_id"], ondelete="RESTRICT",
                             name="fk_content_class_licences_grant_school"),
        ForeignKeyConstraint(["class_id", "school_id"], ["classes.id", "classes.school_id"], ondelete="RESTRICT",
                             name="fk_content_class_licences_class_school"),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="period"),
        # One licence that is ON per (grant, class).
        Index("uq_content_class_licences_one_on", "grant_id", "class_id", unique=True, postgresql_where=text("ended_at IS NULL")),
        Index("ix_content_class_licences_class", "class_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    grant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    started_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    started_at: Mapped[datetime] = created_at_column()
    ended_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentLicenceNotice(Base):
    __tablename__ = "content_licence_notices"
    __table_args__ = (
        ForeignKeyConstraint(["grant_id", "school_id"], ["content_grants.id", "content_grants.school_id"], ondelete="RESTRICT",
                             name="fk_content_licence_notices_grant_school"),
        CheckConstraint("kind IN ('seats_reduced')", name="kind"),
        CheckConstraint("student_count >= 0 AND teacher_count >= 0", name="counts"),
        Index("ix_content_licence_notices_open", "school_id", postgresql_where=text("dismissed_at IS NULL")),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    grant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'seats_reduced'"))
    student_count: Mapped[int] = mapped_column(Integer, nullable=False)
    teacher_count: Mapped[int] = mapped_column(Integer, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    dismissed_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentLicence(Base):
    __tablename__ = "content_licences"
    __table_args__ = (
        ForeignKeyConstraint(["grant_id", "school_id"], ["content_grants.id", "content_grants.school_id"], ondelete="RESTRICT",
                             name="fk_content_licences_grant_school"),
        ForeignKeyConstraint(["user_id", "school_id", "role"], ["memberships.user_id", "memberships.school_id", "memberships.role"],
                             ondelete="CASCADE", name="fk_content_licences_user_membership"),
        CheckConstraint("role IN ('student', 'teacher')", name="role"),
        CheckConstraint("source IN ('person', 'class')", name="source"),
        CheckConstraint("state IN ('live', 'waiting', 'ended')", name="state"),
        CheckConstraint("ended_reason IS NULL OR ended_reason IN "
                        "('revoked', 'left_class', 'class_licence_off', 'grant_revoked', 'seats_reduced', 'replaced')", name="ended_reason"),
        CheckConstraint("(source = 'class') = (class_licence_id IS NOT NULL)", name="class_source"),
        CheckConstraint("role = 'student' OR source = 'person'", name="teacher_by_hand"),
        CheckConstraint("(state = 'live' AND started_at IS NOT NULL AND ended_at IS NULL AND ended_reason IS NULL)"
                        " OR (state = 'waiting' AND source = 'class' AND started_at IS NULL AND ended_at IS NULL AND ended_reason IS NULL)"
                        " OR (state = 'ended' AND ended_at IS NOT NULL AND ended_reason IS NOT NULL)", name="state_fields"),
        # One not-ended row (live or waiting) per (grant, person).
        Index("uq_content_licences_one_open", "grant_id", "user_id", unique=True, postgresql_where=text("state <> 'ended'")),
        Index("ix_content_licences_grant_state", "grant_id", "state", "created_at"),
        Index("ix_content_licences_person", "school_id", "user_id"),
        Index("ix_content_licences_class_licence", "class_licence_id"),
        Index("ix_content_licences_notice", "notice_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    grant_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(Text, nullable=False)
    class_licence_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("content_class_licences.id", ondelete="RESTRICT"))
    state: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = created_at_column()  # also the waiting order
    given_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ended_reason: Mapped[str | None] = mapped_column(Text)
    ended_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    notice_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("content_licence_notices.id", ondelete="SET NULL"))
