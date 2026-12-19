"""A school switch for HTML blocks in teachers' pages (group 8a)

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-19

Additive: one column on schools, true for every school (owner's answer to GROUP-8-PLAN question 4: on by default, the
school admin can turn it off). Down drops the column.
"""
from alembic import op
import sqlalchemy as sa


revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('schools', sa.Column('html_blocks_enabled', sa.Boolean(), server_default=sa.text('true'), nullable=False))


def downgrade() -> None:
    op.drop_column('schools', 'html_blocks_enabled')
