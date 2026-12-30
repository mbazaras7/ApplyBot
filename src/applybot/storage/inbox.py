"""Reading and writing the job inbox (same database as the history)."""

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine, or_
from sqlmodel import Session, col, select

from applybot.storage.models import InboxJob, InboxState, Run
from applybot.storage.profile import sha256


class InboxStore:
    """Reads and writes the inbox_job table, sharing the history's database engine."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def session(self) -> Session:
        return Session(self.engine, expire_on_commit=False)

    def add(
        self,
        *,
        url: str | None = None,
        url_key: str | None = None,
        filename: str | None = None,
        text: str | None = None,
    ) -> InboxJob | None:
        """Add a job, or return None if it's already here (same link or same text).

        A job with its text is ready; one with only a link still has to be read.
        """
        digest = sha256(text) if text is not None else None
        with self.session() as session:
            # Only compare what this job has: `column == None` would match every job
            # that has no link, or no text yet.
            same = []
            if url_key is not None:
                same.append(col(InboxJob.url_key) == url_key)
            if digest is not None:
                same.append(col(InboxJob.text_sha256) == digest)
            if session.exec(select(InboxJob.id).where(or_(*same))).first() is not None:
                return None
            job = InboxJob(
                added_at=datetime.now(UTC),
                url=url,
                url_key=url_key,
                filename=filename,
                text=text,
                text_sha256=digest,
                state=InboxState.reading if text is None else InboxState.ready,
            )
            session.add(job)
            session.commit()
            return job

    def get(self, job_id: int) -> InboxJob | None:
        with self.session() as session:
            return session.get(InboxJob, job_id)

    def list_jobs(self) -> list[InboxJob]:
        """Newest first."""
        query = select(InboxJob).order_by(col(InboxJob.id).desc())
        with self.session() as session:
            return list(session.exec(query))

    def runs_of(self, jobs: Sequence[InboxJob]) -> dict[int, Any]:
        """The jobs' runs by run ID, as rows with only the columns the inbox shows."""
        ids = [job.run_id for job in jobs if job.run_id is not None]
        columns = (
            Run.id, Run.status, Run.step, Run.error, Run.company, Run.title, Run.fit_score,
            Run.fit_threshold, Run.analysis_json,
        )  # fmt: skip
        with self.session() as session:
            rows = session.execute(select(*columns).where(col(Run.id).in_(ids)))  # type: ignore[call-overload]
            return {row.id: row for row in rows}

    def update(self, job_id: int, **fields: Any) -> None:
        with self.session() as session:
            job = session.get(InboxJob, job_id)
            if job is None:
                return
            for name, value in fields.items():
                setattr(job, name, value)
            session.add(job)
            session.commit()

    def set_text(self, job_id: int, text: str) -> None:
        """Use this text for the job, whatever was read before."""
        self.update(
            job_id,
            text=text,
            text_sha256=sha256(text),
            state=InboxState.ready,
            error=None,
            run_id=None,
        )

    def finish_reading(self, job_id: int, text: str | None, error: str | None) -> None:
        """Store what a link gave. Ignored if the job was removed, or its text pasted,
        while the link was being read."""
        with self.session() as session:
            job = session.get(InboxJob, job_id)
            if job is None or job.state != InboxState.reading:
                return
            job.text = text
            job.text_sha256 = sha256(text) if text is not None else None
            job.state = InboxState.ready if error is None else InboxState.needs_text
            job.error = error
            session.add(job)
            session.commit()

    def delete(self, job_id: int) -> bool:
        """Remove a job from the inbox. Its run, if any, stays in the history."""
        with self.session() as session:
            job = session.get(InboxJob, job_id)
            if job is None:
                return False
            session.delete(job)
            session.commit()
            return True
