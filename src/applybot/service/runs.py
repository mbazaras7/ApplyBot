"""Submitting runs and moving them forward, shared by the CLI and the HTTP API.

A run's life:
    submit_run   -> history row (queued) + the graph's first input
    advance      -> runs the graph until it pauses or finishes
    (review)     -> advance again with Command(resume=decision)

A run also pauses if its fit score is below its threshold, until the user says to tailor
anyway. `RunManager` does all this in the background for the API: one worker thread, the
user's answers before new runs. Every step's state is saved in checkpoints.db, so a
paused run can be picked up again after a restart.
"""

import logging
import re
import shutil
import tempfile
import uuid
from collections.abc import Callable
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import IntEnum
from itertools import count
from pathlib import Path
from queue import Empty, PriorityQueue
from typing import Any, TypeVar

from langgraph.types import Command
from pydantic import BaseModel, Field

from applybot.agent.graph import (
    RECURSION_LIMIT,
    STEP_LABELS,
    build_graph,
    sqlite_checkpointer,
    start_timestamp,
)
from applybot.agent.state import ReviewDecision, TailorState
from applybot.latex.compiler import compile_tex
from applybot.llm.client import LLMClient, Tool
from applybot.review.diff import ReviewRequest
from applybot.storage.history import HistoryStore
from applybot.storage.models import Run, RunStatus
from applybot.storage.paths import CHECKPOINT_DB, HISTORY_DB
from applybot.storage.profile import ProfileStore
from applybot.tools.cv_index import Embedder, FastEmbedder
from applybot.tools.generate_edits import EditPlan, apply_edits
from applybot.tools.validate import (
    Problem,
    ValidationContext,
    errors_of,
    first_latex_error,
    soften,
    validate,
)

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class RunInputs(BaseModel):
    """Everything a run starts from, as text. Exactly one of job_source / job_text."""

    cv_tex: str
    cv_filename: str = "main.tex"
    facts: str = ""
    custom_prompt: str = ""
    job_source: str | None = None  # a URL (or, from the CLI, a file path or "-")
    job_text: str | None = None
    fit_threshold: int | None = Field(default=None, ge=0, le=100)  # pause below this score


class RunNotFoundError(LookupError):
    pass


class RunStateError(RuntimeError):
    """The run isn't in a state that allows this (e.g. a decision while it's running)."""


class ExportError(ValueError):
    """The run's files couldn't be exported to the chosen folder."""


class PreviewError(ValueError):
    """The previewed edits have errors, or the CV didn't compile."""

    def __init__(self, message: str, problems: list[Problem]) -> None:
        super().__init__(message)
        self.problems = problems


class ReadOnlyLLM:
    """Stands in for the LLM when a graph is built only to read a saved state."""

    def structured(self, *, system: str, user: str, schema: type[T]) -> T:
        raise RuntimeError("This graph only reads saved state.")

    def tool_loop(
        self, *, system: str, user: str, tools: list[Tool], schema: type[T], max_steps: int
    ) -> T:
        raise RuntimeError("This graph only reads saved state.")


def graph_config(thread_id: str) -> dict[str, Any]:
    return {"configurable": {"thread_id": thread_id}, "recursion_limit": RECURSION_LIMIT}


def submit_run(
    store: HistoryStore, inputs: RunInputs, out_root: Path, now: datetime | None = None
) -> tuple[int, TailorState]:
    """Create the run's history row (queued) and the graph's first input."""
    if (inputs.job_source is None) == (inputs.job_text is None):
        raise ValueError("Pass exactly one of job_source or job_text.")
    created = (now or datetime.now()).astimezone()  # local time, with its timezone
    thread_id = str(uuid.uuid4())  # the checkpointer keeps one saved state per thread
    cv = ProfileStore(store.engine).save_cv(inputs.cv_tex, inputs.cv_filename)  # stored once
    assert cv.id is not None
    run_id = store.create_run(
        Run(
            thread_id=thread_id,
            created_at=created,
            updated_at=datetime.now(UTC),
            cv_id=cv.id,
            facts_md=inputs.facts,
            custom_prompt=inputs.custom_prompt,
            fit_threshold=inputs.fit_threshold,
        )
    )
    initial: TailorState = {
        "run_id": run_id,
        "thread_id": thread_id,
        "cv_tex": inputs.cv_tex,
        "facts": inputs.facts,
        "custom_prompt": inputs.custom_prompt,
        "fit_threshold": inputs.fit_threshold,
        "job_source": inputs.job_source,
        "job_text": inputs.job_text,
        "out_root": str(out_root),
        "started": start_timestamp(created.replace(tzinfo=None)),
    }
    return run_id, initial


@dataclass
class Progress:
    """Where the graph stopped: waiting for review (`review` set), below the fit
    threshold, or finished."""

    values: dict[str, Any]
    review: ReviewRequest | None


def advance(
    graph: Any, store: HistoryStore, run_id: int, thread_id: str, graph_input: Any
) -> Progress:
    """Run the graph from `graph_input` (the first input, or a Command resuming a review)
    until it pauses or ends, recording each step it starts as the run's progress."""
    config = graph_config(thread_id)
    store.update_run(run_id, status=RunStatus.running)
    # "tasks" streams an event when each node starts (it has an "input") and when it ends.
    for event in graph.stream(graph_input, config, stream_mode="tasks"):
        if "input" in event:
            store.update_run(run_id, step=STEP_LABELS.get(event["name"], event["name"]))
    snapshot = graph.get_state(config)
    if snapshot.interrupts:  # paused at human_review or fit_gate
        paused_with = snapshot.interrupts[0].value
        review = paused_with if isinstance(paused_with, ReviewRequest) else None
        return Progress(snapshot.values, review)
    store.update_run(run_id, step=None)
    return Progress(snapshot.values, None)


def record_failure(store: HistoryStore, run_id: int, error: BaseException) -> None:
    """Mark a run failed, unless it was waiting for the user (then it can still resume)."""
    run = store.get_run(run_id)
    if run is not None and run.status in (RunStatus.queued, RunStatus.running):
        message = str(error) or type(error).__name__
        store.update_run(run_id, status=RunStatus.failed, step=None, error=message)


class Priority(IntEnum):
    """Which waiting work goes first (lowest number)."""

    answer = 0  # the user answered a paused run and is waiting for the result
    new_run = 1


@dataclass(order=True)
class Work:
    """One piece of waiting work, compared by priority and then by arrival."""

    priority: Priority
    number: int
    run_id: int = field(compare=False)
    thread_id: str = field(compare=False)
    graph_input: Any = field(compare=False)
    # For an answer: the run's status before it, put back if the app closes first.
    paused_status: RunStatus | None = field(default=None, compare=False)


class RunManager:
    """Runs tailoring jobs in the background for the API.

    One worker thread (by default): on a small laptop two runs at once would compete for
    memory, and the embedding model is shared. The user's answers go before new runs, so
    approving a CV doesn't wait for every queued job.
    """

    def __init__(
        self,
        folder: Path,
        llm_factory: Callable[[], LLMClient],
        *,
        out_root: Path = Path("runs"),
        compile_pdf: bool = True,
        embedder: Embedder | None = None,
        executor: Executor | None = None,
    ) -> None:
        self.store = HistoryStore(folder / HISTORY_DB)
        self.checkpoints = folder / CHECKPOINT_DB
        self.llm_factory = llm_factory
        self.out_root = out_root
        self.compile_pdf = compile_pdf
        self.embedder = embedder or FastEmbedder()  # loads its model on first use
        self.executor = executor or ThreadPoolExecutor(max_workers=1)
        self.waiting: PriorityQueue[Work] = PriorityQueue()
        self.numbers = count()
        # Work queued or running in a previous process is gone: record it as failed.
        self.interrupted = self.store.mark_interrupted()

    def close(self) -> None:
        """Let the running work finish, but don't start what's still waiting.

        A run whose answer was waiting goes back to being paused, so the user can answer
        again. New runs stay queued; the next start marks them as interrupted.
        """
        while (work := self.next_work()) is not None:
            if work.paused_status is not None:
                self.store.update_run(work.run_id, status=work.paused_status)
        self.executor.shutdown(wait=True)
        self.store.close()

    def get(self, run_id: int) -> Run:
        run = self.store.get_run(run_id)
        if run is None:
            raise RunNotFoundError(f"No run {run_id}.")
        return run

    def submit(self, inputs: RunInputs, now: datetime | None = None) -> int:
        run_id, initial = submit_run(self.store, inputs, self.out_root, now)
        self.enqueue(Priority.new_run, run_id, initial["thread_id"], initial)
        return run_id

    def enqueue(
        self,
        priority: Priority,
        run_id: int,
        thread_id: str,
        graph_input: Any,
        paused_status: RunStatus | None = None,
    ) -> None:
        self.waiting.put(
            Work(priority, next(self.numbers), run_id, thread_id, graph_input, paused_status)
        )
        # Not "do this work" but "do the most important waiting work": by the time the
        # worker is free, something with a higher priority may have arrived.
        self.executor.submit(self.work_next)

    def answer(self, run: Run, value: Any) -> None:
        """Resume a paused run with the user's answer, in the background."""
        assert run.id is not None
        self.store.update_run(run.id, status=RunStatus.queued)
        resume: Command[Any] = Command(resume=value)
        self.enqueue(Priority.answer, run.id, run.thread_id, resume, paused_status=run.status)

    def snapshot(self, run: Run) -> Any:
        """The run's saved state, read from the checkpoint. Needs no LLM, so it works even
        before an API key is set."""
        with sqlite_checkpointer(self.checkpoints) as saver:
            graph = build_graph(ReadOnlyLLM(), False, self.embedder, checkpointer=saver)
            return graph.get_state(graph_config(run.thread_id))

    def review(self, run_id: int) -> ReviewRequest:
        """The review the run is waiting on, read from its saved state."""
        snapshot = self.snapshot(self.awaiting_review(run_id))
        if not snapshot.interrupts:
            raise RunStateError(f"Run {run_id} has no review saved.")
        request: ReviewRequest = snapshot.interrupts[0].value
        return request

    def preview(self, run_id: int, plan: EditPlan) -> bytes:
        """Compile the CV with `plan`'s edits and return the PDF, changing nothing in the run.

        For trying out hand edits on the review screen, so it applies the same rule as a
        hand-edited plan: structural problems stop it, truthfulness ones don't.
        """
        state = self.snapshot(self.awaiting_review(run_id)).values
        original = state.get("original")
        context = ValidationContext(
            doc=state["doc"],
            facts=state.get("facts", ""),
            job_text=state["job"].raw_text,
            original_pages=original.page_count if original else None,
        )
        errors = errors_of(soften(validate(context, plan, None)))  # None: no compile check
        if errors:
            raise PreviewError("The edits have errors.", errors)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "preview.tex"
            path.write_bytes(apply_edits(state["doc"], plan).encode("utf-8"))
            result = compile_tex(path)
            if not result.success or result.pdf_path is None:
                raise PreviewError(f"The CV didn't compile: {first_latex_error(result.log)}", [])
            return result.pdf_path.read_bytes()

    def decide(self, run_id: int, decision: ReviewDecision) -> None:
        """Answer the review; the run continues in the background."""
        run = self.awaiting_review(run_id)
        if decision.action == "approve" and not self.review(run_id).can_approve:
            raise RunStateError("Can't approve while the hand edits have errors.")
        self.answer(run, decision)

    def tailor_anyway(self, run_id: int) -> None:
        """Tailor a run that stopped below its fit threshold. It continues from the saved
        analysis, so the job isn't read or analysed again."""
        self.answer(self.in_status(run_id, RunStatus.below_fit, RunStatus.dismissed), "tailor")

    def dismiss(self, run_id: int) -> None:
        """Set a below-threshold run aside. Only its status changes: the graph stays
        paused, so it can still be tailored later."""
        self.in_status(run_id, RunStatus.below_fit)
        self.store.update_run(run_id, status=RunStatus.dismissed)

    def delete(self, run_id: int) -> None:
        """Delete a run: its history row, its saved state and its run folder.

        Not while it's queued or running (the worker is using it). The folder is removed
        only if it's inside this manager's runs folder, so a stored path can never make
        ApplyBot delete anything else.
        """
        run = self.get(run_id)
        if run.status in (RunStatus.queued, RunStatus.running):
            raise RunStateError(f"Run {run_id} is still running; wait for it to stop first.")
        with sqlite_checkpointer(self.checkpoints) as saver:
            saver.delete_thread(run.thread_id)  # the ~2 MB of saved graph state
        if run.run_dir and is_inside(Path(run.run_dir), self.out_root):
            shutil.rmtree(run.run_dir, ignore_errors=True)
        self.store.delete_run(run_id)

    def export(self, run_id: int, folder: Path) -> list[Path]:
        """Copy a finished run's tailored PDF, LaTeX and report into `folder`, named after
        the job, without overwriting anything already there."""
        run = self.get(run_id)
        files = [
            (".pdf", run.tailored_pdf),
            (".tex", run.tailored_tex.encode("utf-8") if run.tailored_tex else None),
            (" - report.md", run.report_md.encode("utf-8") if run.report_md else None),
        ]
        if all(data is None for _, data in files):
            raise RunNotFoundError(f"Run {run_id} has no finished files to export.")
        if not folder.is_dir():
            raise ExportError(f"No such folder: {folder}")
        name = export_name(run)
        written = []
        for suffix, data in files:
            if data is not None:
                path = free_path(folder, name, suffix)
                path.write_bytes(data)
                written.append(path)
        return written

    def awaiting_review(self, run_id: int) -> Run:
        run = self.get(run_id)
        if run.status != RunStatus.awaiting_review:
            raise RunStateError(f"Run {run_id} isn't waiting for review (it's {run.status}).")
        return run

    def in_status(self, run_id: int, *allowed: RunStatus) -> Run:
        run = self.get(run_id)
        if run.status not in allowed:
            raise RunStateError(f"Run {run_id} isn't below its fit threshold (it's {run.status}).")
        return run

    def graph(self, saver: Any) -> Any:
        return build_graph(
            self.llm_factory(),
            self.compile_pdf,
            self.embedder,
            store=self.store,
            checkpointer=saver,
        )

    def next_work(self) -> Work | None:
        try:
            return self.waiting.get_nowait()
        except Empty:
            return None

    def work_next(self) -> None:
        """Take the most important waiting work and advance its run to its next pause or
        the end."""
        work = self.next_work()
        if work is None:  # dropped by close()
            return
        try:
            with sqlite_checkpointer(self.checkpoints) as saver:
                advance(
                    self.graph(saver), self.store, work.run_id, work.thread_id, work.graph_input
                )
        except Exception as error:  # a background thread has nobody to raise to
            log.exception("Run %s failed", work.run_id)
            record_failure(self.store, work.run_id, error)


def is_inside(path: Path, folder: Path) -> bool:
    return path.resolve().is_relative_to(folder.resolve())


def export_name(run: Run) -> str:
    """ "Ryanair - Graduate Engineer", without characters Windows doesn't allow in names."""
    parts = [part for part in (run.company, run.title) if part]
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", " - ".join(parts)).strip(" .")
    return name or f"ApplyBot run {run.id}"


def free_path(folder: Path, name: str, suffix: str) -> Path:
    """`folder/name+suffix`, or `name (2)+suffix`, `(3)`... if that's taken."""
    path = folder / f"{name}{suffix}"
    number = 2
    while path.exists():
        path = folder / f"{name} ({number}){suffix}"
        number += 1
    return path
