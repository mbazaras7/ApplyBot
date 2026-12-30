"""The job inbox: collect jobs, read them for free, then check many at once.

    add_links -> reading -> ready | needs_text (the site refused, or it isn't a posting)
    add_text / add_file -> ready
    check -> one normal run per job, with a fit threshold (see service/runs.py)

Only `check` costs API calls. Once a job has a run, its progress and result are read from
the run, never copied here.
"""

import logging
from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass, field
from threading import Lock
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from applybot.service.runs import RunInputs, RunManager
from applybot.storage.inbox import InboxStore
from applybot.storage.models import InboxJob, InboxState, RunStatus
from applybot.tools.fetch_job import FetchError, fetch_job, file_to_text

log = logging.getLogger(__name__)

READERS = 4  # links read at the same time

# Query parameters that say where a click came from, not which job it is (lower case).
TRACKING_PARAMS = {
    "trk", "trkemail", "trackingid", "refid", "lipi", "lici", "gclid", "fbclid", "msclkid",
    "mc_cid", "mc_eid", "gh_src", "lever-source",
}  # fmt: skip

# Measured on 8 real postings (3,200+ characters, 5+ of these words) and 5 other pages:
# sign-in pages and lists of jobs (under 1,500 characters, at most 1 of these words).
JOB_WORDS = (
    "responsibilit", "requirement", "qualification", "experience", "skills", "role", "team",
    "apply", "salary", "benefits", "degree",
)  # fmt: skip
MIN_JOB_LENGTH = 500
MIN_JOB_WORDS = 3
NOT_A_JOB = "This page doesn't look like a job posting. It may need a sign-in, or be gone."


class InboxJobNotFoundError(LookupError):
    pass


class InboxStateError(RuntimeError):
    """The job isn't in a state that allows this (e.g. checking one that's being checked)."""


@dataclass
class Skipped:
    """Something that wasn't added, and why."""

    item: str
    reason: str


@dataclass
class Added:
    jobs: list[InboxJob] = field(default_factory=list)
    skipped: list[Skipped] = field(default_factory=list)


def is_tracking(name: str) -> bool:
    """Whether a query parameter only says where a click came from."""
    return name.lower().startswith("utm_") or name.lower() in TRACKING_PARAMS


def clean_url(url: str) -> str:
    """A key for a job link: the same job pasted twice gives the same key.

    Drops tracking parameters, and ignores the host's upper/lower case, a slash at the end
    of the path, and the parameters' order. Every other parameter is kept, because it may
    be what identifies the job (`?currentJobId=123`). When unsure, keep it: a missed
    duplicate costs a few cents, but a wrong one makes a job disappear.
    """
    parts = urlsplit(url)
    params = parse_qsl(parts.query, keep_blank_values=True)
    query = urlencode(sorted((name, value) for name, value in params if not is_tracking(name)))
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc.lower(), path, query, parts.fragment))


def is_web_address(text: str) -> bool:
    try:
        parts = urlsplit(text)
        return parts.scheme in ("http", "https") and bool(parts.hostname)
    except ValueError:  # e.g. "http://[broken"
        return False


def looks_like_job(text: str) -> bool:
    lower = text.lower()
    return len(text) >= MIN_JOB_LENGTH and sum(w in lower for w in JOB_WORDS) >= MIN_JOB_WORDS


class InboxManager:
    """The inbox's actions. Links are read on their own threads, so reading never waits
    for a run and a run never waits for a slow website."""

    def __init__(
        self,
        runs: RunManager,
        *,
        reader: Callable[[str], str] = fetch_job,
        executor: Executor | None = None,
    ) -> None:
        self.runs = runs
        self.store = InboxStore(runs.store.engine)
        self.reader = reader
        self.executor = executor or ThreadPoolExecutor(max_workers=READERS)
        # Adding and checking first look, then write. One at a time, so a double click
        # can't add a job twice, or check (and pay for) it twice.
        self.lock = Lock()

    def start(self) -> None:
        """Pick up where the last session stopped, without spending anything: read links
        again, and make jobs whose check was interrupted ready to be checked again."""
        interrupted = set(self.runs.interrupted)
        for job in self.store.list_jobs():
            assert job.id is not None
            if job.state == InboxState.reading:
                self.executor.submit(self.read, job.id)
            elif job.run_id in interrupted:
                self.store.update(job.id, run_id=None)  # first: deleting a run removes its job
                self.runs.delete(job.run_id)

    def close(self) -> None:
        self.executor.shutdown(wait=True, cancel_futures=True)

    def get(self, job_id: int) -> InboxJob:
        job = self.store.get(job_id)
        if job is None:
            raise InboxJobNotFoundError(f"No inbox job {job_id}.")
        return job

    # --- Adding ---------------------------------------------------------------------------

    def add_links(self, lines: str) -> Added:
        """Add links, one per line. A bad or repeated one is skipped, not an error."""
        added = Added()
        for url in filter(None, (line.strip() for line in lines.splitlines())):
            if not is_web_address(url):
                added.skipped.append(Skipped(url, "Not a web address (http:// or https://)."))
                continue
            with self.lock:
                job = self.store.add(url=url, url_key=clean_url(url))
            if job is None:
                added.skipped.append(Skipped(url, "Already in the inbox."))
                continue
            assert job.id is not None
            added.jobs.append(job)
            self.executor.submit(self.read, job.id)
        return added

    def add_text(self, text: str, filename: str | None = None) -> Added:
        text = text.replace("\r\n", "\n").strip()
        name = filename or "Pasted text"
        if not text:
            return Added(skipped=[Skipped(name, "It's empty.")])
        with self.lock:
            job = self.store.add(text=text, filename=filename)
        if job is None:
            return Added(skipped=[Skipped(name, "Already in the inbox.")])
        return Added(jobs=[job])

    def add_file(self, filename: str, data: bytes) -> Added:
        try:
            text = file_to_text(filename, data)
        except FetchError as error:
            return Added(skipped=[Skipped(filename, str(error))])
        return self.add_text(text, filename)

    # --- Reading --------------------------------------------------------------------------

    def read(self, job_id: int) -> None:
        """Download a job's link, in the background."""
        job = self.store.get(job_id)
        if job is None or job.url is None:
            return
        text: str | None = None
        error: str | None = None
        try:
            text = self.reader(job.url)
            error = None if looks_like_job(text) else NOT_A_JOB
        except FetchError as failure:
            error = str(failure)
        except Exception:  # a background thread has nobody to raise to
            log.exception("Reading inbox job %s failed", job_id)
            error = "Couldn't read this page."
        self.store.finish_reading(job_id, text, error)

    def retry(self, job_id: int) -> None:
        """Read a job's link again."""
        with self.lock:
            job = self.unchecked(job_id)
            if job.url is None:
                raise InboxStateError(f"Inbox job {job_id} has no link to read.")
            if job.state == InboxState.reading:
                raise InboxStateError(f"Inbox job {job_id} is already being read.")
            self.store.update(job_id, state=InboxState.reading, error=None, run_id=None)
        self.executor.submit(self.read, job_id)

    def set_text(self, job_id: int, text: str) -> None:
        """Use the user's own text. It isn't second-guessed, unlike a page's."""
        text = text.replace("\r\n", "\n").strip()
        if not text:
            raise ValueError("The job's text is empty.")
        with self.lock:
            self.unchecked(job_id)
            self.store.set_text(job_id, text)

    # --- Checking and removing --------------------------------------------------------------

    def unchecked(self, job_id: int) -> InboxJob:
        """The job, if it isn't tied to a run (a failed run doesn't count: try again)."""
        job = self.get(job_id)
        if job.run_id is not None and self.runs.get(job.run_id).status != RunStatus.failed:
            raise InboxStateError(f"Inbox job {job_id} has already been checked.")
        return job

    def check(self, job_ids: list[int], threshold: int, inputs: RunInputs) -> None:
        """Start a run for each job, from `inputs` (the CV, facts and instructions).

        All or nothing: if one of the jobs can't be checked, none is started.
        """
        with self.lock:
            jobs = [self.unchecked(job_id) for job_id in dict.fromkeys(job_ids)]
            for job in jobs:
                if job.state != InboxState.ready:
                    raise InboxStateError(f"Inbox job {job.id} has no text yet.")
            for job in jobs:
                assert job.id is not None
                run = {"job_text": job.text, "fit_threshold": threshold}
                self.store.update(job.id, run_id=self.runs.submit(inputs.model_copy(update=run)))

    def remove(self, job_id: int) -> None:
        """Remove a job from the inbox. Its run stays in the history."""
        if not self.store.delete(job_id):
            raise InboxJobNotFoundError(f"No inbox job {job_id}.")
