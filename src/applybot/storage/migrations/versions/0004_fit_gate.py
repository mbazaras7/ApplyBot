"""Fit gate: runs can stop below a fit threshold.

- new column: run.fit_threshold (empty for runs without one)
- new statuses: below_fit, dismissed

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_STATUSES = ("queued", "running", "awaiting_review", "completed", "compile_failed", "failed")
NEW_STATUSES = (*OLD_STATUSES, "below_fit", "dismissed")


def upgrade() -> None:
    with op.batch_alter_table("run") as batch:
        batch.add_column(sa.Column("fit_threshold", sa.Integer(), nullable=True))
        batch.alter_column(
            "status",
            existing_type=sa.Enum(*OLD_STATUSES, name="runstatus"),
            type_=sa.Enum(*NEW_STATUSES, name="runstatus"),
            existing_nullable=False,
        )


def downgrade() -> None:
    # The older version doesn't know these statuses and couldn't read such a run.
    op.execute(
        "UPDATE run SET status = 'failed', error = 'Stopped below the fit threshold.'"
        " WHERE status IN ('below_fit', 'dismissed')"
    )
    with op.batch_alter_table("run") as batch:
        batch.alter_column(
            "status",
            existing_type=sa.Enum(*NEW_STATUSES, name="runstatus"),
            type_=sa.Enum(*OLD_STATUSES, name="runstatus"),
            existing_nullable=False,
        )
        batch.drop_column("fit_threshold")
