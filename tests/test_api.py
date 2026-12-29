"""The HTTP API, called through FastAPI's test client (no server, no network)."""

import os
import shutil
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from fakes import GOOD_ACME, FakeEmbedder, FakeSdk, InlineExecutor, ScriptedLLM
from fastapi.testclient import TestClient

from applybot.api import app as api_app
from applybot.api.app import create_app
from applybot.latex.compiler import CompilerNotFoundError
from applybot.service import runs, settings
from applybot.service.keychain import KeychainError
from applybot.service.runs import RunManager

SAMPLE = Path(__file__).parent / "fixtures" / "sample_cv.tex"
JOB_PDF = Path(__file__).parent / "fixtures" / "Job_description_SEGrad_VHI.pdf"


@pytest.fixture(autouse=True)
def keychain(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """A fake keychain and no real .env, so no test sees or changes your real key."""
    stored: dict[str, str] = {}

    def delete() -> bool:
        return stored.pop("key", None) is not None

    monkeypatch.setattr(settings, "load_dotenv", lambda: None)
    monkeypatch.setattr(settings, "load_api_key", lambda: stored.get("key"))
    monkeypatch.setattr(api_app, "save_api_key", lambda key: stored.update(key=key))
    monkeypatch.setattr(api_app, "delete_api_key", delete)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_MODEL", raising=False)
    return stored


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    manager = RunManager(
        tmp_path / "data",
        lambda: ScriptedLLM([[GOOD_ACME]]),
        out_root=tmp_path / "runs",
        compile_pdf=False,
        embedder=FakeEmbedder(),
        executor=InlineExecutor(),  # the run reaches review before POST /runs returns
    )
    # `with` runs the app's startup and shutdown.
    with TestClient(create_app(manager, tmp_path / "data", FakeSdk())) as test_client:
        yield test_client


def cv_upload(tex: bytes | None = None) -> dict[str, tuple[str, bytes, str]]:
    return {"cv": ("main.tex", tex if tex is not None else SAMPLE.read_bytes(), "text/plain")}


def start(client: TestClient, **form: str) -> int:
    response = client.post("/runs", files=cv_upload(), data=form or {"job_text": "Backend job"})
    assert response.status_code == 202, response.text
    run_id: int = response.json()["id"]
    return run_id


def test_health(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_low_fit_run_over_http(client: TestClient) -> None:
    run_id = start(client, job_text="Backend job", fit_threshold="65")
    run = client.get(f"/runs/{run_id}").json()
    assert (run["status"], run["fit_score"], run["fit_threshold"]) == ("below_fit", 64, 65)
    assert client.get(f"/runs/{run_id}/review").status_code == 409

    assert client.post(f"/runs/{run_id}/dismiss").json()["status"] == "dismissed"
    assert client.post(f"/runs/{run_id}/dismiss").status_code == 409
    response = client.post(f"/runs/{run_id}/tailor")
    assert (response.status_code, response.json()) == (202, {"id": run_id, "status": "queued"})
    assert client.get(f"/runs/{run_id}").json()["status"] == "awaiting_review"
    assert client.post(f"/runs/{run_id}/tailor").status_code == 409
    assert client.post("/runs/999/tailor").status_code == 404


@pytest.mark.parametrize("threshold", ["-1", "101", "high"])
def test_bad_fit_threshold_is_refused(client: TestClient, threshold: str) -> None:
    form = {"job_text": "Backend job", "fit_threshold": threshold}
    assert client.post("/runs", files=cv_upload(), data=form).status_code == 422


def test_full_run_over_http(client: TestClient) -> None:
    run_id = start(client, job_text="Backend job", facts="I know Rust.", custom_prompt="Be brief.")

    run = client.get(f"/runs/{run_id}").json()
    assert run["status"] == "awaiting_review"
    assert run["step"] == "Waiting for review"
    assert (run["company"], run["fit_score"], run["has_pdf"]) == ("Initech Ltd", 64, False)

    review = client.get(f"/runs/{run_id}/review").json()
    assert review["plan"]["edits"][0]["block_id"] == GOOD_ACME["block_id"]
    assert review["can_approve"] is True
    assert review["analysis"]["fit_score"] == 64
    assert {
        "block_id": "exp.acme-corp.1",
        "where": "Experience > Acme Corp",
        "kind": "item",
    }.items() <= next(b for b in review["blocks"] if b["block_id"] == "exp.acme-corp.1").items()

    response = client.post(f"/runs/{run_id}/decision", json={"action": "approve"})
    assert response.status_code == 202
    assert response.json() == {"id": run_id, "status": "queued"}

    run = client.get(f"/runs/{run_id}").json()
    assert run["status"] == "completed"
    assert run["has_report"] is True
    report = client.get(f"/runs/{run_id}/report")
    assert report.headers["content-type"].startswith("text/markdown")
    assert "Tailoring report" in report.text
    assert client.get(f"/runs/{run_id}/pdf").status_code == 404  # compiling was off

    [summary] = client.get("/runs").json()
    assert (summary["id"], summary["status"]) == (run_id, "completed")


def test_job_file_upload(client: TestClient) -> None:
    files = {**cv_upload(), "job_file": ("job.txt", b"Backend Engineer\r\nPython", "text/plain")}
    response = client.post("/runs", files=files)
    assert response.status_code == 202
    assert client.get(f"/runs/{response.json()['id']}").json()["status"] == "awaiting_review"


@pytest.mark.skipif(not JOB_PDF.exists(), reason="fixture posting not present")
def test_job_pdf_upload(client: TestClient) -> None:
    files = {**cv_upload(), "job_file": ("vhi.pdf", JOB_PDF.read_bytes(), "application/pdf")}
    assert client.post("/runs", files=files).status_code == 202


@pytest.mark.parametrize(
    ("form", "files", "message"),
    [
        ({}, {}, "exactly one of"),
        ({"job_text": "a", "job_url": "https://x.test/job"}, {}, "exactly one of"),
        ({"job_url": "C:/Users/someone/secrets.txt"}, {}, "must start with http"),
        ({}, {"job_file": ("job.pdf", b"not a pdf", "application/pdf")}, "as a PDF"),
        ({}, {"job_file": ("job.txt", b"   ", "text/plain")}, "is empty"),
    ],
)
def test_bad_job_input(
    client: TestClient, form: dict[str, str], files: dict[str, tuple[str, bytes, str]], message: str
) -> None:
    response = client.post("/runs", files={**cv_upload(), **files}, data=form)
    assert response.status_code == 400
    assert message in response.json()["detail"]
    assert client.get("/runs").json() == []  # nothing was started


@pytest.mark.parametrize(
    ("tex", "message"),
    [(b"\xff\xfe not utf-8", "UTF-8"), (b"no document here", "begin{document}")],
)
def test_bad_cv(client: TestClient, tex: bytes, message: str) -> None:
    response = client.post("/runs", files=cv_upload(tex), data={"job_text": "Backend job"})
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_no_cv_anywhere(client: TestClient) -> None:
    """No CV in the request and none saved in the profile."""
    response = client.post("/runs", data={"job_text": "Backend job"})
    assert response.status_code == 400
    assert "upload one to your profile" in response.json()["detail"]


def test_unknown_run(client: TestClient) -> None:
    for path in ("/runs/42", "/runs/42/review", "/runs/42/pdf", "/runs/42/report"):
        response = client.get(path)
        assert response.status_code == 404, path
        assert "42" in response.json()["detail"]


def test_review_and_decision_only_while_waiting(client: TestClient) -> None:
    run_id = start(client)
    client.post(f"/runs/{run_id}/decision", json={"action": "approve"})

    assert client.get(f"/runs/{run_id}/review").status_code == 409
    response = client.post(f"/runs/{run_id}/decision", json={"action": "approve"})
    assert response.status_code == 409
    assert "isn't waiting for review" in response.json()["detail"]


def test_decision_is_validated(client: TestClient) -> None:
    run_id = start(client)
    response = client.post(f"/runs/{run_id}/decision", json={"action": "maybe"})
    assert response.status_code == 422
    assert client.get(f"/runs/{run_id}").json()["status"] == "awaiting_review"


def test_hand_edit_over_http(client: TestClient) -> None:
    run_id = start(client)
    own = {**GOOD_ACME, "new_text": GOOD_ACME["new_text"].replace("Redis-backed", "Rust")}
    decision = {"action": "edit", "plan": {"edits": [own]}}
    assert client.post(f"/runs/{run_id}/decision", json=decision).status_code == 202

    review = client.get(f"/runs/{run_id}/review").json()
    assert review["can_approve"] is True  # a new skill in your own edit only warns
    [problem] = [p for p in review["entries"][0]["problems"] if p["rule"] == "new_skill"]
    assert problem["severity"] == "warning"


HAS_COMPILER = bool(shutil.which("tectonic") or shutil.which("latexmk"))
REQUIRE_LATEX = os.environ.get("REQUIRE_LATEX") == "1"


def wait_for(client: TestClient, run_id: int, status: str, timeout: float = 60) -> dict[str, Any]:
    """Poll GET /runs/{id} the way the app will, until the run reaches `status`."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run: dict[str, Any] = client.get(f"/runs/{run_id}").json()
        if run["status"] == status:
            return run
        assert run["status"] in ("queued", "running", "awaiting_review"), run
        time.sleep(0.05)
    raise AssertionError(f"run {run_id} never reached {status}")


def real_worker_client(tmp_path: Path, compile_pdf: bool) -> TestClient:
    manager = RunManager(
        tmp_path / "data",
        lambda: ScriptedLLM([[GOOD_ACME]]),
        out_root=tmp_path / "runs",
        compile_pdf=compile_pdf,
        embedder=FakeEmbedder(),
    )  # no executor given: the real background thread, as in `applybot serve`
    return TestClient(create_app(manager, tmp_path / "data", FakeSdk()))


def test_real_background_worker(tmp_path: Path) -> None:
    """Requests read the database while the worker thread writes to it."""
    with real_worker_client(tmp_path, compile_pdf=False) as client:
        run_id = start(client)
        wait_for(client, run_id, "awaiting_review")
        client.post(f"/runs/{run_id}/decision", json={"action": "approve"})
        run = wait_for(client, run_id, "completed")
        assert run["has_report"] is True


@pytest.mark.skipif(not HAS_COMPILER and not REQUIRE_LATEX, reason="no LaTeX compiler installed")
def test_pdf_download(tmp_path: Path) -> None:
    with real_worker_client(tmp_path, compile_pdf=True) as client:
        run_id = start(client)
        wait_for(client, run_id, "awaiting_review", timeout=180)
        client.post(f"/runs/{run_id}/decision", json={"action": "approve"})
        run = wait_for(client, run_id, "completed", timeout=180)
        assert run["has_pdf"] is True and run["tailored_pages"] == 1

        response = client.get(f"/runs/{run_id}/pdf")
        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert response.content.startswith(b"%PDF")


# --- Settings ----------------------------------------------------------------------------

KEY = "sk-ant-test-0123456789"


def test_settings_start_empty(client: TestClient) -> None:
    assert client.get("/settings").json() == {
        "model": None, "api_key_set": False, "api_key_source": None,
    }  # fmt: skip


def test_save_key_and_model(client: TestClient, keychain: dict[str, str]) -> None:
    response = client.put("/settings", json={"api_key": KEY, "model": "claude-new"})
    assert response.status_code == 200
    assert response.json() == {
        "model": "claude-new", "api_key_set": True, "api_key_source": "keychain",
    }  # fmt: skip
    assert keychain == {"key": KEY}
    assert client.get("/settings").json()["model"] == "claude-new"


def test_the_key_never_comes_back(client: TestClient) -> None:
    responses = [
        client.put("/settings", json={"api_key": KEY}),
        client.get("/settings"),
        client.get("/settings/models"),
        client.put("/settings", json={"api_key": ""}),  # an error response too
    ]
    for response in responses:
        assert KEY not in response.text


def test_rejected_key_is_not_saved(tmp_path: Path, keychain: dict[str, str]) -> None:
    rejection = anthropic.AuthenticationError(
        "invalid x-api-key",
        response=httpx2.Response(401, request=httpx2.Request("GET", "https://x.test")),
        body=None,
    )
    manager = RunManager(tmp_path / "data", lambda: ScriptedLLM([]), executor=InlineExecutor())
    with TestClient(create_app(manager, tmp_path / "data", FakeSdk(rejection))) as client:
        response = client.put("/settings", json={"api_key": "sk-wrong"})
    assert response.status_code == 400
    assert "rejected" in response.json()["detail"]
    assert keychain == {}


def test_unreachable_anthropic_is_503(tmp_path: Path, keychain: dict[str, str]) -> None:
    error = anthropic.APIConnectionError(request=httpx2.Request("GET", "https://x.test"))
    manager = RunManager(tmp_path / "data", lambda: ScriptedLLM([]), executor=InlineExecutor())
    with TestClient(create_app(manager, tmp_path / "data", FakeSdk(error))) as client:
        assert client.put("/settings", json={"api_key": KEY}).status_code == 503
    assert keychain == {}


def test_no_keychain_is_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def no_keychain(key: str) -> None:
        raise KeychainError("This computer has no keychain to store the key in.")

    monkeypatch.setattr(api_app, "save_api_key", no_keychain)
    response = client.put("/settings", json={"api_key": KEY})
    assert response.status_code == 503
    assert "no keychain" in response.json()["detail"]


def test_key_from_environment_is_reported(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    assert client.get("/settings").json()["api_key_source"] == "environment"


def test_delete_key(client: TestClient) -> None:
    client.put("/settings", json={"api_key": KEY})
    assert client.delete("/settings/api-key").json() == {"deleted": True}
    assert client.delete("/settings/api-key").json() == {"deleted": False}
    assert client.get("/settings").json()["api_key_set"] is False


def test_models_list(client: TestClient) -> None:
    assert client.get("/settings/models").status_code == 400  # no key yet
    client.put("/settings", json={"api_key": KEY})
    assert client.get("/settings/models").json() == [
        {"id": "claude-new", "display_name": "Claude New"}
    ]


def test_clearing_the_model(client: TestClient) -> None:
    client.put("/settings", json={"model": "claude-new"})
    assert client.put("/settings", json={"model": ""}).json()["model"] is None


# --- Preview -----------------------------------------------------------------------------


@pytest.mark.skipif(not HAS_COMPILER and not REQUIRE_LATEX, reason="no LaTeX compiler installed")
def test_preview_returns_a_pdf(client: TestClient) -> None:
    run_id = start(client)
    response = client.post(f"/runs/{run_id}/preview", json={"edits": [GOOD_ACME]})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    assert client.get(f"/runs/{run_id}").json()["status"] == "awaiting_review"


def test_preview_reports_problems(client: TestClient) -> None:
    run_id = start(client)
    broken = {**GOOD_ACME, "new_text": GOOD_ACME["new_text"] + "}"}
    response = client.post(f"/runs/{run_id}/preview", json={"edits": [broken]})
    assert response.status_code == 422
    body = response.json()
    assert body["detail"] == "The edits have errors."
    assert [p["rule"] for p in body["problems"]] == ["braces"]


def test_preview_only_while_waiting_for_review(client: TestClient) -> None:
    run_id = start(client)
    client.post(f"/runs/{run_id}/decision", json={"action": "approve"})
    assert client.post(f"/runs/{run_id}/preview", json={"edits": []}).status_code == 409


def test_preview_without_a_compiler(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(path: Path) -> None:
        raise CompilerNotFoundError("Install Tectonic to compile LaTeX.")

    monkeypatch.setattr(runs, "compile_tex", missing)
    run_id = start(client)
    response = client.post(f"/runs/{run_id}/preview", json={"edits": [GOOD_ACME]})
    assert response.status_code == 503
    assert "Tectonic" in response.json()["detail"]


# --- CORS and docs -----------------------------------------------------------------------


def preflight(client: TestClient, origin: str) -> httpx2.Response:
    """What a browser sends before letting a web page call the API."""
    headers = {"Origin": origin, "Access-Control-Request-Method": "POST"}
    return client.options("/runs", headers=headers)


def test_cors_allows_the_frontend(client: TestClient) -> None:
    response = preflight(client, "http://localhost:5173")
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    on_get = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert on_get.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_blocks_other_websites(client: TestClient) -> None:
    response = preflight(client, "https://evil.example")
    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_cors_origins_are_configurable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APPLYBOT_CORS_ORIGINS", "http://tauri.localhost, http://localhost:1420")
    manager = RunManager(tmp_path / "data", lambda: ScriptedLLM([]), executor=InlineExecutor())
    with TestClient(create_app(manager, tmp_path / "data", FakeSdk())) as client:
        assert preflight(client, "http://localhost:1420").status_code == 200
        assert preflight(client, "http://localhost:5173").status_code == 400


def test_every_route_is_documented(client: TestClient) -> None:
    paths = client.get("/openapi.json").json()["paths"]
    for path, methods in paths.items():
        for method, operation in methods.items():
            assert operation.get("summary") and operation.get("tags"), f"{method} {path}"
    preview = paths["/runs/{run_id}/preview"]["post"]["responses"]
    assert {"200", "409", "422", "503"} <= preview.keys()
    assert "application/pdf" in preview["200"]["content"]


# --- Deleting and exporting runs ---------------------------------------------------------


def test_delete_a_run(client: TestClient) -> None:
    run_id = start(client)
    client.post(f"/runs/{run_id}/decision", json={"action": "approve"})
    assert client.delete(f"/runs/{run_id}").status_code == 204
    assert client.get(f"/runs/{run_id}").status_code == 404
    assert client.delete(f"/runs/{run_id}").status_code == 404
    assert client.get("/runs").json() == []


def test_export_a_run(client: TestClient, tmp_path: Path) -> None:
    run_id = start(client)
    out = tmp_path / "exported"
    out.mkdir()
    assert client.post(f"/runs/{run_id}/export", json={"folder": str(out)}).status_code == 404

    client.post(f"/runs/{run_id}/decision", json={"action": "approve"})
    response = client.post(f"/runs/{run_id}/export", json={"folder": str(out)})
    assert response.status_code == 200
    assert sorted(Path(path).name for path in response.json()["files"]) == [
        "Initech Ltd - Backend Engineer - report.md",
        "Initech Ltd - Backend Engineer.tex",
    ]

    missing = client.post(f"/runs/{run_id}/export", json={"folder": str(tmp_path / "nope")})
    assert missing.status_code == 400
    assert "No such folder" in missing.json()["detail"]
