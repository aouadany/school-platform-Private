"""classes, class_teachers, class_students (group 4a)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-07

Purely additive: three new tables and one nullable column users.language (with a CHECK); nothing existing is changed or
deleted. Join codes (4b) add their tables to this same file while the branch is unmerged. Down drops the column and the
three tables (class data is lost, pre-production).
"""
from alembic import op
import sqlalchemy as sa


revision = '0003'
down_revision = '0002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('classes',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('grade', sa.Text(), nullable=True),
    sa.Column('subject', sa.Text(), nullable=True),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("length(btrim(name)) BETWEEN 1 AND 120", name=op.f('ck_classes_name')),
    sa.CheckConstraint("grade IS NULL OR length(grade) BETWEEN 1 AND 20", name=op.f('ck_classes_grade')),
    sa.CheckConstraint("subject IS NULL OR length(subject) BETWEEN 1 AND 120", name=op.f('ck_classes_subject')),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], name=op.f('fk_classes_school_id_schools'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_classes_created_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_classes')),
    sa.UniqueConstraint('id', 'school_id', name='uq_classes_id_school')
    )
    op.create_index('ix_classes_school_id', 'classes', ['school_id'], unique=False)
    op.create_index('uq_classes_school_name_live', 'classes', ['school_id', sa.text('lower(name)')], unique=True,
                    postgresql_where=sa.text('archived_at IS NULL'))

    op.create_table('class_teachers',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('class_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('teacher_id', sa.UUID(), nullable=False),
    sa.Column('teacher_role', sa.Text(), server_default=sa.text("'teacher'"), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("teacher_role = 'teacher'", name=op.f('ck_class_teachers_teacher_role')),
    sa.ForeignKeyConstraint(['class_id', 'school_id'], ['classes.id', 'classes.school_id'],
                            name=op.f('fk_class_teachers_class_school'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['teacher_id', 'school_id', 'teacher_role'],
                            ['memberships.user_id', 'memberships.school_id', 'memberships.role'],
                            name=op.f('fk_class_teachers_teacher_membership'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_class_teachers_created_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_class_teachers')),
    sa.UniqueConstraint('class_id', 'teacher_id', name='uq_class_teachers_pair')
    )
    op.create_index('ix_class_teachers_teacher', 'class_teachers', ['school_id', 'teacher_id'], unique=False)

    op.create_table('class_students',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('class_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('student_id', sa.UUID(), nullable=False),
    sa.Column('student_role', sa.Text(), server_default=sa.text("'student'"), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'active'"), nullable=False),
    sa.Column('requested_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decided_by', sa.UUID(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('added_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("student_role = 'student'", name=op.f('ck_class_students_student_role')),
    sa.CheckConstraint("status IN ('active', 'pending', 'refused', 'left')", name=op.f('ck_class_students_status')),
    sa.ForeignKeyConstraint(['class_id', 'school_id'], ['classes.id', 'classes.school_id'],
                            name=op.f('fk_class_students_class_school'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['student_id', 'school_id', 'student_role'],
                            ['memberships.user_id', 'memberships.school_id', 'memberships.role'],
                            name=op.f('fk_class_students_student_membership'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['decided_by'], ['users.id'], name=op.f('fk_class_students_decided_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['added_by'], ['users.id'], name=op.f('fk_class_students_added_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_class_students')),
    sa.UniqueConstraint('class_id', 'student_id', name='uq_class_students_pair')
    )
    op.create_index('ix_class_students_student', 'class_students', ['school_id', 'student_id'], unique=False)

    # The interface language a person chose (remembered across devices). NULL = never chosen.
    op.add_column('users', sa.Column('language', sa.Text(), nullable=True))
    op.create_check_constraint(op.f('ck_users_language'), 'users', "language IS NULL OR language IN ('en', 'fr', 'ar')")

    # Password history: a reset by a teacher or coordinator is told apart from one by an admin (new kind "staff_reset").
    op.drop_constraint(op.f('ck_password_events_kind'), 'password_events', type_='check')
    op.create_check_constraint(op.f('ck_password_events_kind'), 'password_events',
                               "kind IN ('account_created', 'admin_reset', 'staff_reset', 'own_change', 'first_sign_in_change')")


def downgrade() -> None:
    op.execute("UPDATE password_events SET kind = 'admin_reset' WHERE kind = 'staff_reset'")
    op.execute("ALTER TABLE password_events DROP CONSTRAINT IF EXISTS ck_password_events_kind")
    op.execute("ALTER TABLE password_events ADD CONSTRAINT ck_password_events_kind CHECK "
               "(kind IN ('account_created', 'admin_reset', 'own_change', 'first_sign_in_change'))")
    # IF EXISTS: this file gained the language column after 0003 was first applied on the dev DB, so an older dev DB
    # at 0003 does not have it yet and must still be able to step down cleanly.
    op.execute("ALTER TABLE users DROP CONSTRAINT IF EXISTS ck_users_language")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS language")
    op.drop_index('ix_class_students_student', table_name='class_students')
    op.drop_table('class_students')
    op.drop_index('ix_class_teachers_teacher', table_name='class_teachers')
    op.drop_table('class_teachers')
    op.drop_index('uq_classes_school_name_live', table_name='classes', postgresql_where=sa.text('archived_at IS NULL'))
    op.drop_index('ix_classes_school_id', table_name='classes')
    op.drop_table('classes')
