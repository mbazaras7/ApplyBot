"""Job inbox: jobs waiting to be checked, and the run checking each one.

- new table: inbox_job

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "inbox_job",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("url", sa.String(), nullable=True),
        sa.Column("url_key", sa.String(), nullable=True),
        sa.Column("filename", sa.String(), nullable=True),
        sa.Column("text", sa.String(), nullable=True),
        sa.Column("text_sha256", sa.String(), nullable=True),
        sa.Column(
            "state", sa.Enum("reading", "ready", "needs_text", name="inboxstate"), nullable=False
        ),
        sa.Column("error", sa.String(), nullable=True),
        sa.Column("run_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["run_id"], ["run.id"], name=op.f("fk_inbox_job_run_id_run")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inbox_job")),
        sa.UniqueConstraint("url_key", name=op.f("uq_inbox_job_url_key")),
    )
    op.create_index("ix_inbox_job_run_id", "inbox_job", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_inbox_job_run_id", "inbox_job")
    op.drop_table("inbox_job")
