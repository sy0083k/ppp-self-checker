"""rename the non-target decision to match the ordinance wording

Revision ID: 0004_rename_skip_decision
Revises: 0003_diagnosis_evaluation
Create Date: 2026-11-05 23:00:00

diagnosis_evaluation is an append-only audit history, so past records keep the
label used at the time.
"""

from __future__ import annotations

from alembic import op


revision = "0004_rename_skip_decision"
down_revision = "0003_diagnosis_evaluation"
branch_labels = None
depends_on = None

OLD_LABEL = "심의 비대상"
NEW_LABEL = "심의 생략 가능"


def _rename(old: str, new: str) -> None:
    op.execute(f"UPDATE diagnosis_case SET final_decision = '{new}' WHERE final_decision = '{old}'")
    op.execute(f"UPDATE diagnosis_trace SET decision = '{new}' WHERE decision = '{old}'")


def upgrade() -> None:
    _rename(OLD_LABEL, NEW_LABEL)


def downgrade() -> None:
    _rename(NEW_LABEL, OLD_LABEL)
