"""The teacher's own courses (group 7a): courses, co-editors, sections, items, files

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-18

Additive: five new tables, nothing existing changes. Every child row carries the school and points at (parent, school),
so nothing can cross schools; co-editors are checked against memberships with the role 'teacher' (like class_teachers).
Down drops the five tables (and their rows: the teachers' courses).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('teaching_courses',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('language', sa.Text(), server_default=sa.text("'en'"), nullable=False),
    sa.Column('state', sa.Text(), server_default=sa.text("'draft'"), nullable=False),
    sa.Column('first_published_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('author_id', sa.UUID(), nullable=True),
    sa.Column('copied_from', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("language IN ('en', 'fr', 'ar')", name=op.f('ck_teaching_courses_language')),
    sa.CheckConstraint("state IN ('draft', 'published', 'hidden')", name=op.f('ck_teaching_courses_state')),
    sa.CheckConstraint('description IS NULL OR length(description) <= 2000', name=op.f('ck_teaching_courses_description')),
    sa.CheckConstraint('length(btrim(title)) BETWEEN 1 AND 200', name=op.f('ck_teaching_courses_title')),
    sa.ForeignKeyConstraint(['author_id'], ['users.id'], name=op.f('fk_teaching_courses_author_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['copied_from'], ['teaching_courses.id'], name=op.f('fk_teaching_courses_copied_from_teaching_courses'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], name=op.f('fk_teaching_courses_school_id_schools'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_teaching_courses')),
    sa.UniqueConstraint('id', 'school_id', name='uq_teaching_courses_id_school')
    )
    op.create_index('ix_teaching_courses_school', 'teaching_courses', ['school_id'], unique=False)
    op.create_table('teaching_course_editors',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('teacher_id', sa.UUID(), nullable=False),
    sa.Column('teacher_role', sa.Text(), server_default=sa.text("'teacher'"), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("teacher_role = 'teacher'", name=op.f('ck_teaching_course_editors_teacher_role')),
    sa.ForeignKeyConstraint(['course_id', 'school_id'], ['teaching_courses.id', 'teaching_courses.school_id'], name='fk_teaching_course_editors_course_school', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_teaching_course_editors_created_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['teacher_id', 'school_id', 'teacher_role'], ['memberships.user_id', 'memberships.school_id', 'memberships.role'], name='fk_teaching_course_editors_teacher_membership', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_teaching_course_editors')),
    sa.UniqueConstraint('course_id', 'teacher_id', name='uq_teaching_course_editors_pair')
    )
    op.create_index('ix_teaching_course_editors_teacher', 'teaching_course_editors', ['school_id', 'teacher_id'], unique=False)
    op.create_table('teaching_files',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('storage_key', sa.Text(), nullable=False),
    sa.Column('ext', sa.Text(), nullable=False),
    sa.Column('size', sa.BigInteger(), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('file', 'image')", name=op.f('ck_teaching_files_kind')),
    sa.CheckConstraint('length(name) BETWEEN 1 AND 200', name=op.f('ck_teaching_files_name')),
    sa.CheckConstraint('size > 0', name=op.f('ck_teaching_files_size')),
    sa.ForeignKeyConstraint(['course_id', 'school_id'], ['teaching_courses.id', 'teaching_courses.school_id'], name='fk_teaching_files_course_school', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_teaching_files_created_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_teaching_files')),
    sa.UniqueConstraint('storage_key', name='uq_teaching_files_storage_key')
    )
    op.create_index('ix_teaching_files_course', 'teaching_files', ['course_id'], unique=False)
    op.create_table('teaching_sections',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('state', sa.Text(), server_default=sa.text("'draft'"), nullable=False),
    sa.Column('available_from', sa.DateTime(timezone=True), nullable=True),
    sa.Column('available_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('in_order', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('conditions', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("state IN ('draft', 'published', 'hidden')", name=op.f('ck_teaching_sections_state')),
    sa.CheckConstraint('available_from IS NULL OR available_until IS NULL OR available_from < available_until', name=op.f('ck_teaching_sections_dates')),
    sa.CheckConstraint('length(btrim(title)) BETWEEN 1 AND 200', name=op.f('ck_teaching_sections_title')),
    sa.CheckConstraint('position >= 0', name=op.f('ck_teaching_sections_position')),
    sa.ForeignKeyConstraint(['course_id', 'school_id'], ['teaching_courses.id', 'teaching_courses.school_id'], name='fk_teaching_sections_course_school', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_teaching_sections')),
    sa.UniqueConstraint('id', 'course_id', 'school_id', name='uq_teaching_sections_id_course_school')
    )
    op.create_index('ix_teaching_sections_course', 'teaching_sections', ['course_id', 'position'], unique=False)
    op.create_table('teaching_items',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('section_id', sa.UUID(), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('state', sa.Text(), server_default=sa.text("'draft'"), nullable=False),
    sa.Column('available_from', sa.DateTime(timezone=True), nullable=True),
    sa.Column('available_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('completion_rule', sa.Text(), nullable=True),
    sa.Column('conditions', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('hide_when_locked', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('payload', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'{}'::jsonb"), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('page', 'file', 'link', 'lesson')", name=op.f('ck_teaching_items_kind')),
    sa.CheckConstraint("state IN ('draft', 'published', 'hidden')", name=op.f('ck_teaching_items_state')),
    sa.CheckConstraint('available_from IS NULL OR available_until IS NULL OR available_from < available_until', name=op.f('ck_teaching_items_dates')),
    sa.CheckConstraint('length(btrim(title)) BETWEEN 1 AND 200', name=op.f('ck_teaching_items_title')),
    sa.CheckConstraint('position >= 0', name=op.f('ck_teaching_items_position')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_teaching_items_created_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['section_id', 'course_id', 'school_id'], ['teaching_sections.id', 'teaching_sections.course_id', 'teaching_sections.school_id'], name='fk_teaching_items_section_course_school', ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_teaching_items'))
    )
    op.create_index('ix_teaching_items_course', 'teaching_items', ['course_id'], unique=False)
    op.create_index('ix_teaching_items_section', 'teaching_items', ['section_id', 'position'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_teaching_items_section', table_name='teaching_items')
    op.drop_index('ix_teaching_items_course', table_name='teaching_items')
    op.drop_table('teaching_items')
    op.drop_index('ix_teaching_sections_course', table_name='teaching_sections')
    op.drop_table('teaching_sections')
    op.drop_index('ix_teaching_files_course', table_name='teaching_files')
    op.drop_table('teaching_files')
    op.drop_index('ix_teaching_course_editors_teacher', table_name='teaching_course_editors')
    op.drop_table('teaching_course_editors')
    op.drop_index('ix_teaching_courses_school', table_name='teaching_courses')
    op.drop_table('teaching_courses')
