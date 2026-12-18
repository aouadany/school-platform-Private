"""Content: courses (cmi5 packages), their versions, and grants of a course to a school (group 5).

A COURSE is identified by the cmi5 course id (an IRI) that never changes; it is never deleted (grants and, later,
tracking refer to it), only retired. A VERSION is one uploaded package of that course; at most one version is published
at a time (the database enforces it). A GRANT gives one school access to a whole course for a period; there is at most
one ACTIVE grant per (course, school); revoking keeps the row as history. ``content_events`` is the audit trail. Nothing
here holds package text, student data or a password."""
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, Numeric, Text, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

COURSE_STATUSES = ("active", "retired")
VERSION_STATUSES = ("draft", "published", "withdrawn")
GRANT_STATUSES = ("active", "revoked")
CONTENT_ACTIONS = ("uploaded", "published", "withdrawn", "granted", "grant_changed", "revoked", "preview_opened", "seats_changed",
                   "licences_changed", "test_launched")
LAUNCH_METHODS = ("AnyWindow", "OwnWindow")
MOVE_ON = ("NotApplicable", "Passed", "Completed", "CompletedAndPassed", "CompletedOrPassed")


class ContentCourse(Base):
    __tablename__ = "content_courses"
    __table_args__ = (
        UniqueConstraint("cmi5_course_id", name="uq_content_courses_cmi5_course_id"),
        CheckConstraint("status IN ('active', 'retired')", name="status"),
        CheckConstraint("length(cmi5_course_id) BETWEEN 1 AND 1000", name="cmi5_course_id"),
        CheckConstraint("length(btrim(title)) BETWEEN 1 AND 300", name="title"),
        CheckConstraint("language IS NULL OR length(language) BETWEEN 1 AND 35", name="language"),
        CheckConstraint("subject IS NULL OR length(subject) BETWEEN 1 AND 120", name="subject"),
        CheckConstraint("grade IS NULL OR length(grade) BETWEEN 1 AND 120", name="grade"),
        CheckConstraint("chapter IS NULL OR length(chapter) BETWEEN 1 AND 120", name="chapter"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    cmi5_course_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    language: Mapped[str | None] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(Text)
    grade: Mapped[str | None] = mapped_column(Text)
    chapter: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class ContentVersion(Base):
    __tablename__ = "content_versions"
    __table_args__ = (
        UniqueConstraint("course_id", "number", name="uq_content_versions_course_number"),
        CheckConstraint("number >= 1", name="number"),
        CheckConstraint("status IN ('draft', 'published', 'withdrawn')", name="status"),
        CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name="sha256"),
        CheckConstraint("size_bytes >= 0", name="size_bytes"),
        CheckConstraint("file_count >= 1", name="file_count"),
        CheckConstraint("au_count >= 1", name="au_count"),
        CheckConstraint("scorm_version IS NULL OR scorm_version IN ('1.2', '2004')", name="scorm_version"),
        CheckConstraint("cardinality(au_ids) = au_count", name="au_ids_count"),
        CheckConstraint("has_scorm OR scorm_version IS NULL", name="scorm_flag"),
        # published_at only for a version that was published; a published version always has it.
        CheckConstraint("(published_at IS NULL OR status IN ('published', 'withdrawn')) AND (status <> 'published' OR published_at IS NOT NULL)",
                        name="published_at"),
        UniqueConstraint("storage_prefix", name="uq_content_versions_storage_prefix"),
        # At most ONE published version per course: publishing one withdraws the other in the same transaction.
        Index("uq_content_versions_one_published", "course_id", unique=True, postgresql_where=text("status = 'published'")),
        Index("ix_content_versions_course", "course_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_courses.id", ondelete="RESTRICT"), nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))
    storage_prefix: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(Text, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_count: Mapped[int] = mapped_column(Integer, nullable=False)
    has_scorm: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    scorm_version: Mapped[str | None] = mapped_column(Text)
    au_count: Mapped[int] = mapped_column(Integer, nullable=False)
    au_ids: Mapped[list[str]] = mapped_column(ARRAY(Text), nullable=False)
    warnings: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    # 6c: [{"block_id": <publisher id>, "au_ids": [<every AU inside, nested blocks too>]}] in course order
    blocks: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    uploaded_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentAu(Base):
    """One assignable unit of a version, as the cmi5 course structure lists it: its own launch file, launch method, moveOn and
    masteryScore (these belong to the AU in cmi5, not to the package). ``position`` is the order in cmi5.xml."""
    __tablename__ = "content_aus"
    __table_args__ = (
        UniqueConstraint("version_id", "au_id", name="uq_content_aus_version_au"),
        UniqueConstraint("version_id", "position", name="uq_content_aus_version_position"),
        CheckConstraint("position >= 1", name="position"),
        CheckConstraint("length(au_id) BETWEEN 1 AND 1000", name="au_id"),
        CheckConstraint("length(btrim(title)) BETWEEN 1 AND 300", name="title"),
        CheckConstraint("length(launch_path) BETWEEN 1 AND 1000", name="launch_path"),
        CheckConstraint("launch_method IN ('AnyWindow', 'OwnWindow')", name="launch_method"),
        CheckConstraint("move_on IN ('NotApplicable', 'Passed', 'Completed', 'CompletedAndPassed', 'CompletedOrPassed')",
                        name="move_on"),
        CheckConstraint("mastery_score IS NULL OR mastery_score BETWEEN 0 AND 1", name="mastery_score"),
        CheckConstraint("launch_parameters IS NULL OR length(launch_parameters) BETWEEN 1 AND 4000", name="launch_parameters"),
        CheckConstraint("entitlement_key IS NULL OR length(entitlement_key) BETWEEN 1 AND 1000", name="entitlement_key"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    version_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_versions.id", ondelete="RESTRICT"), nullable=False)
    au_id: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    launch_path: Mapped[str] = mapped_column(Text, nullable=False)
    launch_method: Mapped[str] = mapped_column(Text, nullable=False)
    move_on: Mapped[str] = mapped_column(Text, nullable=False)
    mastery_score: Mapped[float | None] = mapped_column(Numeric(4, 3))
    launch_parameters: Mapped[str | None] = mapped_column(Text)  # cmi5 launchParameters, stored only (used by the launch group)
    entitlement_key: Mapped[str | None] = mapped_column(Text)  # cmi5 entitlementKey, stored only
    position: Mapped[int] = mapped_column(Integer, nullable=False)


class ContentGrant(Base):
    __tablename__ = "content_grants"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'revoked')", name="status"),
        CheckConstraint("ends_at IS NULL OR ends_at > starts_at", name="period"),
        CheckConstraint("(status = 'active' AND revoked_at IS NULL) OR (status = 'revoked' AND revoked_at IS NOT NULL)",
                        name="revoked_at"),
        # One ACTIVE grant per course and school (renewing = change the dates, or revoke and grant again).
        Index("uq_content_grants_one_active", "course_id", "school_id", unique=True, postgresql_where=text("status = 'active'")),
        Index("ix_content_grants_school", "school_id"),
        CheckConstraint("student_seats IS NULL OR student_seats BETWEEN 0 AND 100000", name="student_seats"),
        CheckConstraint("teacher_seats IS NULL OR teacher_seats BETWEEN 0 AND 100000", name="teacher_seats"),
        UniqueConstraint("id", "school_id", name="uq_content_grants_id_school"),  # licences point at (grant, school)
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_courses.id", ondelete="RESTRICT"), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    granted_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    revoked_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 5d: seats bought; empty = unlimited.
    student_seats: Mapped[int | None] = mapped_column(Integer)
    teacher_seats: Mapped[int | None] = mapped_column(Integer)


class ContentEvent(Base):
    __tablename__ = "content_events"
    __table_args__ = (
        CheckConstraint("action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened',"
                        " 'seats_changed', 'licences_changed', 'test_launched')", name="action"),
        Index("ix_content_events_course", "course_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("content_courses.id", ondelete="RESTRICT"), nullable=False)
    version_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("content_versions.id", ondelete="RESTRICT"))
    school_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"))
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = created_at_column()
