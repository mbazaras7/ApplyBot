"""The job inbox: adding, reading, checking many jobs, and restarts."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from typing import Any

import pytest
from fakes import (
    GOOD_ACME,
    GOOD_GLOBEX,
    FakeEmbedder,
    FakeSdk,
    InlineExecutor,
    ManualExecutor,
    ScriptedLLM,
)
from fastapi.testclient import TestClient

from applybot.api.app import create_app
from applybot.service.inbox import InboxManager, InboxStateError, clean_url, looks_like_job
from applybot.service.runs import RunInputs, RunManager
from applybot.storage.models import InboxState, RunStatus
from applybot.tools.fetch_job import FetchError

SAMPLE = Path(__file__).parent / "fixtures" / "sample_cv.tex"
INPUTS = RunInputs(cv_tex=SAMPLE.read_text(encoding="utf-8"))
JOB = "Backend Engineer. Your role in the team. Requirements: Python skills and experience. " * 8
SIGN_IN = "Sign in to see this job. By clicking Continue, you agree to the User Agreement."
SITE = "https://jobs.example.com"


# --- clean_url --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "same",
    [
        "https://jobs.example.com/42/",
        "https://JOBS.Example.com/42",
        "https://jobs.example.com/42?utm_source=linkedin&utm_medium=social",
        "https://jobs.example.com/42?trk=feed&refId=abc&trackingId=x%2Fy",
        "https://jobs.example.com/42/?UTM_Campaign=winter",
    ],
)
def test_clean_url_gives_the_same_job_one_key(same: str) -> None:
    assert clean_url(same) == clean_url("https://jobs.example.com/42")


def test_clean_url_ignores_the_order_of_parameters() -> None:
    assert clean_url(f"{SITE}/view?id=1&lang=en") == clean_url(f"{SITE}/view?lang=en&id=1")


@pytest.mark.parametrize(
    ("one", "other"),
    [
        (f"{SITE}/42", f"{SITE}/43"),
        (f"{SITE}/jobs?gh_jid=1", f"{SITE}/jobs?gh_jid=2"),
        (f"{SITE}/search?currentJobId=1&trk=a", f"{SITE}/search?currentJobId=2&trk=a"),
        (f"{SITE}/view?jk=AbC", f"{SITE}/view?jk=abc"),  # only the host ignores case
        (f"{SITE}/Jobs/a", f"{SITE}/jobs/a"),
        (f"{SITE}/view?id=1", f"{SITE}/view"),
    ],
)
def test_clean_url_keeps_different_jobs_apart(one: str, other: str) -> None:
    assert clean_url(one) != clean_url(other)


# --- Reading ----------------------------------------------------------------------------------


def test_looks_like_job() -> None:
    assert looks_like_job(JOB)
    assert not looks_like_job(SIGN_IN)
    assert not looks_like_job("Requirements: experience, skills, a degree.")  # too short
    assert not looks_like_job("Welcome to our company. " * 100)  # long, but no job


def read(url: str) -> str:
    """A fake web: /login needs a sign-in, /blocked refuses, /bug crashes, the rest are jobs."""
    if "login" in url:
        return SIGN_IN
    if "blocked" in url:
        raise FetchError(f"Could not download {url}: 403")
    if "bug" in url:
        raise RuntimeError("unexpected")
    return f"{JOB} {url}"


def make_inbox(
    tmp_path: Path,
    llm: ScriptedLLM | None = None,
    *,
    run_executor: InlineExecutor | ManualExecutor | None = None,
    read_executor: InlineExecutor | ManualExecutor | None = None,
) -> InboxManager:
    runs = RunManager(
        tmp_path / "data",
        lambda: llm or ScriptedLLM([]),
        out_root=tmp_path / "runs",
        compile_pdf=False,
        embedder=FakeEmbedder(),
        executor=run_executor or InlineExecutor(),
    )
    return InboxManager(runs, reader=read, executor=read_executor or InlineExecutor())


def close(inbox: InboxManager) -> None:
    inbox.close()
    inbox.runs.close()


def add(inbox: InboxManager, *urls: str) -> list[int]:
    return [job.id for job in inbox.add_links("\n".join(urls)).jobs if job.id is not None]


def test_links_are_read_and_one_bad_link_doesnt_stop_the_others(tmp_path: Path) -> None:
    inbox = make_inbox(tmp_path)
    added = inbox.add_links(
        f"{SITE}/1\n\n  {SITE}/login  \nnot a link\nfile:///C:/secret.txt\nhttp://[broken\n"
        f"{SITE}/blocked\n{SITE}/bug\n{SITE}/2"
    )
    assert [skipped.item for skipped in added.skipped] == [
        "not a link",
        "file:///C:/secret.txt",
        "http://[broken",
    ]
    states = {job.url: (job.state, job.error) for job in inbox.store.list_jobs()}
    assert states[f"{SITE}/1"] == states[f"{SITE}/2"] == (InboxState.ready, None)
    for page, reason in [("login", "doesn't look like"), ("blocked", "403"), ("bug", "Couldn't")]:
        state, error = states[f"{SITE}/{page}"]
        assert state == InboxState.needs_text
        assert error is not None and reason in error
    close(inbox)


def test_duplicates_are_skipped(tmp_path: Path) -> None:
    inbox = make_inbox(tmp_path)
    added = inbox.add_links(f"{SITE}/1\n{SITE}/1/?utm_source=x")
    assert (len(added.jobs), added.skipped[0].reason) == (1, "Already in the inbox.")
    assert len(inbox.add_text("A pasted job").jobs) == 1
    assert inbox.add_text("  A pasted job\r\n").jobs == []
    assert inbox.add_file("job.txt", b"A pasted job").jobs == []
    assert inbox.add_text("  ").skipped[0].reason == "It's empty."

    [job_id] = [job.id for job in added.jobs]
    assert job_id is not None
    inbox.remove(job_id)
    assert len(inbox.add_links(f"{SITE}/1").jobs) == 1  # removed, so it can come back
    close(inbox)


def test_pasted_text_is_used_as_it_is(tmp_path: Path) -> None:
    inbox = make_inbox(tmp_path)
    [job_id] = add(inbox, f"{SITE}/login")
    inbox.set_text(job_id, "Short text.")
    job = inbox.get(job_id)
    assert (job.state, job.text, job.error) == (InboxState.ready, "Short text.", None)
    close(inbox)


def test_text_pasted_during_reading_wins(tmp_path: Path) -> None:
    reading = ManualExecutor()
    inbox = make_inbox(tmp_path, read_executor=reading)
    [pasted, removed] = add(inbox, f"{SITE}/1", f"{SITE}/2")
    assert inbox.get(pasted).state == InboxState.reading
    inbox.set_text(pasted, "My text")
    inbox.remove(removed)
    reading.run_next()
    reading.run_next()
    assert inbox.get(pasted).text == "My text"
    assert len(inbox.store.list_jobs()) == 1
    close(inbox)


def test_retry_reads_the_link_again(tmp_path: Path) -> None:
    inbox = make_inbox(tmp_path)
    [job_id] = add(inbox, f"{SITE}/blocked")
    inbox.reader = lambda url: JOB
    inbox.retry(job_id)
    assert inbox.get(job_id).state == InboxState.ready
    [text_only] = [job.id for job in inbox.add_text("Pasted").jobs]
    assert text_only is not None
    with pytest.raises(InboxStateError, match="no link"):
        inbox.retry(text_only)
    close(inbox)


# --- Checking ---------------------------------------------------------------------------------


def run_status(inbox: InboxManager, job_id: int) -> RunStatus:
    run_id = inbox.get(job_id).run_id
    assert run_id is not None
    return inbox.runs.get(run_id).status


def test_check_starts_a_run_per_job_with_the_saved_text(tmp_path: Path) -> None:
    llm = ScriptedLLM([[GOOD_ACME], [GOOD_GLOBEX]])
    inbox = make_inbox(tmp_path, llm)
    ids = add(inbox, f"{SITE}/1", f"{SITE}/2")
    inbox.check([*ids, ids[0]], 64, INPUTS)  # an ID given twice counts once
    assert [run_status(inbox, job_id) for job_id in ids] == [RunStatus.awaiting_review] * 2
    assert len(llm.extract_prompts) == 2
    assert f"{SITE}/1" in llm.extract_prompts[0]  # the text read earlier, not a new download

    [low] = add(inbox, f"{SITE}/3")
    inbox.check([low], 65, INPUTS)  # the scripted analysis scores 64
    assert run_status(inbox, low) == RunStatus.below_fit
    close(inbox)


def test_check_is_all_or_nothing_and_never_twice(tmp_path: Path) -> None:
    inbox = make_inbox(tmp_path, run_executor=ManualExecutor())
    [ready, unread] = add(inbox, f"{SITE}/1", f"{SITE}/login")
    with pytest.raises(InboxStateError, match="no text yet"):
        inbox.check([ready, unread], 55, INPUTS)
    assert inbox.get(ready).run_id is None

    inbox.check([ready], 55, INPUTS)
    with pytest.raises(InboxStateError, match="already been checked"):
        inbox.check([ready], 55, INPUTS)
    with pytest.raises(InboxStateError):
        inbox.set_text(ready, "Other text")
    assert len(inbox.runs.store.list_runs()) == 1
    close(inbox)


def test_a_failed_check_can_be_tried_again(tmp_path: Path) -> None:
    llm = ScriptedLLM([])  # nothing scripted: writing the edits fails
    inbox = make_inbox(tmp_path, llm)
    [job_id] = add(inbox, f"{SITE}/1")
    inbox.check([job_id], 55, INPUTS)
    assert run_status(inbox, job_id) == RunStatus.failed
    llm.plans.append([GOOD_ACME])
    inbox.check([job_id], 55, INPUTS)
    assert run_status(inbox, job_id) == RunStatus.awaiting_review
    close(inbox)


def test_deleting_a_run_removes_its_job_but_not_the_other_way_round(tmp_path: Path) -> None:
    inbox = make_inbox(tmp_path, ScriptedLLM([[GOOD_ACME], [GOOD_GLOBEX]]))
    first, second = add(inbox, f"{SITE}/1", f"{SITE}/2")
    inbox.check([first, second], 55, INPUTS)
    first_run, second_run = inbox.get(first).run_id, inbox.get(second).run_id
    assert first_run is not None and second_run is not None

    inbox.runs.delete(first_run)
    assert [job.id for job in inbox.store.list_jobs()] == [second]
    inbox.remove(second)
    assert inbox.runs.get(second_run).status == RunStatus.awaiting_review
    close(inbox)


# --- Restarts ---------------------------------------------------------------------------------


def test_restart_reads_again_and_frees_interrupted_checks(tmp_path: Path) -> None:
    before = make_inbox(tmp_path, run_executor=ManualExecutor(), read_executor=ManualExecutor())
    [checked, reading] = add(before, f"{SITE}/1", f"{SITE}/2")
    before.set_text(checked, JOB)
    before.check([checked], 55, INPUTS)
    close(before)  # neither the read nor the run ever happened

    llm = ScriptedLLM([[GOOD_ACME]])
    after = make_inbox(tmp_path, llm)
    after.start()
    assert after.get(reading).state == InboxState.ready
    job = after.get(checked)
    assert (job.state, job.run_id) == (InboxState.ready, None)
    assert after.runs.store.list_runs() == []  # the unfinished run is gone
    assert llm.extract_prompts == []  # nothing was paid for without a click

    after.check([checked], 55, INPUTS)
    assert run_status(after, checked) == RunStatus.awaiting_review
    close(after)


def test_restart_leaves_paused_runs_alone(tmp_path: Path) -> None:
    before = make_inbox(tmp_path)
    [job_id] = add(before, f"{SITE}/1")
    before.check([job_id], 65, INPUTS)
    close(before)
    after = make_inbox(tmp_path)
    after.start()
    assert run_status(after, job_id) == RunStatus.below_fit
    close(after)


# --- Over HTTP --------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    inbox = make_inbox(tmp_path, ScriptedLLM([[GOOD_ACME]]))
    app = create_app(inbox.runs, tmp_path / "data", FakeSdk(), inbox=inbox)
    with TestClient(app) as test_client:
        yield test_client


def upload_cv(client: TestClient) -> None:
    client.put("/profile/cv", files={"cv": ("main.tex", SAMPLE.read_bytes(), "text/plain")})


def test_inbox_over_http(client: TestClient) -> None:
    upload_cv(client)
    assert client.get("/inbox").json() == {"jobs": [], "fit_threshold": 55}
    response = client.post(
        "/inbox",
        data={"links": f"{SITE}/1\n{SITE}/login\nnope", "text": "A pasted job"},
        files=[("files", ("a.txt", b"Job A", "text/plain")), ("files", ("b.pdf", b"x", "x/y"))],
    )
    added = response.json()
    assert len(added["jobs"]) == 4
    assert [skipped["item"] for skipped in added["skipped"]] == ["nope", "b.pdf"]
    link, login, pasted, _ = (job["id"] for job in added["jobs"])

    jobs = {job["id"]: job for job in client.get("/inbox").json()["jobs"]}
    assert (jobs[link]["state"], jobs[login]["state"]) == ("ready", "needs_text")
    assert jobs[pasted]["excerpt"] == "A pasted job"
    assert "Sign in" in client.get(f"/inbox/{login}/text").json()["text"]

    assert client.put(f"/inbox/{login}/text", json={"text": "  "}).status_code == 400
    fixed = client.put(f"/inbox/{login}/text", json={"text": "The job"}).json()
    assert (fixed["state"], fixed["error"]) == ("ready", None)

    checked = client.post("/inbox/check", json={"job_ids": [link], "fit_threshold": 65})
    assert checked.status_code == 202
    assert checked.json()["fit_threshold"] == 65  # remembered
    run = next(job for job in checked.json()["jobs"] if job["id"] == link)["run"]
    assert (run["status"], run["fit_score"], run["company"]) == ("below_fit", 64, "Initech Ltd")
    again = client.post("/inbox/check", json={"job_ids": [link], "fit_threshold": 65})
    assert again.status_code == 409

    assert client.post(f"/runs/{run['id']}/tailor").status_code == 202
    jobs = {job["id"]: job for job in client.get("/inbox").json()["jobs"]}
    assert jobs[link]["run"]["status"] == "awaiting_review"

    assert client.delete(f"/inbox/{pasted}").status_code == 204
    assert client.delete(f"/inbox/{pasted}").status_code == 404


def test_the_run_shows_the_gaps(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    finding = {"requirement": "Rust", "kind": "gap", "evidence": [], "note": "Not on the CV"}
    analysis = {
        "findings": [finding, {**finding, "requirement": "Python", "kind": "strength"}],
        "fit_score": 30,
        "fit_reasoning": "",
    }
    monkeypatch.setattr("fakes.ANALYSIS", analysis)
    upload_cv(client)
    [job] = client.post("/inbox", data={"links": f"{SITE}/1"}).json()["jobs"]
    checked = client.post("/inbox/check", json={"job_ids": [job["id"]], "fit_threshold": 55})
    assert checked.json()["jobs"][0]["run"]["gaps"] == ["Rust"]


def test_refused_requests(client: TestClient) -> None:
    assert client.post("/inbox").status_code == 400
    [job] = client.post("/inbox", data={"text": "A job"}).json()["jobs"]
    check: dict[str, Any] = {"job_ids": [job["id"]], "fit_threshold": 55}
    response = client.post("/inbox/check", json=check)
    assert (response.status_code, "No base CV" in response.json()["detail"]) == (400, True)
    upload_cv(client)
    assert client.post("/inbox/check", json={**check, "fit_threshold": 101}).status_code == 422
    assert client.post("/inbox/check", json={**check, "job_ids": []}).status_code == 422
    assert client.post("/inbox/check", json={**check, "job_ids": [99]}).status_code == 404
    assert client.post(f"/inbox/{job['id']}/retry").status_code == 409
    assert client.get("/inbox/99/text").status_code == 404


def test_the_threshold_survives_choosing_a_model(client: TestClient, tmp_path: Path) -> None:
    upload_cv(client)
    [job] = client.post("/inbox", data={"text": "A job"}).json()["jobs"]
    client.post("/inbox/check", json={"job_ids": [job["id"]], "fit_threshold": 70})
    client.put("/settings", json={"model": "claude-new"})
    assert client.get("/inbox").json()["fit_threshold"] == 70
    saved = json.loads((tmp_path / "data" / "settings.json").read_text(encoding="utf-8"))
    assert saved == {"model": "claude-new", "fit_threshold": 70}


def test_the_inbox_needs_the_token(tmp_path: Path) -> None:
    inbox = make_inbox(tmp_path)
    app = create_app(inbox.runs, tmp_path / "data", FakeSdk(), token="secret", inbox=inbox)
    with TestClient(app) as client:
        assert client.get("/inbox").status_code == 401
        headers = {"Authorization": "Bearer secret"}
        assert client.get("/inbox", headers=headers).status_code == 200


def test_four_links_are_read_at_the_same_time(tmp_path: Path) -> None:
    """With the real thread pool. The barrier opens only once four reads have started, so
    reading them one after another would time out."""
    inbox = make_inbox(tmp_path)
    barrier = Barrier(4, timeout=20)

    def read_together(url: str) -> str:
        barrier.wait()
        return JOB

    threaded = InboxManager(inbox.runs, reader=read_together)
    threaded.add_links("\n".join(f"{SITE}/{n}" for n in range(4)))
    assert isinstance(threaded.executor, ThreadPoolExecutor)
    threaded.executor.shutdown(wait=True)
    assert [job.state for job in threaded.store.list_jobs()] == [InboxState.ready] * 4
    close(inbox)
