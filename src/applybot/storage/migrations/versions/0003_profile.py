"""Profile (M10A): base CVs stored once, the user's facts and instructions.

- new tables: cv (a CV stored once, by content hash), fact, profile (one row)
- run.base_cv_tex is replaced by run.cv_id, a reference to the cv table
- data: every distinct CV in existing runs becomes one cv row, and its runs point at it

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-29
"""

import hashlib
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

FACT_KINDS = ("project", "experience", "skill", "course", "other")

# Lightweight table descriptions for moving data. A migration must not import the app's
# models: they describe the *latest* schema, and this script must keep working on the
# schema as it was at this point in history.
run = sa.table(
    "run",
    sa.column("id", sa.Integer),
    sa.column("created_at", sa.String),
    sa.column("base_cv_tex", sa.String),
    sa.column("cv_id", sa.Integer),
)
cv = sa.table(
    "cv",
    sa.column("id", sa.Integer),
    sa.column("sha256", sa.String),
    sa.column("filename", sa.String),
    sa.column("tex", sa.String),
    sa.column("created_at", sa.String),
)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def upgrade() -> None:
    op.create_table(
        "cv",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("tex", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cv")),
        sa.UniqueConstraint("sha256", name=op.f("uq_cv_sha256")),
    )
    op.create_table(
        "fact",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("kind", sa.Enum(*FACT_KINDS, name="factkind"), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fact")),
    )
    op.create_table(
        "profile",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("cv_id", sa.Integer(), nullable=True),
        sa.Column("instructions", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(["cv_id"], ["cv.id"], name=op.f("fk_profile_cv_id_cv")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_profile")),
    )

    # 1. Add the reference, empty for now.
    with op.batch_alter_table("run") as batch:
        batch.add_column(sa.Column("cv_id", sa.Integer(), nullable=True))

    # 2. Move the data: one cv row per distinct CV text, then point each run at it.
    connection = op.get_bind()
    rows = connection.execute(
        sa.select(run.c.id, run.c.created_at, run.c.base_cv_tex).order_by(run.c.created_at)
    ).all()
    ids_by_hash: dict[str, int] = {}
    for run_id, created_at, tex in rows:
        digest = sha256(tex)
        if digest not in ids_by_hash:  # the oldest run's time becomes the CV's
            insert = cv.insert().values(
                sha256=digest, filename="main.tex", tex=tex, created_at=created_at
            )
            ids_by_hash[digest] = connection.execute(insert.returning(cv.c.id)).scalar_one()
        connection.execute(run.update().where(run.c.id == run_id).values(cv_id=ids_by_hash[digest]))

    # 3. Every run now has a CV: make the reference required and drop the old copies.
    with op.batch_alter_table("run") as batch:
        batch.alter_column("cv_id", existing_type=sa.Integer(), nullable=False)
        batch.create_index(batch.f("ix_run_cv_id"), ["cv_id"])
        batch.create_foreign_key(batch.f("fk_run_cv_id_cv"), "cv", ["cv_id"], ["id"])
        batch.drop_column("base_cv_tex")


def downgrade() -> None:
    with op.batch_alter_table("run") as batch:
        batch.add_column(sa.Column("base_cv_tex", sa.String(), nullable=True))

    connection = op.get_bind()
    texts = {cv_id: tex for cv_id, tex in connection.execute(sa.select(cv.c.id, cv.c.tex))}
    for run_id, cv_id in connection.execute(sa.select(run.c.id, run.c.cv_id)).all():
        connection.execute(run.update().where(run.c.id == run_id).values(base_cv_tex=texts[cv_id]))

    with op.batch_alter_table("run") as batch:
        batch.alter_column("base_cv_tex", existing_type=sa.String(), nullable=False)
        batch.drop_constraint("fk_run_cv_id_cv", type_="foreignkey")
        batch.drop_index("ix_run_cv_id")
        batch.drop_column("cv_id")
    op.drop_table("profile")
    op.drop_table("fact")
    op.drop_table("cv")
