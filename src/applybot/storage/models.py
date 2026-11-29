"""The run history table. SQLModel classes are Pydantic models that are also SQL tables."""

from datetime import datetime
from enum import StrEnum

from sqlmodel import Field, SQLModel

# Predictable names for indexes and constraints. Alembic needs a constraint's name to
# change or drop it later, and SQLite's batch mode rebuilds tables by name, so naming
# them now (before the first foreign key or unique constraint) avoids painful migrations.
SQLModel.metadata.naming_convention = {
    "ix": "ix_%(column_0_label)s",  # SQLModel's default, so existing index names stay
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class RunStatus(StrEnum):
    queued = "queued"  # submitted, waiting for the worker
    running = "running"  # a step is running (see `step`)
    awaiting_review = "awaiting_review"  # paused at the review step (resumable)
    completed = "completed"  # approved, compiled (or compiling was off) and reported
    compile_failed = "compile_failed"  # approved, but the tailored CV didn't compile
    failed = "failed"  # stopped by an error; see `error`


class Run(SQLModel, table=True):
    """One tailoring run: what went in, what came out, and where it got to.

    Times are timezone-aware and stored in UTC; convert with .astimezone() to show them.
    JSON columns hold the same text as the run folder's files, so a run can be shown
    or exported without the folder.
    """

    id: int | None = Field(default=None, primary_key=True)
    thread_id: str = Field(unique=True, index=True)  # the checkpointer's key for this run
    created_at: datetime = Field(index=True)
    updated_at: datetime
    status: RunStatus = RunStatus.queued
    step: str | None = None  # what's happening now, e.g. "Analysing the fit"
    error: str | None = None

    # Filled in once the job is read and analysed (start_run)
    company: str | None = None
    title: str | None = None
    fit_score: int | None = None
    run_dir: str | None = None
    job_json: str | None = None
    analysis_json: str | None = None

    # Inputs, known when the run is submitted
    base_cv_tex: str
    facts_md: str = ""
    custom_prompt: str = ""

    # Outputs, filled in when the run finishes
    edits_json: str | None = None
    validation_json: str | None = None
    review_json: str | None = None
    tailored_tex: str | None = None
    tailored_pdf: bytes | None = None
    report_md: str | None = None
    original_pages: int | None = None
    tailored_pages: int | None = None


class RunSummary(SQLModel):
    """What a list of runs needs: no CV, report or PDF. (No `table=True`: not a table,
    just the shape of a query result.)"""

    id: int
    thread_id: str
    created_at: datetime
    status: RunStatus
    step: str | None
    company: str | None
    title: str | None
    fit_score: int | None


# The Run columns a summary is read from, in the order of RunSummary's fields.
SUMMARY_COLUMNS = tuple(getattr(Run, name) for name in RunSummary.model_fields)
