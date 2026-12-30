"""What the API sends back. Requests reuse the app's own models (e.g. ReviewDecision)."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, SecretStr

from applybot.service.settings import KeySource
from applybot.storage.models import Cv, Fact, FactKind, InboxJob, InboxState, Run, RunStatus
from applybot.tools.analyse import JobAnalysis
from applybot.tools.validate import Problem


class ErrorDetail(BaseModel):
    """Every error response: {"detail": "what went wrong"}."""

    detail: str


class PreviewFailure(ErrorDetail):
    """A preview that failed: the problems with the edits (empty if it didn't compile)."""

    problems: list[Problem]


class RunCreated(BaseModel):
    id: int


class Accepted(BaseModel):
    """The request was queued; poll GET /runs/{id} for progress."""

    id: int
    status: RunStatus


class RunDetail(BaseModel):
    """One run's progress and results, without the stored files themselves."""

    id: int
    status: RunStatus
    step: str | None
    error: str | None
    company: str | None
    title: str | None
    fit_score: int | None
    fit_threshold: int | None
    created_at: datetime
    updated_at: datetime
    original_pages: int | None
    tailored_pages: int | None
    has_pdf: bool
    has_report: bool

    @classmethod
    def of(cls, run: Run) -> "RunDetail":
        assert run.id is not None
        return cls(
            id=run.id,
            status=run.status,
            step=run.step,
            error=run.error,
            company=run.company,
            title=run.title,
            fit_score=run.fit_score,
            fit_threshold=run.fit_threshold,
            created_at=run.created_at,
            updated_at=run.updated_at,
            original_pages=run.original_pages,
            tailored_pages=run.tailored_pages,
            has_pdf=run.tailored_pdf is not None,
            has_report=run.report_md is not None,
        )


# --- Inbox -------------------------------------------------------------------------------

EXCERPT_LENGTH = 120


class InboxRun(BaseModel):
    """What the inbox shows of a job's run."""

    id: int
    status: RunStatus
    step: str | None
    error: str | None
    company: str | None
    title: str | None
    fit_score: int | None
    fit_threshold: int | None
    gaps: list[str]  # requirements the CV shows nothing for

    @classmethod
    def of(cls, row: Any) -> "InboxRun":
        findings = (
            JobAnalysis.model_validate_json(row.analysis_json).findings if row.analysis_json else []
        )
        return cls(
            id=row.id,
            status=row.status,
            step=row.step,
            error=row.error,
            company=row.company,
            title=row.title,
            fit_score=row.fit_score,
            fit_threshold=row.fit_threshold,
            gaps=[finding.requirement for finding in findings if finding.kind == "gap"],
        )


class InboxJobView(BaseModel):
    id: int
    added_at: datetime
    url: str | None
    filename: str | None
    excerpt: str | None  # the text's start, to recognise a job before it's checked
    state: InboxState
    error: str | None
    run: InboxRun | None

    @classmethod
    def of(cls, job: InboxJob, run_row: Any = None) -> "InboxJobView":
        assert job.id is not None
        return cls(
            id=job.id,
            added_at=job.added_at,
            url=job.url,
            filename=job.filename,
            excerpt=" ".join(job.text[: EXCERPT_LENGTH * 2].split())[:EXCERPT_LENGTH]
            if job.text
            else None,
            state=job.state,
            error=job.error,
            run=InboxRun.of(run_row) if run_row is not None else None,
        )


class InboxView(BaseModel):
    jobs: list[InboxJobView]  # newest first
    fit_threshold: int  # as last used


class InboxSkipped(BaseModel):
    item: str  # the link or file name
    reason: str


class InboxAdded(BaseModel):
    jobs: list[InboxJobView]
    skipped: list[InboxSkipped]


class InboxText(BaseModel):
    text: str = Field(max_length=200_000)


class InboxCheck(BaseModel):
    job_ids: list[int] = Field(min_length=1)
    fit_threshold: int = Field(ge=0, le=100)


class SettingsView(BaseModel):
    """The settings as the app sees them. Says whether a key is set, never what it is."""

    model: str | None
    api_key_set: bool
    api_key_source: KeySource | None  # "keychain", "environment", or None


class SettingsUpdate(BaseModel):
    """PUT /settings: only the fields given are changed."""

    model: str | None = None
    # SecretStr: prints as '**********' in logs, errors and reprs, so the key can't leak.
    api_key: SecretStr | None = None


class ExportRequest(BaseModel):
    folder: str  # an existing folder on this computer


class ExportResult(BaseModel):
    files: list[str]  # the paths written


class KeyDeleted(BaseModel):
    deleted: bool


# --- Profile -----------------------------------------------------------------------------


class CvSummary(BaseModel):
    """The saved base CV, without its text."""

    id: int
    filename: str
    created_at: datetime

    @classmethod
    def of(cls, cv: Cv) -> "CvSummary":
        assert cv.id is not None
        return cls(id=cv.id, filename=cv.filename, created_at=cv.created_at)


class FactIn(BaseModel):
    """A fact to add, or a fact's new kind and text."""

    kind: FactKind
    text: str = Field(min_length=1, max_length=2000)


class FactView(BaseModel):
    id: int
    kind: FactKind
    text: str
    position: int

    @classmethod
    def of(cls, fact: Fact) -> "FactView":
        assert fact.id is not None
        return cls(id=fact.id, kind=fact.kind, text=fact.text, position=fact.position)


class InstructionsUpdate(BaseModel):
    instructions: str = Field(max_length=5000)


class ProfileView(BaseModel):
    """Everything a new run starts from, apart from the job."""

    cv: CvSummary | None
    facts: list[FactView]
    instructions: str
