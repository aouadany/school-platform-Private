"""join codes and join events (group 4b)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-08

Purely additive: two new tables (class_codes, join_events); nothing existing is changed. The 'pending' and 'refused'
statuses of class_students already exist in 0003. Down drops the two tables (codes and the join history are lost,
pre-production).
"""
from alembic import op
import sqlalchemy as sa


revision = '0004'
down_revision = '0003'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('class_codes',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('class_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('max_uses', sa.Integer(), nullable=True),
    sa.Column('uses', sa.Integer(), server_default=sa.text('0'), nullable=False),
    sa.Column('status', sa.Text(), server_default=sa.text("'active'"), nullable=False),
    sa.Column('created_by', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status IN ('active', 'revoked')", name=op.f('ck_class_codes_status')),
    sa.CheckConstraint("code ~ '^[ABCDEFGHJKMNPQRSTUVWXYZ23456789]{8}$'", name=op.f('ck_class_codes_code_format')),
    sa.CheckConstraint('max_uses IS NULL OR max_uses BETWEEN 1 AND 1000', name=op.f('ck_class_codes_max_uses')),
    sa.CheckConstraint('uses >= 0', name=op.f('ck_class_codes_uses')),
    sa.ForeignKeyConstraint(['class_id', 'school_id'], ['classes.id', 'classes.school_id'], name='fk_class_codes_class_school', ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_class_codes_created_by_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_class_codes')),
    sa.UniqueConstraint('code', name=op.f('uq_class_codes_code'))
    )
    op.create_index('ix_class_codes_class', 'class_codes', ['class_id'], unique=False)

    op.create_table('join_events',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('class_id', sa.UUID(), nullable=False),
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('student_id', sa.UUID(), nullable=False),
    sa.Column('code_id', sa.UUID(), nullable=True),
    sa.Column('action', sa.Text(), nullable=False),
    sa.Column('actor_id', sa.UUID(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action IN ('requested', 'approved', 'refused', 'withdrawn')", name=op.f('ck_join_events_action')),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name=op.f('fk_join_events_actor_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['class_id', 'school_id'], ['classes.id', 'classes.school_id'], name='fk_join_events_class_school', ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['code_id'], ['class_codes.id'], name=op.f('fk_join_events_code_id_class_codes'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['student_id'], ['users.id'], name=op.f('fk_join_events_student_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_join_events'))
    )
    op.create_index('ix_join_events_class', 'join_events', ['class_id'], unique=False)
    op.create_index('ix_join_events_student', 'join_events', ['school_id', 'student_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_join_events_student', table_name='join_events')
    op.drop_index('ix_join_events_class', table_name='join_events')
    op.drop_table('join_events')
    op.drop_index('ix_class_codes_class', table_name='class_codes')
    op.drop_table('class_codes')
