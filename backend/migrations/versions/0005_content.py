"""content: courses, versions, grants, audit (group 5)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-09

Purely additive: five new tables (content_courses, content_versions, content_aus, content_grants, content_events); nothing existing is
changed. Five tables: courses, versions, aus (one row per cmi5 AU, which owns its launch file, launch method, moveOn and
masteryScore), grants, events. Courses, schools and versions are never deleted while referred to (RESTRICT). Down drops the five tables
(pre-production).
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('content_courses',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('cmi5_course_id', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('language', sa.Text(), nullable=True),
    sa.Column('subject', sa.Text(), nullable=True),
    sa.Column('grade', sa.Text(), nullable=True),
    sa.Column('chapter', sa.Text(), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'active'"), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active', 'retired')", name=op.f('ck_content_courses_status')),
    sa.CheckConstraint('length(cmi5_course_id) BETWEEN 1 AND 1000', name=op.f('ck_content_courses_cmi5_course_id')),
    sa.CheckConstraint('length(btrim(title)) BETWEEN 1 AND 300', name=op.f('ck_content_courses_title')),
    sa.CheckConstraint('language IS NULL OR length(language) BETWEEN 1 AND 35', name=op.f('ck_content_courses_language')),
    sa.CheckConstraint('subject IS NULL OR length(subject) BETWEEN 1 AND 120', name=op.f('ck_content_courses_subject')),
    sa.CheckConstraint('grade IS NULL OR length(grade) BETWEEN 1 AND 120', name=op.f('ck_content_courses_grade')),
    sa.CheckConstraint('chapter IS NULL OR length(chapter) BETWEEN 1 AND 120', name=op.f('ck_content_courses_chapter')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_content_courses_created_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_courses')),
    sa.UniqueConstraint('cmi5_course_id', name='uq_content_courses_cmi5_course_id')
    )

    op.create_table('content_versions',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('number', sa.Integer(), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'draft'"), nullable=False),
    sa.Column('storage_prefix', sa.Text(), nullable=False),
    sa.Column('sha256', sa.Text(), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('file_count', sa.Integer(), nullable=False),
    sa.Column('has_scorm', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('scorm_version', sa.Text(), nullable=True),
    sa.Column('au_count', sa.Integer(), nullable=False),
    sa.Column('au_ids', postgresql.ARRAY(sa.Text()), nullable=False),
    sa.Column('warnings', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'::jsonb"), nullable=False),
    sa.Column('uploaded_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('published_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('number >= 1', name=op.f('ck_content_versions_number')),
    sa.CheckConstraint("status IN ('draft', 'published', 'withdrawn')", name=op.f('ck_content_versions_status')),
    sa.CheckConstraint("sha256 ~ '^[0-9a-f]{64}$'", name=op.f('ck_content_versions_sha256')),
    sa.CheckConstraint('size_bytes >= 0', name=op.f('ck_content_versions_size_bytes')),
    sa.CheckConstraint('file_count >= 1', name=op.f('ck_content_versions_file_count')),
    sa.CheckConstraint('au_count >= 1', name=op.f('ck_content_versions_au_count')),
    sa.CheckConstraint("scorm_version IS NULL OR scorm_version IN ('1.2', '2004')", name=op.f('ck_content_versions_scorm_version')),
    sa.CheckConstraint('cardinality(au_ids) = au_count', name=op.f('ck_content_versions_au_ids_count')),
    sa.CheckConstraint('has_scorm OR scorm_version IS NULL', name=op.f('ck_content_versions_scorm_flag')),
    sa.CheckConstraint("(published_at IS NULL OR status IN ('published', 'withdrawn')) AND (status <> 'published' OR published_at IS NOT NULL)", name=op.f('ck_content_versions_published_at')),
    sa.ForeignKeyConstraint(['course_id'], ['content_courses.id'], name=op.f('fk_content_versions_course_id_content_courses'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], name=op.f('fk_content_versions_uploaded_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_versions')),
    sa.UniqueConstraint('course_id', 'number', name='uq_content_versions_course_number'),
    sa.UniqueConstraint('storage_prefix', name='uq_content_versions_storage_prefix')
    )
    op.create_index('ix_content_versions_course', 'content_versions', ['course_id'], unique=False)
    op.create_index('uq_content_versions_one_published', 'content_versions', ['course_id'], unique=True, postgresql_where=sa.text("status = 'published'"))

    op.create_table('content_aus',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('version_id', sa.UUID(), nullable=False),
    sa.Column('au_id', sa.Text(), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('launch_path', sa.Text(), nullable=False),
    sa.Column('launch_method', sa.Text(), nullable=False),
    sa.Column('move_on', sa.Text(), nullable=False),
    sa.Column('mastery_score', sa.Numeric(precision=4, scale=3), nullable=True),
    sa.Column('launch_parameters', sa.Text(), nullable=True),
    sa.Column('entitlement_key', sa.Text(), nullable=True),
    sa.Column('position', sa.Integer(), nullable=False),
    sa.CheckConstraint('position >= 1', name=op.f('ck_content_aus_position')),
    sa.CheckConstraint('length(au_id) BETWEEN 1 AND 1000', name=op.f('ck_content_aus_au_id')),
    sa.CheckConstraint('length(btrim(title)) BETWEEN 1 AND 300', name=op.f('ck_content_aus_title')),
    sa.CheckConstraint('length(launch_path) BETWEEN 1 AND 1000', name=op.f('ck_content_aus_launch_path')),
    sa.CheckConstraint("launch_method IN ('AnyWindow', 'OwnWindow')", name=op.f('ck_content_aus_launch_method')),
    sa.CheckConstraint("move_on IN ('NotApplicable', 'Passed', 'Completed', 'CompletedAndPassed', 'CompletedOrPassed')", name=op.f('ck_content_aus_move_on')),
    sa.CheckConstraint('mastery_score IS NULL OR mastery_score BETWEEN 0 AND 1', name=op.f('ck_content_aus_mastery_score')),
    sa.CheckConstraint('launch_parameters IS NULL OR length(launch_parameters) BETWEEN 1 AND 4000', name=op.f('ck_content_aus_launch_parameters')),
    sa.CheckConstraint('entitlement_key IS NULL OR length(entitlement_key) BETWEEN 1 AND 1000', name=op.f('ck_content_aus_entitlement_key')),
    sa.ForeignKeyConstraint(['version_id'], ['content_versions.id'], name=op.f('fk_content_aus_version_id_content_versions'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_aus')),
    sa.UniqueConstraint('version_id', 'au_id', name='uq_content_aus_version_au'),
    sa.UniqueConstraint('version_id', 'position', name='uq_content_aus_version_position')
    )

    op.create_table('content_grants',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('starts_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('ends_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('status', sa.Text(), server_default=sa.text("'active'"), nullable=False),
    sa.Column('granted_by', sa.UUID(), nullable=True),
    sa.Column('revoked_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("status IN ('active', 'revoked')", name=op.f('ck_content_grants_status')),
    sa.CheckConstraint('ends_at IS NULL OR ends_at > starts_at', name=op.f('ck_content_grants_period')),
    sa.CheckConstraint("(status = 'active' AND revoked_at IS NULL) OR (status = 'revoked' AND revoked_at IS NOT NULL)", name=op.f('ck_content_grants_revoked_at')),
    sa.ForeignKeyConstraint(['course_id'], ['content_courses.id'], name=op.f('fk_content_grants_course_id_content_courses'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['granted_by'], ['users.id'], name=op.f('fk_content_grants_granted_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['revoked_by'], ['users.id'], name=op.f('fk_content_grants_revoked_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], name=op.f('fk_content_grants_school_id_schools'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_grants'))
    )
    op.create_index('ix_content_grants_school', 'content_grants', ['school_id'], unique=False)
    op.create_index('uq_content_grants_one_active', 'content_grants', ['course_id', 'school_id'], unique=True, postgresql_where=sa.text("status = 'active'"))

    op.create_table('content_events',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('version_id', sa.UUID(), nullable=True),
    sa.Column('school_id', sa.UUID(), nullable=True),
    sa.Column('actor_id', sa.UUID(), nullable=True),
    sa.Column('action', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened')", name=op.f('ck_content_events_action')),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name=op.f('fk_content_events_actor_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['course_id'], ['content_courses.id'], name=op.f('fk_content_events_course_id_content_courses'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], name=op.f('fk_content_events_school_id_schools'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['version_id'], ['content_versions.id'], name=op.f('fk_content_events_version_id_content_versions'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_events'))
    )
    op.create_index('ix_content_events_course', 'content_events', ['course_id', 'created_at'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_content_events_course', table_name='content_events')
    op.drop_table('content_events')
    op.drop_index('uq_content_grants_one_active', table_name='content_grants', postgresql_where=sa.text("status = 'active'"))
    op.drop_index('ix_content_grants_school', table_name='content_grants')
    op.drop_table('content_grants')
    op.drop_table('content_aus')
    op.drop_index('uq_content_versions_one_published', table_name='content_versions', postgresql_where=sa.text("status = 'published'"))
    op.drop_index('ix_content_versions_course', table_name='content_versions')
    op.drop_table('content_versions')
    op.drop_table('content_courses')
