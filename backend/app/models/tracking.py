"""Tracking (group 6, migration 0007). Plan: docs/GROUP-6-PLAN.md section 3.

The LRS holds every statement; these tables hold what the platform needs to launch, check and summarise:

- ``cmi5_registrations``: the cmi5 registration of one person for one course. Real use: ONE per (person, course), kept for
  good (it continues across classes, licences and versions). Test launches (owner, school admin, teacher) get their own
  registrations marked ``is_test``; "start my test again" ends the open one and makes a new one.
- ``cmi5_launches``: one launch of one AU. Only HASHES of the fetch secret and of the token are stored. A launch ends as
  terminated (the lesson said so) or abandoned (the platform closed it).
- ``progress_aus`` / ``progress_courses``: summaries computed from the statements the gateway accepted; they can always be
  rebuilt from the LRS. They belong to the registration, so to the person and the course, never to a class or a licence.
- ``cmi5_refusals``: how many statements a version's AU sent that the cmi5 rules made us refuse, per rule. Never the text.

Nothing here is deleted when a licence, a grant or a membership ends (5d rule 5); rows point at people and courses with
RESTRICT."""
import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

LAUNCH_MODES = ("Normal", "Browse", "Review")
COURSE_PROGRESS = ("not_started", "in_progress", "completed", "passed", "failed")


class Cmi5Registration(Base):
    __tablename__ = "cmi5_registrations"
    __table_args__ = (
        CheckConstraint("is_test OR school_id IS NOT NULL", name="real_has_school"),
        CheckConstraint("ended_at IS NULL OR is_test", name="only_tests_end"),
        CheckConstraint("ended_at IS NULL OR ended_at >= created_at", name="period"),
        # Real use: one registration per person and course, for good.
        Index("uq_cmi5_registrations_real", "user_id", "course_id", unique=True, postgresql_where=text("NOT is_test")),
        # Tests: one open at a time per person and course; ended ones stay as history.
        Index("uq_cmi5_registrations_open_test", "user_id", "course_id", unique=True,
              postgresql_where=text("is_test AND ended_at IS NULL")),
        Index("ix_cmi5_registrations_course_school", "course_id", "school_id"),
    )

    # This id IS the cmi5 registration sent to the lesson and the LRS.
    id: Mapped[uuid.UUID] = uuid_pk()
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_courses.id", ondelete="RESTRICT"), nullable=False)
    # The school it was started in. NULL only for the owner's tests (the owner belongs to no school).
    school_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"))
    is_test: Mapped[bool] = mapped_column(Boolean, nullable=False)
    created_at: Mapped[datetime] = created_at_column()
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Cmi5Launch(Base):
    __tablename__ = "cmi5_launches"
    __table_args__ = (
        CheckConstraint("launch_mode IN ('Normal', 'Browse', 'Review')", name="launch_mode"),
        CheckConstraint("expires_at > launched_at", name="expiry"),
        CheckConstraint("(fetch_used_at IS NULL) = (token_hash IS NULL)", name="token_after_fetch"),
        CheckConstraint("initialized_at IS NULL OR fetch_used_at IS NOT NULL", name="initialized_after_fetch"),
        CheckConstraint("terminated_at IS NULL OR initialized_at IS NOT NULL", name="terminated_after_initialized"),
        CheckConstraint("terminated_at IS NULL OR abandoned_at IS NULL", name="one_ending"),
        UniqueConstraint("fetch_hash", name="uq_cmi5_launches_fetch_hash"),
        UniqueConstraint("token_hash", name="uq_cmi5_launches_token_hash"),
        Index("ix_cmi5_launches_registration", "registration_id", "launched_at"),
    )

    # Also the cmi5 session id the lesson sees in its context template.
    id: Mapped[uuid.UUID] = uuid_pk()
    registration_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cmi5_registrations.id", ondelete="RESTRICT"),
                                                       nullable=False)
    version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_versions.id", ondelete="RESTRICT"), nullable=False)
    au_row_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_aus.id", ondelete="RESTRICT"), nullable=False)
    launch_mode: Mapped[str] = mapped_column(Text, nullable=False)
    # sha256 of the one-time fetch secret and of the token the lesson got from it. Never the values themselves.
    fetch_hash: Mapped[str] = mapped_column(Text, nullable=False)
    token_hash: Mapped[str | None] = mapped_column(Text)
    fetch_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    launched_at: Mapped[datetime] = created_at_column()
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    initialized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    terminated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    abandoned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 6c (ADL test suite): the lesson read its learner preferences (cmi5 11.0), and the cmi5 verbs used in this session.
    prefs_read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    defined_verbs: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'::text[]"))


class ProgressAu(Base):
    __tablename__ = "progress_aus"
    __table_args__ = (
        CheckConstraint("score_scaled IS NULL OR score_scaled BETWEEN -1 AND 1", name="score"),
        CheckConstraint("seconds_spent >= 0", name="seconds"),
        CheckConstraint("satisfied_at IS NULL OR satisfied_at >= first_launched_at", name="satisfied_after_launch"),
    )

    registration_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cmi5_registrations.id", ondelete="RESTRICT"),
                                                       primary_key=True)
    # The AU's IRI: stable across versions (5a rule), so progress continues when a new version is published.
    au_iri: Mapped[str] = mapped_column(Text, primary_key=True)
    first_launched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    passed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    satisfied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Graded AUs only (lessons have no score, TRACKING-SPEC): the best scaled score.
    score_scaled: Mapped[float | None] = mapped_column(Numeric(5, 4))
    seconds_spent: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))


class ProgressCourse(Base):
    __tablename__ = "progress_courses"
    __table_args__ = (
        CheckConstraint("status IN ('not_started', 'in_progress', 'completed', 'passed', 'failed')", name="status"),
        CheckConstraint("aus_satisfied >= 0 AND aus_counted >= 0 AND aus_satisfied <= aus_counted", name="counts"),
        CheckConstraint("seconds_spent >= 0", name="seconds"),
        CheckConstraint("(satisfied_at IS NULL) OR status IN ('completed', 'passed')", name="satisfied_status"),
    )

    registration_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cmi5_registrations.id", ondelete="RESTRICT"),
                                                       primary_key=True)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'not_started'"))
    satisfied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    aus_satisfied: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    aus_counted: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    seconds_spent: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    last_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = created_at_column()
    # publisher block ids already announced as satisfied (cmi5 9.3.9), so each is sent once
    blocks_satisfied: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False, server_default=text("'{}'::text[]"))


class Cmi5Refusal(Base):
    __tablename__ = "cmi5_refusals"
    __table_args__ = (
        # Rule codes live in the app (app/xapi_gateway.py); the database only keeps them short and plain.
        CheckConstraint("rule ~ '^[a-z][a-z0-9_]{0,39}$'", name="rule"),
        CheckConstraint("count >= 1", name="count"),
        CheckConstraint("last_seen_at >= first_seen_at", name="seen"),
        UniqueConstraint("version_id", "au_iri", "rule", name="uq_cmi5_refusals_version_au_rule"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_versions.id", ondelete="RESTRICT"), nullable=False)
    au_iri: Mapped[str] = mapped_column(Text, nullable=False)
    rule: Mapped[str] = mapped_column(Text, nullable=False)
    count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("1"))
    first_seen_at: Mapped[datetime] = created_at_column()
    last_seen_at: Mapped[datetime] = created_at_column()
