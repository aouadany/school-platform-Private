"""Groups inside a class, giving a teacher's course to a class / groups / chosen students, and what a student did with
the teacher's items (group 7b, migration 0010). Plan: docs/GROUP-7-PLAN.md decisions 6, 7 and 13.

Same rule as classes (group 4) and courses (7a): every row carries the school and points at (parent, school), so nothing
can cross schools even by a hand-written SQL statement.

- ``class_groups``: a group of ONE class. Archived, never deleted (past results keep their meaning).
- ``class_group_members``: a student of the group, tied to their place in the class (class_students): the app removes the
  row when the student leaves the class, and only ACTIVE students of the class ever count.
- ``course_assignments``: a course given to a class, to a group of that class, or to one student of it, with its dates.
  The whole class and groups are LIVE (who is in them now); a chosen student is a fixed choice.
- ``item_progress``: one row per student and item: viewed / marked done (7b); the teacher's override comes in 7c. Kept
  when the student leaves (results belong to the student and the item)."""
import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean, CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Text, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

ASSIGN_TARGETS = ("class", "group", "student")
AFTER_UNTIL = ("read_only", "closed")
OVERRIDES = ("complete", "excused")


class ClassGroup(Base):
    __tablename__ = "class_groups"
    __table_args__ = (
        UniqueConstraint("id", "class_id", "school_id", name="uq_class_groups_id_class_school"),
        CheckConstraint("length(btrim(name)) BETWEEN 1 AND 80", name="name"),
        ForeignKeyConstraint(["class_id", "school_id"], ["classes.id", "classes.school_id"], ondelete="RESTRICT",
                             name="fk_class_groups_class_school"),
        # One live group name per class, ignoring capitals; an archived group frees its name.
        Index("uq_class_groups_class_name_live", "class_id", text("lower(name)"), unique=True,
              postgresql_where=text("archived_at IS NULL")),
        Index("ix_class_groups_class", "class_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    visible_to_members: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class ClassGroupMember(Base):
    __tablename__ = "class_group_members"
    __table_args__ = (
        UniqueConstraint("group_id", "student_id", name="uq_class_group_members_pair"),
        ForeignKeyConstraint(["group_id", "class_id", "school_id"],
                             ["class_groups.id", "class_groups.class_id", "class_groups.school_id"],
                             ondelete="CASCADE", name="fk_class_group_members_group"),
        # Only a student with a place in THIS class (the app also checks that the place is active).
        ForeignKeyConstraint(["class_id", "student_id"], ["class_students.class_id", "class_students.student_id"],
                             ondelete="CASCADE", name="fk_class_group_members_class_student"),
        Index("ix_class_group_members_student", "school_id", "student_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    group_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    added_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class CourseAssignment(Base):
    __tablename__ = "course_assignments"
    __table_args__ = (
        CheckConstraint("target IN ('class', 'group', 'student')", name="target"),
        CheckConstraint("after_until IN ('read_only', 'closed')", name="after_until"),
        CheckConstraint("(target = 'class' AND group_id IS NULL AND student_id IS NULL)"
                        " OR (target = 'group' AND group_id IS NOT NULL AND student_id IS NULL)"
                        " OR (target = 'student' AND student_id IS NOT NULL AND group_id IS NULL)", name="target_fields"),
        CheckConstraint("available_from IS NULL OR available_until IS NULL OR available_from < available_until", name="dates"),
        ForeignKeyConstraint(["course_id", "school_id"], ["teaching_courses.id", "teaching_courses.school_id"],
                             ondelete="CASCADE", name="fk_course_assignments_course_school"),
        ForeignKeyConstraint(["class_id", "school_id"], ["classes.id", "classes.school_id"], ondelete="RESTRICT",
                             name="fk_course_assignments_class_school"),
        ForeignKeyConstraint(["group_id", "class_id", "school_id"],
                             ["class_groups.id", "class_groups.class_id", "class_groups.school_id"],
                             ondelete="RESTRICT", name="fk_course_assignments_group"),
        ForeignKeyConstraint(["class_id", "student_id"], ["class_students.class_id", "class_students.student_id"],
                             ondelete="CASCADE", name="fk_course_assignments_class_student"),
        # Each target once per course.
        Index("uq_course_assignments_class", "course_id", "class_id", unique=True, postgresql_where=text("target = 'class'")),
        Index("uq_course_assignments_group", "course_id", "group_id", unique=True, postgresql_where=text("target = 'group'")),
        Index("uq_course_assignments_student", "course_id", "class_id", "student_id", unique=True,
              postgresql_where=text("target = 'student'")),
        Index("ix_course_assignments_class", "school_id", "class_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    target: Mapped[str] = mapped_column(Text, nullable=False)
    group_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    student_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    available_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    available_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    after_until: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'read_only'"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))


class ItemProgress(Base):
    __tablename__ = "item_progress"
    __table_args__ = (
        CheckConstraint("override IS NULL OR override IN ('complete', 'excused')", name="override"),
        CheckConstraint("(override IS NULL) = (override_at IS NULL)", name="override_at"),
        CheckConstraint("done_at IS NULL OR viewed_at IS NOT NULL", name="done_after_viewed"),
        # RESTRICT: an item a student has opened is hidden, never deleted (decision 5).
        ForeignKeyConstraint(["item_id", "course_id", "school_id"],
                             ["teaching_items.id", "teaching_items.course_id", "teaching_items.school_id"],
                             ondelete="RESTRICT", name="fk_item_progress_item"),
        Index("ix_item_progress_course", "course_id", "student_id"),
    )

    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), primary_key=True)
    item_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    course_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    override: Mapped[str | None] = mapped_column(Text)  # 7c
    override_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))  # 7c
    override_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # 7c
