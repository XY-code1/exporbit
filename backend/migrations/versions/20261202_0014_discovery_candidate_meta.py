"""add community-signal metadata to discovery candidates

Revision ID: 20261202_0014
Revises: 20261202_0013

`meta` carries display-only community signals (voteup / comments / authority /
content type). It never participates in evidence judgement.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261202_0014"
down_revision = "20261202_0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("discovery_candidates", sa.Column("meta", postgresql.JSONB(), server_default="{}", nullable=False))


def downgrade() -> None:
    op.drop_column("discovery_candidates", "meta")
