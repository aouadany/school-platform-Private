"""cmi5 conformance found by the ADL test suite (group 6c)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-17

Additive, four columns with defaults; no existing value is changed:
- content_versions.blocks: the course's blocks and the AUs inside each (the platform says when a block is satisfied).
- cmi5_launches.prefs_read_at: when the lesson read its learner preferences (cmi5 11.0: "initialized" comes after).
- cmi5_launches.defined_verbs: the cmi5 verbs already used in this session (cmi5 9.3.0: each once per session).
- progress_courses.blocks_satisfied: the blocks already announced as satisfied for this registration (each once).
Down drops the four columns.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('content_versions', sa.Column('blocks', postgresql.JSONB(), server_default=sa.text("'[]'::jsonb"), nullable=False))
    op.add_column('cmi5_launches', sa.Column('prefs_read_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('cmi5_launches', sa.Column('defined_verbs', postgresql.ARRAY(sa.Text()), server_default=sa.text("'{}'::text[]"),
                                             nullable=False))
    op.add_column('progress_courses', sa.Column('blocks_satisfied', postgresql.ARRAY(sa.Text()),
                                                server_default=sa.text("'{}'::text[]"), nullable=False))


def downgrade() -> None:
    op.drop_column('progress_courses', 'blocks_satisfied')
    op.drop_column('cmi5_launches', 'defined_verbs')
    op.drop_column('cmi5_launches', 'prefs_read_at')
    op.drop_column('content_versions', 'blocks')
