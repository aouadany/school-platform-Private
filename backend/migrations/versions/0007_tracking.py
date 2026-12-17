"""tracking: cmi5 registrations, launches, progress (group 6)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-17

Additive: a random ``tracking_id`` on users (filled for every existing person by the column default, unique), one more
history action on content_events (``test_launched``), and five new tables (cmi5_registrations, cmi5_launches,
progress_aus, progress_courses, cmi5_refusals). No existing value is changed. Down drops the five tables and the column,
deletes the history rows with the new action, and restores the old CHECK (pre-production).
Plan: docs/GROUP-6-PLAN.md section 3.
"""
from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

OLD_ACTIONS = ("action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened',"
               " 'seats_changed', 'licences_changed')")
NEW_ACTIONS = ("action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened',"
               " 'seats_changed', 'licences_changed', 'test_launched')")


def upgrade() -> None:
    # A volatile default is computed per row: every existing person gets their own random id.
    op.add_column('users', sa.Column('tracking_id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False))
    op.create_unique_constraint(op.f('uq_users_tracking_id'), 'users', ['tracking_id'])

    op.drop_constraint(op.f('ck_content_events_action'), 'content_events', type_='check')
    op.create_check_constraint(op.f('ck_content_events_action'), 'content_events', NEW_ACTIONS)

    op.create_table('cmi5_registrations',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('course_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=True),
    sa.Column('is_test', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('is_test OR school_id IS NOT NULL', name=op.f('ck_cmi5_registrations_real_has_school')),
    sa.CheckConstraint('ended_at IS NULL OR is_test', name=op.f('ck_cmi5_registrations_only_tests_end')),
    sa.CheckConstraint('ended_at IS NULL OR ended_at >= created_at', name=op.f('ck_cmi5_registrations_period')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_cmi5_registrations_user_id_users'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['course_id'], ['content_courses.id'], name=op.f('fk_cmi5_registrations_course_id_content_courses'),
                            ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], name=op.f('fk_cmi5_registrations_school_id_schools'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cmi5_registrations'))
    )
    op.create_index('ix_cmi5_registrations_course_school', 'cmi5_registrations', ['course_id', 'school_id'], unique=False)
    op.create_index('uq_cmi5_registrations_real', 'cmi5_registrations', ['user_id', 'course_id'], unique=True,
                    postgresql_where=sa.text('NOT is_test'))
    op.create_index('uq_cmi5_registrations_open_test', 'cmi5_registrations', ['user_id', 'course_id'], unique=True,
                    postgresql_where=sa.text('is_test AND ended_at IS NULL'))

    op.create_table('cmi5_launches',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('registration_id', sa.UUID(), nullable=False),
    sa.Column('version_id', sa.UUID(), nullable=False),
    sa.Column('au_row_id', sa.UUID(), nullable=False),
    sa.Column('launch_mode', sa.Text(), nullable=False),
    sa.Column('fetch_hash', sa.Text(), nullable=False),
    sa.Column('token_hash', sa.Text(), nullable=True),
    sa.Column('fetch_used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('launched_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('initialized_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('terminated_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('abandoned_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("launch_mode IN ('Normal', 'Browse', 'Review')", name=op.f('ck_cmi5_launches_launch_mode')),
    sa.CheckConstraint('expires_at > launched_at', name=op.f('ck_cmi5_launches_expiry')),
    sa.CheckConstraint('(fetch_used_at IS NULL) = (token_hash IS NULL)', name=op.f('ck_cmi5_launches_token_after_fetch')),
    sa.CheckConstraint('initialized_at IS NULL OR fetch_used_at IS NOT NULL', name=op.f('ck_cmi5_launches_initialized_after_fetch')),
    sa.CheckConstraint('terminated_at IS NULL OR initialized_at IS NOT NULL',
                       name=op.f('ck_cmi5_launches_terminated_after_initialized')),
    sa.CheckConstraint('terminated_at IS NULL OR abandoned_at IS NULL', name=op.f('ck_cmi5_launches_one_ending')),
    sa.ForeignKeyConstraint(['registration_id'], ['cmi5_registrations.id'],
                            name=op.f('fk_cmi5_launches_registration_id_cmi5_registrations'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['version_id'], ['content_versions.id'], name=op.f('fk_cmi5_launches_version_id_content_versions'),
                            ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['au_row_id'], ['content_aus.id'], name=op.f('fk_cmi5_launches_au_row_id_content_aus'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cmi5_launches')),
    sa.UniqueConstraint('fetch_hash', name='uq_cmi5_launches_fetch_hash'),
    sa.UniqueConstraint('token_hash', name='uq_cmi5_launches_token_hash')
    )
    op.create_index('ix_cmi5_launches_registration', 'cmi5_launches', ['registration_id', 'launched_at'], unique=False)

    op.create_table('progress_aus',
    sa.Column('registration_id', sa.UUID(), nullable=False),
    sa.Column('au_iri', sa.Text(), nullable=False),
    sa.Column('first_launched_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('last_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('passed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('failed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('satisfied_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('score_scaled', sa.Numeric(precision=5, scale=4), nullable=True),
    sa.Column('seconds_spent', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.CheckConstraint('score_scaled IS NULL OR score_scaled BETWEEN -1 AND 1', name=op.f('ck_progress_aus_score')),
    sa.CheckConstraint('seconds_spent >= 0', name=op.f('ck_progress_aus_seconds')),
    sa.CheckConstraint('satisfied_at IS NULL OR satisfied_at >= first_launched_at', name=op.f('ck_progress_aus_satisfied_after_launch')),
    sa.ForeignKeyConstraint(['registration_id'], ['cmi5_registrations.id'],
                            name=op.f('fk_progress_aus_registration_id_cmi5_registrations'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('registration_id', 'au_iri', name=op.f('pk_progress_aus'))
    )

    op.create_table('progress_courses',
    sa.Column('registration_id', sa.UUID(), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'not_started'"), nullable=False),
    sa.Column('satisfied_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('aus_satisfied', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('aus_counted', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('seconds_spent', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('last_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('not_started', 'in_progress', 'completed', 'passed', 'failed')", name=op.f('ck_progress_courses_status')),
    sa.CheckConstraint('aus_satisfied >= 0 AND aus_counted >= 0 AND aus_satisfied <= aus_counted', name=op.f('ck_progress_courses_counts')),
    sa.CheckConstraint('seconds_spent >= 0', name=op.f('ck_progress_courses_seconds')),
    sa.CheckConstraint("(satisfied_at IS NULL) OR status IN ('completed', 'passed')", name=op.f('ck_progress_courses_satisfied_status')),
    sa.ForeignKeyConstraint(['registration_id'], ['cmi5_registrations.id'],
                            name=op.f('fk_progress_courses_registration_id_cmi5_registrations'), ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('registration_id', name=op.f('pk_progress_courses'))
    )

    op.create_table('cmi5_refusals',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('version_id', sa.UUID(), nullable=False),
    sa.Column('au_iri', sa.Text(), nullable=False),
    sa.Column('rule', sa.Text(), nullable=False),
    sa.Column('count', sa.Integer(), server_default=sa.text('1'), nullable=False),
    sa.Column('first_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_seen_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("rule ~ '^[a-z][a-z0-9_]{0,39}$'", name=op.f('ck_cmi5_refusals_rule')),
    sa.CheckConstraint('count >= 1', name=op.f('ck_cmi5_refusals_count')),
    sa.CheckConstraint('last_seen_at >= first_seen_at', name=op.f('ck_cmi5_refusals_seen')),
    sa.ForeignKeyConstraint(['version_id'], ['content_versions.id'], name=op.f('fk_cmi5_refusals_version_id_content_versions'),
                            ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_cmi5_refusals')),
    sa.UniqueConstraint('version_id', 'au_iri', 'rule', name='uq_cmi5_refusals_version_au_rule')
    )


def downgrade() -> None:
    op.drop_table('cmi5_refusals')
    op.drop_table('progress_courses')
    op.drop_table('progress_aus')
    op.drop_table('cmi5_launches')
    op.drop_table('cmi5_registrations')
    op.execute("DELETE FROM content_events WHERE action = 'test_launched'")
    op.drop_constraint(op.f('ck_content_events_action'), 'content_events', type_='check')
    op.create_check_constraint(op.f('ck_content_events_action'), 'content_events', OLD_ACTIONS)
    op.drop_constraint(op.f('uq_users_tracking_id'), 'users', type_='unique')
    op.drop_column('users', 'tracking_id')
