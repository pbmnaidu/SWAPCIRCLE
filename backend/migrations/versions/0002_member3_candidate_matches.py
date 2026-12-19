"""Add Member 3 candidate_matches and dismissed_matches tables.

Revision ID: 0002_member3_candidate_matches
Revises: 0001_initial_schema
Create Date: 2026-12-19
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_member3_candidate_matches"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "candidate_matches",
        sa.Column("match_id", sa.String(length=36), primary_key=True),
        sa.Column("cycle_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("exchange_type", sa.String(length=32), nullable=False),
        sa.Column("participant_count", sa.Integer(), nullable=False),
        sa.Column("participant_ids", sa.JSON(), nullable=False),
        sa.Column("item_ids", sa.JSON(), nullable=False),
        sa.Column("edges_json", sa.JSON(), nullable=False),
        sa.Column("hops_json", sa.JSON(), nullable=False),
        sa.Column("compatibility_score", sa.Float(), nullable=False),
        sa.Column("score_breakdown_json", sa.JSON(), nullable=False),
        sa.Column("reasons_json", sa.JSON(), nullable=False),
        sa.Column("max_handover_distance_km", sa.Float(), nullable=True),
        sa.Column("avg_handover_distance_km", sa.Float(), nullable=True),
        sa.Column("total_distance_km", sa.Float(), nullable=True),
        sa.Column("has_item_conflict", sa.Boolean(), nullable=False),
        sa.Column("conflicting_cycle_hashes", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_candidate_matches_hash", "candidate_matches", ["cycle_hash"], unique=True)
    op.create_index("ix_candidate_matches_score", "candidate_matches", ["compatibility_score"])

    op.create_table(
        "dismissed_matches",
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("cycle_hash", sa.String(length=64), primary_key=True),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("dismissed_matches")
    op.drop_table("candidate_matches")
