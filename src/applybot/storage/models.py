"""The database tables. SQLModel classes are Pydantic models that are also SQL tables."""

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
    below_fit = "below_fit"  # paused: the fit score is under the run's threshold (resumable)
    dismissed = "dismissed"  # below_fit, and the user isn't interested (still resumable)


class Cv(SQLModel, table=True):
    """A base CV, stored once. Runs and the profile point at it by ID.

    `sha256` identifies the content, so uploading the same file again reuses this row
    instead of storing a second copy.
    """

    id: int | None = Field(default=None, primary_key=True)
    sha256: str = Field(unique=True)
    filename: str
    tex: str
    created_at: datetime


class FactKind(StrEnum):
    project = "project"
    experience = "experience"
    skill = "skill"
    course = "course"
    other = "other"


class Fact(SQLModel, table=True):
    """One extra true fact about the user, beyond what the CV says."""

    id: int | None = Field(default=None, primary_key=True)
    kind: FactKind
    text: str
    position: int  # display order
    created_at: datetime


class Profile(SQLModel, table=True):
    """The user's saved inputs: which CV to tailor and their own instructions.

    Always one row (id 1): ApplyBot has one user per installation.
    """

    id: int = Field(default=1, primary_key=True)
    cv_id: int | None = Field(default=None, foreign_key="cv.id")
    instructions: str = ""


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

    # Inputs, known when the run is submitted. Facts and instructions are copied as
    # text, so the run still shows what it used after the profile changes.
    cv_id: int = Field(foreign_key="cv.id", index=True)
    facts_md: str = ""
    custom_prompt: str = ""
    fit_threshold: int | None = None  # pause below this score instead of tailoring

    # Outputs, filled in when the run finishes
    edits_json: str | None = None
    validation_json: str | None = None
    review_json: str | None = None
    tailored_tex: str | None = None
    tailored_pdf: bytes | None = None
    report_md: str | None = None
    original_pages: int | None = None
    tailored_pages: int | None = None


class InboxState(StrEnum):
    reading = "reading"  # its link is being downloaded
    ready = "ready"  # its text is known, so its fit can be checked
    needs_text = "needs_text"  # the link couldn't be read; see `error`


class InboxJob(SQLModel, table=True):
    """A job the user collected, to be checked when they choose.

    Its status, company and score aren't here: they come from its run.
    """

    __tablename__ = "inbox_job"

    id: int | None = Field(default=None, primary_key=True)
    added_at: datetime
    url: str | None = None
    url_key: str | None = Field(default=None, unique=True)  # the cleaned link, for duplicates
    filename: str | None = None
    text: str | None = None
    text_sha256: str | None = None  # for duplicates
    state: InboxState
    error: str | None = None
    run_id: int | None = Field(default=None, foreign_key="run.id", index=True)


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
