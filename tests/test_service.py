"""RunManager: runs moving through the background worker, review over calls, restarts."""

import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest
from fakes import (
    ANALYSIS,
    GOOD_ACME,
    GOOD_GLOBEX,
    FakeEmbedder,
    InlineExecutor,
    ManualExecutor,
    ScriptedLLM,
)
from langchain_core.runnables import RunnableConfig

from applybot.agent.graph import sqlite_checkpointer
from applybot.agent.state import ReviewDecision
from applybot.llm.client import LLMClient, LLMConfigError
from applybot.service.runs import (
    ExportError,
    PreviewError,
    RunInputs,
    RunManager,
    RunNotFoundError,
    RunStateError,
    export_name,
    graph_config,
)
from applybot.storage.models import Run, RunStatus
from applybot.tools.analyse import FIT_WARNING_BELOW
from applybot.tools.generate_edits import Edit, EditPlan

SAMPLE = Path(__file__).parent / "fixtures" / "sample_cv.tex"
INPUTS = RunInputs(cv_tex=SAMPLE.read_text(encoding="utf-8"), job_text="Backend at Initech")


def make_manager(
    tmp_path: Path, llm: LLMClient, executor: InlineExecutor | ManualExecutor | None = None
) -> RunManager:
    return RunManager(
        tmp_path / "data",
        lambda: llm,
        out_root=tmp_path / "runs",
        compile_pdf=False,
        embedder=FakeEmbedder(),
        executor=executor or InlineExecutor(),
    )


def test_run_pauses_for_review_then_completes(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    run_id = manager.submit(INPUTS)

    run = manager.get(run_id)
    assert run.status == RunStatus.awaiting_review
    assert run.step == "Waiting for review"
    assert (run.company, run.fit_score) == ("Initech Ltd", 64)
    review = manager.review(run_id)
    assert [e.block_id for e in review.plan.edits] == [GOOD_ACME["block_id"]]
    assert review.can_approve

    manager.decide(run_id, ReviewDecision(action="approve"))
    run = manager.get(run_id)
    assert run.status == RunStatus.completed
    assert run.step is None
    assert run.tailored_tex is not None and GOOD_ACME["new_text"] in run.tailored_tex
    assert run.report_md is not None
    manager.close()


def test_reject_generates_a_new_plan(tmp_path: Path) -> None:
    llm = ScriptedLLM([[GOOD_ACME], [GOOD_GLOBEX]])
    manager = make_manager(tmp_path, llm)
    run_id = manager.submit(INPUTS)

    manager.decide(run_id, ReviewDecision(action="reject", comment="Focus on Globex."))
    assert manager.get(run_id).status == RunStatus.awaiting_review
    assert [e.block_id for e in manager.review(run_id).plan.edits] == [GOOD_GLOBEX["block_id"]]
    assert "Focus on Globex." in llm.edit_prompts[1]
    manager.close()


def test_hand_edit_with_broken_latex_blocks_approval(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    run_id = manager.submit(INPUTS)
    broken = {**GOOD_ACME, "new_text": GOOD_ACME["new_text"] + "}"}
    manager.decide(
        run_id, ReviewDecision(action="edit", plan=EditPlan(edits=[Edit.model_validate(broken)]))
    )

    assert manager.get(run_id).status == RunStatus.awaiting_review
    assert not manager.review(run_id).can_approve
    with pytest.raises(RunStateError, match="hand edits have errors"):
        manager.decide(run_id, ReviewDecision(action="approve"))
    manager.close()


def test_failure_is_recorded_not_raised(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([]))
    run_id = manager.submit(INPUTS.model_copy(update={"job_text": None, "job_source": "nope.pdf"}))
    run = manager.get(run_id)
    assert run.status == RunStatus.failed
    assert run.error is not None and "No such file" in run.error
    assert run.step is None
    manager.close()


def test_missing_configuration_fails_the_run(tmp_path: Path) -> None:
    def no_model() -> LLMClient:
        raise LLMConfigError("Set ANTHROPIC_MODEL in your environment or .env file.")

    manager = RunManager(
        tmp_path / "data", no_model, out_root=tmp_path / "runs", executor=InlineExecutor()
    )
    run = manager.get(manager.submit(INPUTS))
    assert run.status == RunStatus.failed
    assert run.error is not None and "ANTHROPIC_MODEL" in run.error
    manager.close()


def test_calls_in_the_wrong_state(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    run_id = manager.submit(INPUTS)
    manager.decide(run_id, ReviewDecision(action="approve"))

    with pytest.raises(RunStateError, match="isn't waiting for review"):
        manager.review(run_id)
    with pytest.raises(RunStateError):
        manager.decide(run_id, ReviewDecision(action="approve"))
    with pytest.raises(RunNotFoundError):
        manager.get(999)
    manager.close()


def test_runs_wait_their_turn(tmp_path: Path) -> None:
    executor = ManualExecutor()
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME], [GOOD_GLOBEX]]), executor)
    first, second = manager.submit(INPUTS), manager.submit(INPUTS)
    assert manager.get(first).status == manager.get(second).status == RunStatus.queued

    executor.run_next()
    assert manager.get(first).status == RunStatus.awaiting_review
    assert manager.get(second).status == RunStatus.queued
    manager.close()


def test_review_survives_a_restart(tmp_path: Path) -> None:
    before = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    run_id = before.submit(INPUTS)
    before.close()

    # A new process: new manager, same data folder. Its LLM has nothing left to say,
    # so the run must continue from the saved state rather than start again.
    after = make_manager(tmp_path, ScriptedLLM([]))
    assert after.get(run_id).status == RunStatus.awaiting_review
    assert after.review(run_id).plan.edits[0].block_id == GOOD_ACME["block_id"]
    after.decide(run_id, ReviewDecision(action="approve"))
    assert after.get(run_id).status == RunStatus.completed
    after.close()


def test_unfinished_work_is_failed_on_restart(tmp_path: Path) -> None:
    before = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]), ManualExecutor())
    queued = before.submit(INPUTS)  # never run: the "process" closes first
    before.store.close()

    after = make_manager(tmp_path, ScriptedLLM([]))
    run = after.get(queued)
    assert run.status == RunStatus.failed
    assert run.error == "ApplyBot was closed while this run was in progress."
    after.close()


# --- The fit gate and the order of work (the scripted analysis scores 64) ---

PICKY = INPUTS.model_copy(update={"fit_threshold": 65})
APPROVE = ReviewDecision(action="approve")


def test_low_fit_pauses_before_any_edits_are_written(tmp_path: Path) -> None:
    llm = ScriptedLLM([])
    manager = make_manager(tmp_path, llm)
    run = manager.get(manager.submit(PICKY))
    assert (run.status, run.fit_score, run.fit_threshold) == (RunStatus.below_fit, 64, 65)
    assert (run.company, run.step) == ("Initech Ltd", "Below your fit threshold")
    assert llm.edit_prompts == []
    manager.close()


def test_fit_equal_to_the_threshold_is_tailored(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    run_id = manager.submit(INPUTS.model_copy(update={"fit_threshold": 64}))
    assert manager.get(run_id).status == RunStatus.awaiting_review
    manager.close()


@pytest.mark.parametrize("dismiss_first", [False, True])
def test_tailor_anyway_reuses_the_analysis_after_a_restart(
    tmp_path: Path, dismiss_first: bool
) -> None:
    before = make_manager(tmp_path, ScriptedLLM([]))
    run_id = before.submit(PICKY)
    if dismiss_first:
        before.dismiss(run_id)
        assert before.get(run_id).status == RunStatus.dismissed
    before.close()

    llm = ScriptedLLM([[GOOD_ACME]])
    after = make_manager(tmp_path, llm)
    after.tailor_anyway(run_id)
    assert after.get(run_id).status == RunStatus.awaiting_review
    assert (llm.extract_prompts, llm.tool_loops) == ([], [])  # nothing paid for twice
    after.decide(run_id, APPROVE)
    assert after.get(run_id).status == RunStatus.completed
    after.close()


def test_only_a_low_fit_run_can_be_tailored_anyway_or_dismissed(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    reviewing, low = manager.submit(INPUTS), manager.submit(PICKY)
    with pytest.raises(RunStateError, match="isn't below its fit threshold"):
        manager.tailor_anyway(reviewing)
    with pytest.raises(RunStateError):
        manager.dismiss(reviewing)
    with pytest.raises(RunStateError, match="isn't waiting for review"):
        manager.review(low)
    manager.dismiss(low)
    with pytest.raises(RunStateError):
        manager.dismiss(low)
    manager.close()


def test_an_answer_goes_before_waiting_runs(tmp_path: Path) -> None:
    executor = ManualExecutor()
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME], [GOOD_GLOBEX]]), executor)
    first = manager.submit(INPUTS)
    executor.run_next()
    second, third = manager.submit(INPUTS), manager.submit(INPUTS)
    manager.decide(first, APPROVE)

    executor.run_next()
    assert manager.get(first).status == RunStatus.completed
    assert manager.get(second).status == manager.get(third).status == RunStatus.queued
    executor.run_next()  # then the others, in order
    assert manager.get(second).status == RunStatus.awaiting_review
    assert manager.get(third).status == RunStatus.queued
    manager.close()


def test_same_company_in_the_same_second_gets_its_own_folder(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME], [GOOD_GLOBEX]]))
    now = datetime(2026, 12, 22, 9, 0, 0)
    runs = [manager.get(manager.submit(INPUTS, now)) for _ in range(2)]
    assert [Path(run.run_dir or "").name for run in runs] == [
        "20261222-090000_initech-ltd",
        "20261222-090000_initech-ltd-2",
    ]
    manager.close()


def test_closing_doesnt_start_waiting_work(tmp_path: Path) -> None:
    executor = ManualExecutor()
    llm = ScriptedLLM([[GOOD_ACME]])
    before = make_manager(tmp_path, llm, executor)
    reviewed, low = before.submit(INPUTS), before.submit(PICKY)
    executor.run_next()
    executor.run_next()
    calls = len(llm.extract_prompts)
    before.decide(reviewed, APPROVE)
    before.tailor_anyway(low)
    new = before.submit(INPUTS)
    before.close()
    while executor.waiting:  # what a real worker thread would still do during shutdown
        executor.run_next()
    assert len(llm.extract_prompts) == calls

    after = make_manager(tmp_path, ScriptedLLM([]))
    assert after.get(reviewed).status == RunStatus.awaiting_review  # answer again
    assert after.get(low).status == RunStatus.below_fit
    assert after.get(new).status == RunStatus.failed
    after.decide(reviewed, APPROVE)
    assert after.get(reviewed).status == RunStatus.completed
    after.close()


HAS_COMPILER = bool(shutil.which("tectonic") or shutil.which("latexmk"))
REQUIRE_LATEX = os.environ.get("REQUIRE_LATEX") == "1"
needs_latex = pytest.mark.skipif(
    not HAS_COMPILER and not REQUIRE_LATEX, reason="no LaTeX compiler installed"
)


def awaiting(tmp_path: Path) -> tuple[RunManager, int]:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    return manager, manager.submit(INPUTS)


@needs_latex
def test_preview_compiles_without_changing_the_run(tmp_path: Path) -> None:
    manager, run_id = awaiting(tmp_path)
    own = {**GOOD_ACME, "new_text": GOOD_ACME["new_text"].replace("Redis-backed", "Rust")}
    pdf = manager.preview(run_id, EditPlan(edits=[Edit.model_validate(own)]))
    assert pdf.startswith(b"%PDF")  # a new skill in your own edit doesn't stop a preview
    assert manager.get(run_id).status == RunStatus.awaiting_review
    assert manager.review(run_id).plan.edits[0].new_text == GOOD_ACME["new_text"]  # unchanged
    manager.close()


def test_preview_stops_on_structural_problems(tmp_path: Path) -> None:
    manager, run_id = awaiting(tmp_path)
    broken = {**GOOD_ACME, "new_text": GOOD_ACME["new_text"] + "}"}
    with pytest.raises(PreviewError) as error:
        manager.preview(run_id, EditPlan(edits=[Edit.model_validate(broken)]))
    assert [p.rule for p in error.value.problems] == ["braces"]
    manager.close()


def test_review_and_preview_need_no_llm(tmp_path: Path) -> None:
    """Reading a paused run works even when no API key or model is configured."""
    before, run_id = awaiting(tmp_path)
    before.close()

    def no_key() -> LLMClient:
        raise LLMConfigError("No Anthropic API key.")

    after = RunManager(
        tmp_path / "data", no_key, out_root=tmp_path / "runs", executor=InlineExecutor()
    )
    assert after.review(run_id).plan.edits[0].block_id == GOOD_ACME["block_id"]
    with pytest.raises(PreviewError):  # gets as far as validating, with no LLM involved
        broken = {**GOOD_ACME, "new_text": "{"}
        after.preview(run_id, EditPlan(edits=[Edit.model_validate(broken)]))
    after.close()


def test_review_flags_a_low_fit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(ANALYSIS, "fit_score", FIT_WARNING_BELOW - 1)
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    assert manager.review(manager.submit(INPUTS)).low_fit is True
    manager.close()


def test_review_does_not_flag_a_good_fit(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    assert manager.review(manager.submit(INPUTS)).low_fit is False  # the fake scores 64
    manager.close()


# --- Deleting and exporting runs ------------------------------------------------------------


def completed_run(tmp_path: Path) -> tuple[RunManager, int]:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    run_id = manager.submit(INPUTS)
    manager.decide(run_id, ReviewDecision(action="approve"))
    assert manager.get(run_id).status == RunStatus.completed
    return manager, run_id


def saved_state_exists(manager: RunManager, thread_id: str) -> bool:
    with sqlite_checkpointer(manager.checkpoints) as saver:
        return saver.get_tuple(cast(RunnableConfig, graph_config(thread_id))) is not None


def test_delete_removes_the_row_the_saved_state_and_the_folder(tmp_path: Path) -> None:
    manager, run_id = completed_run(tmp_path)
    run = manager.get(run_id)
    assert run.run_dir and Path(run.run_dir).is_dir()
    assert saved_state_exists(manager, run.thread_id)

    manager.delete(run_id)

    with pytest.raises(RunNotFoundError):
        manager.get(run_id)
    assert not Path(run.run_dir).exists()
    assert not saved_state_exists(manager, run.thread_id)
    manager.close()


def test_delete_refuses_a_run_that_is_still_working(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]), ManualExecutor())
    run_id = manager.submit(INPUTS)  # queued: the worker hasn't run it yet
    with pytest.raises(RunStateError, match="still running"):
        manager.delete(run_id)
    assert manager.get(run_id).status == RunStatus.queued
    manager.close()


def test_delete_never_touches_a_folder_outside_the_runs_folder(tmp_path: Path) -> None:
    manager, run_id = completed_run(tmp_path)
    elsewhere = tmp_path / "my documents"
    elsewhere.mkdir()
    manager.store.update_run(run_id, run_dir=str(elsewhere))  # e.g. a corrupted path
    manager.delete(run_id)
    assert elsewhere.is_dir()
    manager.close()


def test_export_writes_the_files_named_after_the_job(tmp_path: Path) -> None:
    manager, run_id = completed_run(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    files = manager.export(run_id, out)
    names = sorted(path.name for path in files)
    assert names == [
        "Initech Ltd - Backend Engineer - report.md",
        "Initech Ltd - Backend Engineer.tex",
    ]
    assert GOOD_ACME["new_text"] in (out / "Initech Ltd - Backend Engineer.tex").read_text(
        encoding="utf-8"
    )
    manager.close()


def test_export_never_overwrites(tmp_path: Path) -> None:
    manager, run_id = completed_run(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    manager.export(run_id, out)
    second = manager.export(run_id, out)
    assert sorted(path.name for path in second) == [
        "Initech Ltd - Backend Engineer (2) - report.md",
        "Initech Ltd - Backend Engineer (2).tex",
    ]
    manager.close()


def test_export_needs_a_finished_run_and_a_real_folder(tmp_path: Path) -> None:
    manager = make_manager(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    waiting = manager.submit(INPUTS)  # awaiting review: no tailored files yet
    with pytest.raises(RunNotFoundError, match="no finished files"):
        manager.export(waiting, tmp_path)
    manager.decide(waiting, ReviewDecision(action="approve"))
    with pytest.raises(ExportError, match="No such folder"):
        manager.export(waiting, tmp_path / "missing")
    manager.close()


def test_export_name_is_safe_for_windows() -> None:
    run = Run(
        id=7, thread_id="t", created_at=datetime.now(UTC), updated_at=datetime.now(UTC),
        cv_id=1, company='Acme: R/D <EU>', title='Dev? "Python" |',
    )  # fmt: skip
    assert export_name(run) == "Acme RD EU - Dev Python"
    run.company = run.title = None
    assert export_name(run) == "ApplyBot run 7"
