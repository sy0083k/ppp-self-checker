"""add append-only diagnosis evaluation history

Revision ID: 0003_diagnosis_evaluation
Revises: 0002_case_meta_fields
Create Date: 2026-11-05 22:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0003_diagnosis_evaluation"
down_revision = "0002_case_meta_fields"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "diagnosis_evaluation",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("case_id", sa.String(length=36), sa.ForeignKey("diagnosis_case.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer(), nullable=False),
        sa.Column("final_decision", sa.String(length=40), nullable=False),
        sa.Column("final_reason", sa.Text(), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("traces", sa.JSON(), nullable=False),
        sa.Column("rule_version", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("case_id", "sequence", name="uq_case_evaluation_sequence"),
    )


def downgrade() -> None:
    op.drop_table("diagnosis_evaluation")
