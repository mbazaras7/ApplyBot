"""The graph's routing functions: read the state, name the next node."""

import pytest

from applybot.agent.graph import route_after_fit, route_after_review, route_after_validate
from applybot.agent.state import ReviewDecision, TailorState
from applybot.tools.analyse import JobAnalysis
from applybot.tools.validate import Problem

ANALYSIS = JobAnalysis(findings=[], fit_score=60, fit_reasoning="")
ERROR = Problem(block_id="exp.x.1", rule="numbers", message="numbers must stay unchanged")
WARNING = Problem(block_id="exp.x.1", rule="noop", message="barely changes", severity="warning")


@pytest.mark.parametrize(
    ("problems", "attempts", "expected"),
    [
        ([], 1, "render_diff"),  # passed
        ([WARNING], 1, "render_diff"),  # warnings never block
        ([ERROR], 1, "generate_edits"),  # first retry
        ([ERROR], 2, "generate_edits"),  # second retry
        ([ERROR], 3, "drop_failing"),  # out of retries
    ],
)
def test_route_after_validate(problems: list[Problem], attempts: int, expected: str) -> None:
    state: TailorState = {"problems": problems, "attempts": attempts}
    assert route_after_validate(state) == expected


@pytest.mark.parametrize(
    ("action", "expected"),
    [("approve", "compile"), ("edit", "recheck"), ("reject", "generate_edits")],
)
def test_route_after_review(action: str, expected: str) -> None:
    state: TailorState = {"decision": ReviewDecision.model_validate({"action": action})}
    assert route_after_review(state) == expected


@pytest.mark.parametrize(
    ("threshold", "expected"),
    [
        (None, "generate_edits"),  # no threshold: always tailor
        (0, "generate_edits"),
        (59, "generate_edits"),
        (60, "generate_edits"),  # equal is good enough
        (61, "fit_gate"),
    ],
)
def test_route_after_fit(threshold: int | None, expected: str) -> None:
    assert route_after_fit({"analysis": ANALYSIS, "fit_threshold": threshold}) == expected


def test_route_after_fit_with_no_threshold_in_the_state() -> None:
    """Runs saved before thresholds existed don't have the key at all."""
    assert route_after_fit({"analysis": ANALYSIS}) == "generate_edits"
