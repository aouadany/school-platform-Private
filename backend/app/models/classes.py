"""Classes, their teachers and their students (group 4a).

The database itself keeps a class inside ONE school: children point at (class_id, school_id), and the people are
checked against `memberships` with a fixed role, exactly like coordinator_teachers in group 3. So a teacher or student
of another school cannot be attached even by a hand-written SQL statement, and removing the Teacher or Student role
removes the person from the class (ON DELETE CASCADE from the membership). Classes are archived, never deleted: a class
that still has student rows cannot be deleted (RESTRICT)."""
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKey, ForeignKeyConstraint, Index, Text, UniqueConstraint, text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, created_at_column, uuid_pk

CLASS_STUDENT_STATUSES = ("active", "pending", "refused", "left")


class Class(Base):
    __tablename__ = "classes"
    __table_args__ = (
        UniqueConstraint("id", "school_id", name="uq_classes_id_school"),
        CheckConstraint("length(btrim(name)) BETWEEN 1 AND 120", name="name"),
        CheckConstraint("grade IS NULL OR length(grade) BETWEEN 1 AND 20", name="grade"),
        CheckConstraint("subject IS NULL OR length(subject) BETWEEN 1 AND 120", name="subject"),
        # One live class name per school, ignoring capitals; an archived class frees its name.
        Index("uq_classes_school_name_live", "school_id", text("lower(name)"), unique=True,
              postgresql_where=text("archived_at IS NULL")),
        Index("ix_classes_school_id", "school_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("schools.id", ondelete="RESTRICT"), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    grade: Mapped[str | None] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(Text)
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class ClassTeacher(Base):
    __tablename__ = "class_teachers"
    __table_args__ = (
        UniqueConstraint("class_id", "teacher_id", name="uq_class_teachers_pair"),
        CheckConstraint("teacher_role = 'teacher'", name="teacher_role"),
        ForeignKeyConstraint(["class_id", "school_id"], ["classes.id", "classes.school_id"], ondelete="CASCADE",
                             name="fk_class_teachers_class_school"),
        ForeignKeyConstraint(["teacher_id", "school_id", "teacher_role"],
                             ["memberships.user_id", "memberships.school_id", "memberships.role"],
                             ondelete="CASCADE", name="fk_class_teachers_teacher_membership"),
        Index("ix_class_teachers_teacher", "school_id", "teacher_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    teacher_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    teacher_role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'teacher'"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()


class ClassStudent(Base):
    """A student's place in a class. Only status 'active' counts as being in the class anywhere in the app;
    'pending' and 'refused' arrive with join codes (4b); 'left' keeps the history."""
    __tablename__ = "class_students"
    __table_args__ = (
        UniqueConstraint("class_id", "student_id", name="uq_class_students_pair"),
        CheckConstraint("student_role = 'student'", name="student_role"),
        CheckConstraint("status IN ('active', 'pending', 'refused', 'left')", name="status"),
        ForeignKeyConstraint(["class_id", "school_id"], ["classes.id", "classes.school_id"], ondelete="RESTRICT",
                             name="fk_class_students_class_school"),
        ForeignKeyConstraint(["student_id", "school_id", "student_role"],
                             ["memberships.user_id", "memberships.school_id", "memberships.role"],
                             ondelete="CASCADE", name="fk_class_students_student_membership"),
        Index("ix_class_students_student", "school_id", "student_id"),
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    class_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    school_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    student_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    student_role: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'student'"))
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'active'"))
    requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    decided_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    added_by: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = created_at_column()
