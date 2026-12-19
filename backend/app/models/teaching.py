"""The teacher's own courses (group 7a): a course of ONE school, its sections, its items, the files it holds, and the
teachers who may edit it besides its author. Plan: docs/GROUP-7-PLAN.md.

The database keeps everything inside one school, like classes (group 4): every child row carries the school and points
at (parent id, school id), so a section, an item or a file can never belong to another school's course, even by a
hand-written SQL statement. Co-editors are checked against `memberships` with the role 'teacher': removing that role
removes the right to edit. The author is a plain user link (SET NULL): a course belongs to the SCHOOL and stays when its
author leaves (decision 2).

States (decision 5): draft (staff only; the default), published, hidden. Opening and closing are dates. A course is
deleted only while it has never been published; after that it is hidden, never deleted."""
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Integer, Text, UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

TEACHING_STATES = ("draft", "published", "hidden")
ITEM_KINDS = ("page", "file", "link", "lesson")
PAGE_LANGUAGES = ("en", "fr", "ar")
FILE_KINDS = ("file", "image")

_STATE = "state IN ('draft', 'published', 'hidden')"
_DATES = "available_from IS NULL OR available_until IS NULL OR available_from < available_until"


def _updated_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class TeachingCourse(Base):
    __tablename__ = "teaching_courses"
    __table_args__ = (
        UniqueConstraint("id", "school_id", name="uq_teaching_courses_id_school"),
        CheckConstraint("length(btrim(title)) BETWEEN 1 AND 200", name="title"),
        CheckConstraint("description IS NULL OR length(description) <= 2000", name="description"),
        CheckConstraint("language IN ('en', 'fr', 'ar')", name="language"),
        CheckConstraint(_STATE, name="state"),
        Index("ix_teaching_courses_school", "school_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'en'"))
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))
    first_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    author_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    copied_from: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("teaching_courses.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = _updated_at()


class TeachingCourseEditor(Base):
    __tablename__ = "teaching_course_editors"
    __table_args__ = (
        UniqueConstraint("course_id", "teacher_id", name="uq_teaching_course_editors_pair"),
        CheckConstraint("teacher_role = 'teacher'", name="teacher_role"),
        ForeignKeyConstraint(["course_id", "school_id"], ["teaching_courses.id", "teaching_courses.school_id"],
                             ondelete="CASCADE", name="fk_teaching_course_editors_course_school"),
        ForeignKeyConstraint(["teacher_id", "school_id", "teacher_role"],
                             ["memberships.user_id", "memberships.school_id", "memberships.role"],
                             ondelete="CASCADE", name="fk_teaching_course_editors_teacher_membership"),
        Index("ix_teaching_course_editors_teacher", "school_id", "teacher_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    teacher_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    teacher_role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'teacher'"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class TeachingSection(Base):
    __tablename__ = "teaching_sections"
    __table_args__ = (
        UniqueConstraint("id", "course_id", "school_id", name="uq_teaching_sections_id_course_school"),
        CheckConstraint("length(btrim(title)) BETWEEN 1 AND 200", name="title"),
        CheckConstraint(_STATE, name="state"),
        CheckConstraint(_DATES, name="dates"),
        CheckConstraint("position >= 0", name="position"),
        ForeignKeyConstraint(["course_id", "school_id"], ["teaching_courses.id", "teaching_courses.school_id"],
                             ondelete="CASCADE", name="fk_teaching_sections_course_school"),
        Index("ix_teaching_sections_course", "course_id", "position"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    in_order: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    conditions: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))  # 7c
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = _updated_at()


class TeachingItem(Base):
    __tablename__ = "teaching_items"
    __table_args__ = (
        UniqueConstraint("id", "course_id", "school_id", name="uq_teaching_items_id_course_school"),  # 7b: item_progress
        CheckConstraint("length(btrim(title)) BETWEEN 1 AND 200", name="title"),
        CheckConstraint("kind IN ('page', 'file', 'link', 'lesson')", name="kind"),
        CheckConstraint(_STATE, name="state"),
        CheckConstraint(_DATES, name="dates"),
        CheckConstraint("position >= 0", name="position"),
        ForeignKeyConstraint(["section_id", "course_id", "school_id"],
                             ["teaching_sections.id", "teaching_sections.course_id", "teaching_sections.school_id"],
                             ondelete="CASCADE", name="fk_teaching_items_section_course_school"),
        Index("ix_teaching_items_section", "section_id", "position"),
        Index("ix_teaching_items_course", "course_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    section_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'draft'"))
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completion_rule: Mapped[str | None] = mapped_column(Text)  # 7c
    conditions: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))  # 7c
    hide_when_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))  # 7c
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = _updated_at()


class TeachingFile(Base):
    """A file a teacher uploaded into a course: an item's file, or an image inside a page. Stored under
    ``schools/<school>/tcourses/<course>/files/<file id>/<safe name>``; served by the content server with short links."""
    __tablename__ = "teaching_files"
    __table_args__ = (
        CheckConstraint("kind IN ('file', 'image')", name="kind"),
        CheckConstraint("size > 0", name="size"),
        CheckConstraint("length(name) BETWEEN 1 AND 200", name="name"),
        ForeignKeyConstraint(["course_id", "school_id"], ["teaching_courses.id", "teaching_courses.school_id"],
                             ondelete="CASCADE", name="fk_teaching_files_course_school"),
        UniqueConstraint("storage_key", name="uq_teaching_files_storage_key"),
        Index("ix_teaching_files_course", "course_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    kind: Mapped[str] = mapped_column(Text, nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)  # what the teacher's file was called (shown, never a path)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    ext: Mapped[str] = mapped_column(Text, nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
