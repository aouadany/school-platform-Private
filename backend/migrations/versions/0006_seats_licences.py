"""seats and licences (group 5d)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-17

Additive: two nullable columns on content_grants (student_seats, teacher_seats: empty = unlimited) with CHECKs, a unique
(id, school_id) on content_grants, two more history actions on content_events, and three new tables
(content_class_licences, content_licence_notices, content_licences). No existing row is changed. Down drops the three
tables and the columns, deletes the history rows with the two new actions, and restores the old CHECK (pre-production).
Plan: docs/GROUP-5-PLAN.md section 12.
"""
from alembic import op
import sqlalchemy as sa


revision = '0006'
down_revision = '0005'
branch_labels = None
depends_on = None

OLD_ACTIONS = "action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened')"
NEW_ACTIONS = ("action IN ('uploaded', 'published', 'withdrawn', 'granted', 'grant_changed', 'revoked', 'preview_opened',"
               " 'seats_changed', 'licences_changed')")


def upgrade() -> None:
    op.add_column('content_grants', sa.Column('student_seats', sa.Integer(), nullable=True))
    op.add_column('content_grants', sa.Column('teacher_seats', sa.Integer(), nullable=True))
    op.create_check_constraint(op.f('ck_content_grants_student_seats'), 'content_grants',
                               'student_seats IS NULL OR student_seats BETWEEN 0 AND 100000')
    op.create_check_constraint(op.f('ck_content_grants_teacher_seats'), 'content_grants',
                               'teacher_seats IS NULL OR teacher_seats BETWEEN 0 AND 100000')
    op.create_unique_constraint('uq_content_grants_id_school', 'content_grants', ['id', 'school_id'])

    op.drop_constraint(op.f('ck_content_events_action'), 'content_events', type_='check')
    op.create_check_constraint(op.f('ck_content_events_action'), 'content_events', NEW_ACTIONS)

    op.create_table('content_class_licences',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('grant_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('class_id', sa.UUID(), nullable=False),
    sa.Column('started_by', sa.UUID(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('ended_by', sa.UUID(), nullable=True),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint('ended_at IS NULL OR ended_at >= started_at', name=op.f('ck_content_class_licences_period')),
    sa.ForeignKeyConstraint(['grant_id', 'school_id'], ['content_grants.id', 'content_grants.school_id'],
                            name='fk_content_class_licences_grant_school', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['class_id', 'school_id'], ['classes.id', 'classes.school_id'],
                            name='fk_content_class_licences_class_school', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['started_by'], ['users.id'], name=op.f('fk_content_class_licences_started_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['ended_by'], ['users.id'], name=op.f('fk_content_class_licences_ended_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_class_licences'))
    )
    op.create_index('ix_content_class_licences_class', 'content_class_licences', ['class_id'], unique=False)
    op.create_index('uq_content_class_licences_one_on', 'content_class_licences', ['grant_id', 'class_id'], unique=True,
                    postgresql_where=sa.text('ended_at IS NULL'))

    op.create_table('content_licence_notices',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('grant_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.Text(), server_default=sa.text("'seats_reduced'"), nullable=False),
    sa.Column('student_count', sa.Integer(), nullable=False),
    sa.Column('teacher_count', sa.Integer(), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('dismissed_by', sa.UUID(), nullable=True),
    sa.Column('dismissed_at', sa.DateTime(timezone=True), nullable=True),
    sa.CheckConstraint("kind IN ('seats_reduced')", name=op.f('ck_content_licence_notices_kind')),
    sa.CheckConstraint('student_count >= 0 AND teacher_count >= 0', name=op.f('ck_content_licence_notices_counts')),
    sa.ForeignKeyConstraint(['grant_id', 'school_id'], ['content_grants.id', 'content_grants.school_id'],
                            name='fk_content_licence_notices_grant_school', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_content_licence_notices_created_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['dismissed_by'], ['users.id'], name=op.f('fk_content_licence_notices_dismissed_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_licence_notices'))
    )
    op.create_index('ix_content_licence_notices_open', 'content_licence_notices', ['school_id'], unique=False,
                    postgresql_where=sa.text('dismissed_at IS NULL'))

    op.create_table('content_licences',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('grant_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('user_id', sa.UUID(), nullable=False),
    sa.Column('role', sa.Text(), nullable=False),
    sa.Column('source', sa.Text(), nullable=False),
    sa.Column('class_licence_id', sa.UUID(), nullable=True),
    sa.Column('state', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('given_by', sa.UUID(), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ended_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('ended_reason', sa.Text(), nullable=True),
    sa.Column('ended_by', sa.UUID(), nullable=True),
    sa.Column('notice_id', sa.UUID(), nullable=True),
    sa.CheckConstraint("role IN ('student', 'teacher')", name=op.f('ck_content_licences_role')),
    sa.CheckConstraint("source IN ('person', 'class')", name=op.f('ck_content_licences_source')),
    sa.CheckConstraint("state IN ('live', 'waiting', 'ended')", name=op.f('ck_content_licences_state')),
    sa.CheckConstraint("ended_reason IS NULL OR ended_reason IN "
                       "('revoked', 'left_class', 'class_licence_off', 'grant_revoked', 'seats_reduced', 'replaced')",
                       name=op.f('ck_content_licences_ended_reason')),
    sa.CheckConstraint("(source = 'class') = (class_licence_id IS NOT NULL)", name=op.f('ck_content_licences_class_source')),
    sa.CheckConstraint("role = 'student' OR source = 'person'", name=op.f('ck_content_licences_teacher_by_hand')),
    sa.CheckConstraint("(state = 'live' AND started_at IS NOT NULL AND ended_at IS NULL AND ended_reason IS NULL)"
                       " OR (state = 'waiting' AND source = 'class' AND started_at IS NULL AND ended_at IS NULL AND ended_reason IS NULL)"
                       " OR (state = 'ended' AND ended_at IS NOT NULL AND ended_reason IS NOT NULL)",
                       name=op.f('ck_content_licences_state_fields')),
    sa.ForeignKeyConstraint(['grant_id', 'school_id'], ['content_grants.id', 'content_grants.school_id'],
                            name='fk_content_licences_grant_school', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['user_id', 'school_id', 'role'], ['memberships.user_id', 'memberships.school_id', 'memberships.role'],
                            name='fk_content_licences_user_membership', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['class_licence_id'], ['content_class_licences.id'],
                            name=op.f('fk_content_licences_class_licence_id_content_class_licences'), ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['notice_id'], ['content_licence_notices.id'],
                            name=op.f('fk_content_licences_notice_id_content_licence_notices'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['given_by'], ['users.id'], name=op.f('fk_content_licences_given_by_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['ended_by'], ['users.id'], name=op.f('fk_content_licences_ended_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_content_licences'))
    )
    op.create_index('ix_content_licences_grant_state', 'content_licences', ['grant_id', 'state', 'created_at'], unique=False)
    op.create_index('ix_content_licences_person', 'content_licences', ['school_id', 'user_id'], unique=False)
    op.create_index('ix_content_licences_class_licence', 'content_licences', ['class_licence_id'], unique=False)
    op.create_index('ix_content_licences_notice', 'content_licences', ['notice_id'], unique=False)
    op.create_index('uq_content_licences_one_open', 'content_licences', ['grant_id', 'user_id'], unique=True,
                    postgresql_where=sa.text("state <> 'ended'"))


def downgrade() -> None:
    op.drop_table('content_licences')
    op.drop_table('content_licence_notices')
    op.drop_table('content_class_licences')
    op.execute("DELETE FROM content_events WHERE action IN ('seats_changed', 'licences_changed')")
    op.drop_constraint(op.f('ck_content_events_action'), 'content_events', type_='check')
    op.create_check_constraint(op.f('ck_content_events_action'), 'content_events', OLD_ACTIONS)
    op.drop_constraint('uq_content_grants_id_school', 'content_grants', type_='unique')
    op.drop_constraint(op.f('ck_content_grants_teacher_seats'), 'content_grants', type_='check')
    op.drop_constraint(op.f('ck_content_grants_student_seats'), 'content_grants', type_='check')
    op.drop_column('content_grants', 'teacher_seats')
    op.drop_column('content_grants', 'student_seats')
