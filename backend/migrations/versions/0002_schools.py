"""schools: schools, school_assets, membership_events; memberships belong to a school

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06

Group 3. WHAT THIS DOES TO EXISTING DATA: group 2 memberships had no school ("pending"). A membership must now belong
to a school, so the school-less ones are DELETED here (the accounts stay, shown as "No role yet"; give them a role again
with "Edit roles" once the school exists). Pre-production only: nothing real is lost.
"""
from alembic import op
import sqlalchemy as sa


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('schools',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('name', sa.Text(), nullable=False),
    sa.Column('slug', sa.Text(), nullable=True),
    sa.Column('active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('arabic_enabled', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('brand_color', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("brand_color IS NULL OR brand_color ~ '^#[0-9a-f]{6}$'", name=op.f('ck_schools_brand_color')),
    sa.CheckConstraint("slug IS NULL OR slug ~ '^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$'", name=op.f('ck_schools_slug')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_schools'))
    )
    op.create_index('uq_schools_slug_lower', 'schools', [sa.text('lower(slug)')], unique=True, postgresql_where=sa.text('slug IS NOT NULL'))
    op.create_table('school_assets',
    sa.Column('school_id', sa.UUID(), nullable=False),
    sa.Column('kind', sa.Text(), nullable=False),
    sa.Column('content_type', sa.Text(), nullable=False),
    sa.Column('data', sa.LargeBinary(), nullable=False),
    sa.Column('width', sa.Integer(), nullable=False),
    sa.Column('height', sa.Integer(), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("kind IN ('logo', 'favicon', 'sign_in_image')", name=op.f('ck_school_assets_kind')),
    sa.CheckConstraint("content_type IN ('image/png', 'image/webp')", name=op.f('ck_school_assets_content_type')),
    sa.CheckConstraint("octet_length(data) <= 2097152", name=op.f('ck_school_assets_data_size')),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], name=op.f('fk_school_assets_school_id_schools'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('school_id', 'kind', name=op.f('pk_school_assets'))
    )
    op.create_table('membership_events',
    sa.Column('id', sa.UUID(), server_default=sa.text('gen_random_uuid()'), nullable=False),
    sa.Column('actor_id', sa.UUID(), nullable=True),
    sa.Column('user_id', sa.UUID(), nullable=True),
    sa.Column('school_id', sa.UUID(), nullable=True),
    sa.Column('role', sa.Text(), nullable=False),
    sa.Column('action', sa.Text(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("action IN ('added', 'removed')", name=op.f('ck_membership_events_action')),
    sa.CheckConstraint("role IN ('school_admin', 'coordinator', 'teacher', 'student')", name=op.f('ck_membership_events_role')),
    sa.ForeignKeyConstraint(['actor_id'], ['users.id'], name=op.f('fk_membership_events_actor_id_users'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['school_id'], ['schools.id'], name=op.f('fk_membership_events_school_id_schools'), ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_membership_events_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_membership_events'))
    )
    op.create_index('ix_membership_events_school_id', 'membership_events', ['school_id'], unique=False)
    op.create_index('ix_membership_events_user_id', 'membership_events', ['user_id'], unique=False)

    op.add_column('users', sa.Column('parent_account', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    # Anyone who already has a linked child counts as created-as-parent.
    op.execute("UPDATE users SET parent_account = true WHERE id IN (SELECT parent_id FROM parent_links)")
    op.add_column('users', sa.Column('home_school_id', sa.UUID(), nullable=True))
    op.create_foreign_key(op.f('fk_users_home_school_id_schools'), 'users', 'schools', ['home_school_id'], ['id'], ondelete='SET NULL')
    op.create_index('ix_users_home_school_id', 'users', ['home_school_id'], unique=False)

    # Group 2 "pending" memberships have no school: remove them (see the note at the top).
    op.execute("DELETE FROM memberships WHERE school_id IS NULL")
    op.alter_column('memberships', 'school_id', existing_type=sa.UUID(), nullable=False)
    op.create_foreign_key(op.f('fk_memberships_school_id_schools'), 'memberships', 'schools', ['school_id'], ['id'], ondelete='RESTRICT')
    # The old unique treated an empty school as one value; now a plain unique is enough.
    op.drop_constraint('uq_memberships_user_school_role', 'memberships', type_='unique')
    op.create_unique_constraint('uq_memberships_user_school_role', 'memberships', ['user_id', 'school_id', 'role'])
    op.create_index('ix_memberships_school_id', 'memberships', ['school_id'], unique=False)


def downgrade() -> None:
    op.drop_index('ix_memberships_school_id', table_name='memberships')
    op.drop_constraint('uq_memberships_user_school_role', 'memberships', type_='unique')
    op.create_unique_constraint('uq_memberships_user_school_role', 'memberships', ['user_id', 'school_id', 'role'],
                                postgresql_nulls_not_distinct=True)
    op.drop_constraint(op.f('fk_memberships_school_id_schools'), 'memberships', type_='foreignkey')
    op.alter_column('memberships', 'school_id', existing_type=sa.UUID(), nullable=True)
    op.drop_index('ix_users_home_school_id', table_name='users')
    op.drop_constraint(op.f('fk_users_home_school_id_schools'), 'users', type_='foreignkey')
    op.drop_column('users', 'home_school_id')
    op.drop_column('users', 'parent_account')
    op.drop_index('ix_membership_events_user_id', table_name='membership_events')
    op.drop_index('ix_membership_events_school_id', table_name='membership_events')
    op.drop_table('membership_events')
    op.drop_table('school_assets')
    op.drop_index('uq_schools_slug_lower', table_name='schools', postgresql_where=sa.text('slug IS NOT NULL'))
    op.drop_table('schools')
