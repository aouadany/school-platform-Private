"""Groups inside a class, giving a teacher's course to a class / groups / students, item progress (group 7b)

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-18

Additive: four new tables and one extra key on teaching_items (id, course_id, school_id), which item_progress points at.
Nothing existing changes. Every row carries the school and points at (parent, school), so nothing can cross schools.
Down drops the four tables (and their rows: groups, who a course was given to, what students viewed or marked done).
"""
from alembic import op
import sqlalchemy as sa


revision = '0010'
down_revision = '0009'
branch_labels = None
depends_on = None


def upgrade() -> None:
    # item_progress points at (item, course, school): the item key it needs comes first.
    op.create_unique_constraint('uq_teaching_items_id_course_school', 'teaching_items', ['id', 'course_id', 'school_id'])
    op.create_table('class_groups',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('class_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('visible_to_members', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('archived_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('length(btrim(name)) BETWEEN 1 AND 80', name=op.f('ck_class_groups_name')),
    sa.ForeignKeyConstraint(['class_id', 'school_id'], ['classes.id', 'classes.school_id'], name='fk_class_groups_class_school', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_class_groups_created_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_class_groups')),
    sa.UniqueConstraint('id', 'class_id', 'school_id', name='uq_class_groups_id_class_school')
    )
    op.create_index('ix_class_groups_class', 'class_groups', ['class_id'], unique=False)
    op.create_index('uq_class_groups_class_name_live', 'class_groups', ['class_id', sa.text('lower(name)')], unique=True, postgresql_where=sa.text('archived_at IS NULL'))
    op.create_table('class_group_members',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('group_id', sa.UUID(), nullable=False),
    sa.Column('class_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('student_id', sa.UUID(), nullable=False),
    sa.Column('added_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['added_by'], ['users.id'], name=op.f('fk_class_group_members_added_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['class_id', 'student_id'], ['class_students.class_id', 'class_students.student_id'], name='fk_class_group_members_class_student', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['group_id', 'class_id', 'school_id'], ['class_groups.id', 'class_groups.class_id', 'class_groups.school_id'], name='fk_class_group_members_group', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_class_group_members')),
    sa.UniqueConstraint('group_id', 'student_id', name='uq_class_group_members_pair')
    )
    op.create_index('ix_class_group_members_student', 'class_group_members', ['school_id', 'student_id'], unique=False)
    op.create_table('course_assignments',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('class_id', sa.UUID(), nullable=False),
    sa.Column('target', sa.Text(), nullable=False),
    sa.Column('group_id', sa.UUID(), nullable=True),
    sa.Column('student_id', sa.UUID(), nullable=True),
    sa.Column('available_from', sa.DateTime(timezone=True), nullable=True),
    sa.Column('available_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('after_until', sa.Text(), server_default=sa.text("'read_only'"), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(target = 'class' AND group_id IS NULL AND student_id IS NULL) OR (target = 'group' AND group_id IS NOT NULL AND student_id IS NULL) OR (target = 'student' AND student_id IS NOT NULL AND group_id IS NULL)", name=op.f('ck_course_assignments_target_fields')),
    sa.CheckConstraint("after_until IN ('read_only', 'closed')", name=op.f('ck_course_assignments_after_until')),
    sa.CheckConstraint("target IN ('class', 'group', 'student')", name=op.f('ck_course_assignments_target')),
    sa.CheckConstraint('available_from IS NULL OR available_until IS NULL OR available_from < available_until', name=op.f('ck_course_assignments_dates')),
    sa.ForeignKeyConstraint(['class_id', 'school_id'], ['classes.id', 'classes.school_id'], name='fk_course_assignments_class_school', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['class_id', 'student_id'], ['class_students.class_id', 'class_students.student_id'], name='fk_course_assignments_class_student', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['course_id', 'school_id'], ['teaching_courses.id', 'teaching_courses.school_id'], name='fk_course_assignments_course_school', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_course_assignments_created_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['group_id', 'class_id', 'school_id'], ['class_groups.id', 'class_groups.class_id', 'class_groups.school_id'], name='fk_course_assignments_group', ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_course_assignments'))
    )
    op.create_index('ix_course_assignments_class', 'course_assignments', ['school_id', 'class_id'], unique=False)
    op.create_index('uq_course_assignments_class', 'course_assignments', ['course_id', 'class_id'], unique=True, postgresql_where=sa.text("target = 'class'"))
    op.create_index('uq_course_assignments_group', 'course_assignments', ['course_id', 'group_id'], unique=True, postgresql_where=sa.text("target = 'group'"))
    op.create_index('uq_course_assignments_student', 'course_assignments', ['course_id', 'class_id', 'student_id'], unique=True, postgresql_where=sa.text("target = 'student'"))
    op.create_table('item_progress',
    sa.Column('student_id', sa.UUID(), nullable=False),
    sa.Column('item_id', sa.UUID(), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('viewed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('done_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('override', sa.Text(), nullable=True),
    sa.Column('override_by', sa.UUID(), nullable=True),
    sa.Column('override_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("override IS NULL OR override IN ('complete', 'excused')", name=op.f('ck_item_progress_override')),
    sa.CheckConstraint('(override IS NULL) = (override_at IS NULL)', name=op.f('ck_item_progress_override_at')),
    sa.CheckConstraint('done_at IS NULL OR viewed_at IS NOT NULL', name=op.f('ck_item_progress_done_after_viewed')),
    sa.ForeignKeyConstraint(['item_id', 'course_id', 'school_id'], ['teaching_items.id', 'teaching_items.course_id', 'teaching_items.school_id'], name='fk_item_progress_item', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['override_by'], ['users.id'], name=op.f('fk_item_progress_override_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['student_id'], ['users.id'], name=op.f('fk_item_progress_student_id_users'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('student_id', 'item_id', name=op.f('pk_item_progress'))
    )
    op.create_index('ix_item_progress_course', 'item_progress', ['course_id', 'student_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_item_progress_course', table_name='item_progress')
    op.drop_table('item_progress')
    op.drop_index('uq_course_assignments_student', table_name='course_assignments', postgresql_where=sa.text("target = 'student'"))
    op.drop_index('uq_course_assignments_group', table_name='course_assignments', postgresql_where=sa.text("target = 'group'"))
    op.drop_index('uq_course_assignments_class', table_name='course_assignments', postgresql_where=sa.text("target = 'class'"))
    op.drop_index('ix_course_assignments_class', table_name='course_assignments')
    op.drop_table('course_assignments')
    op.drop_index('ix_class_group_members_student', table_name='class_group_members')
    op.drop_table('class_group_members')
    op.drop_index('uq_class_groups_class_name_live', table_name='class_groups', postgresql_where=sa.text('archived_at IS NULL'))
    op.drop_index('ix_class_groups_class', table_name='class_groups')
    op.drop_table('class_groups')
    # last: item_progress (dropped above) pointed at it
    op.drop_constraint('uq_teaching_items_id_course_school', 'teaching_items', type_='unique')
