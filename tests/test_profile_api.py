"""The saved profile (CV, facts, instructions), runs started from it, the per-launch token
and serving the frontend."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fakes import GOOD_ACME, FakeEmbedder, FakeSdk, InlineExecutor, ScriptedLLM
from fastapi.testclient import TestClient

from applybot.api.app import create_app
from applybot.service.profile import facts_text
from applybot.service.runs import RunManager
from applybot.storage.models import Fact, FactKind

SAMPLE = Path(__file__).parent / "fixtures" / "sample_cv.tex"
TOKEN = "test-token-123"


def make_client(
    tmp_path: Path, llm: ScriptedLLM, *, token: str | None = None, frontend: Path | None = None
) -> TestClient:
    manager = RunManager(
        tmp_path / "data",
        lambda: llm,
        out_root=tmp_path / "runs",
        compile_pdf=False,
        embedder=FakeEmbedder(),
        executor=InlineExecutor(),
    )
    app = create_app(manager, tmp_path / "data", FakeSdk(), token=token, frontend=frontend)
    return TestClient(app)


@pytest.fixture
def llm() -> ScriptedLLM:
    return ScriptedLLM([[GOOD_ACME]])


@pytest.fixture
def client(tmp_path: Path, llm: ScriptedLLM) -> Iterator[TestClient]:
    with make_client(tmp_path, llm) as test_client:
        yield test_client


def upload_cv(
    client: TestClient, tex: bytes | None = None, name: str = "main.tex"
) -> dict[str, Any]:
    files = {"cv": (name, tex if tex is not None else SAMPLE.read_bytes(), "text/plain")}
    response = client.put("/profile/cv", files=files)
    assert response.status_code == 200, response.text
    result: dict[str, Any] = response.json()
    return result


# --- Profile ------------------------------------------------------------------------------


def test_profile_starts_empty(client: TestClient) -> None:
    assert client.get("/profile").json() == {"cv": None, "facts": [], "instructions": ""}


def test_upload_cv(client: TestClient) -> None:
    profile = upload_cv(client, name="my_cv.tex")
    assert profile["cv"]["filename"] == "my_cv.tex"
    assert client.get("/profile").json()["cv"] == profile["cv"]


def test_same_cv_twice_is_stored_once(client: TestClient) -> None:
    first = upload_cv(client)["cv"]["id"]
    other = upload_cv(client, tex=SAMPLE.read_bytes() + b"% another version\n")["cv"]["id"]
    again = upload_cv(client)["cv"]["id"]  # the first file again
    assert other != first
    assert again == first  # found by its content hash, not stored a second time


@pytest.mark.parametrize(
    ("tex", "message"),
    [(b"\xff\xfe not utf-8", "UTF-8"), (b"no document here", "begin{document}")],
)
def test_invalid_cv_is_rejected(client: TestClient, tex: bytes, message: str) -> None:
    response = client.put("/profile/cv", files={"cv": ("cv.tex", tex, "text/plain")})
    assert response.status_code == 400
    assert message in response.json()["detail"]
    assert client.get("/profile").json()["cv"] is None


def test_facts_crud(client: TestClient) -> None:
    rust = client.post("/profile/facts", json={"kind": "project", "text": "  Rust CLI tool  "})
    assert rust.status_code == 201
    course = client.post("/profile/facts", json={"kind": "course", "text": "Distributed Systems"})
    rust_id, course_id = rust.json()["id"], course.json()["id"]
    assert rust.json()["text"] == "Rust CLI tool"  # trimmed

    changed = client.put(f"/profile/facts/{rust_id}", json={"kind": "skill", "text": "Rust"})
    assert changed.json() == {"id": rust_id, "kind": "skill", "text": "Rust", "position": 1}
    assert client.delete(f"/profile/facts/{course_id}").status_code == 204

    facts = client.get("/profile").json()["facts"]
    assert [(f["kind"], f["text"]) for f in facts] == [("skill", "Rust")]


def test_fact_errors(client: TestClient) -> None:
    assert client.put("/profile/facts/9", json={"kind": "skill", "text": "x"}).status_code == 404
    assert client.delete("/profile/facts/9").status_code == 404
    assert client.post("/profile/facts", json={"kind": "hobby", "text": "x"}).status_code == 422
    assert client.post("/profile/facts", json={"kind": "skill", "text": ""}).status_code == 422


def test_facts_keep_their_order(client: TestClient) -> None:
    for text in ["first", "second", "third"]:
        client.post("/profile/facts", json={"kind": "other", "text": text})
    facts = client.get("/profile").json()["facts"]
    assert [f["text"] for f in facts] == ["first", "second", "third"]
    assert [f["position"] for f in facts] == [1, 2, 3]


def test_instructions(client: TestClient) -> None:
    response = client.put("/profile/instructions", json={"instructions": " Be concise. "})
    assert response.json()["instructions"] == "Be concise."


# --- Runs from the profile ----------------------------------------------------------------


def test_run_uses_the_saved_profile(client: TestClient, llm: ScriptedLLM) -> None:
    upload_cv(client)
    client.post("/profile/facts", json={"kind": "project", "text": "Built a Rust CLI tool"})
    client.put("/profile/instructions", json={"instructions": "Be concise."})

    response = client.post("/runs", data={"job_text": "Backend engineer"})
    assert response.status_code == 202
    run = client.get(f"/runs/{response.json()['id']}").json()
    assert run["status"] == "awaiting_review"
    assert "Projects:\n- Built a Rust CLI tool" in llm.edit_prompts[0]
    assert "<user_preferences>\nBe concise.\n</user_preferences>" in llm.edit_systems[0]


def test_request_values_override_the_profile(client: TestClient, llm: ScriptedLLM) -> None:
    upload_cv(client)
    client.put("/profile/instructions", json={"instructions": "Be concise."})
    form = {"job_text": "Backend engineer", "facts": "Knows Go.", "custom_prompt": "Be formal."}
    assert client.post("/runs", data=form).status_code == 202
    assert "Knows Go." in llm.edit_prompts[0]
    assert "Be formal." in llm.edit_systems[0]
    assert "Be concise." not in llm.edit_systems[0]
    # (An empty form field counts as not sent, so it falls back to the profile.)


def test_facts_text_groups_by_kind() -> None:
    def fact(kind: FactKind, text: str) -> Fact:
        return Fact(kind=kind, text=text, position=0, created_at=None)  # type: ignore[arg-type]

    text = facts_text([
        fact(FactKind.skill, "Rust"),
        fact(FactKind.project, "A CLI tool"),
        fact(FactKind.skill, "Go"),
        fact(FactKind.other, "   "),  # blank facts are left out
    ])  # fmt: skip
    assert text == "Projects:\n- A CLI tool\n\nSkills:\n- Rust\n- Go"
    assert facts_text([]) == ""


# --- The per-launch token -----------------------------------------------------------------


def test_token_required_on_the_api(tmp_path: Path, llm: ScriptedLLM) -> None:
    with make_client(tmp_path, llm, token=TOKEN) as client:
        assert client.get("/profile").status_code == 401
        wrong = client.get("/profile", headers={"Authorization": "Bearer nope"})
        assert wrong.status_code == 401
        assert wrong.json() == {"detail": "Missing or wrong token."}
        right = client.get("/profile", headers={"Authorization": f"Bearer {TOKEN}"})
        assert right.status_code == 200
        for path in ("/runs", "/settings", "/openapi.json", "/docs"):
            assert client.get(path).status_code == 401, path


def test_health_and_the_app_need_no_token(tmp_path: Path, llm: ScriptedLLM) -> None:
    with make_client(tmp_path, llm, token=TOKEN) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/").status_code == 200  # the page itself; it then sends the token


def test_no_token_in_development(client: TestClient) -> None:
    assert client.get("/profile").status_code == 200


# --- Serving the frontend -----------------------------------------------------------------


def test_built_frontend_is_served(tmp_path: Path, llm: ScriptedLLM) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<title>ApplyBot UI</title>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    with make_client(tmp_path, llm, frontend=dist) as client:
        assert "ApplyBot UI" in client.get("/").text
        assert client.get("/assets/app.js").text == "console.log(1)"
        assert client.get("/health").json() == {"status": "ok"}  # the API still wins


def test_placeholder_without_a_build(tmp_path: Path, llm: ScriptedLLM) -> None:
    with make_client(tmp_path, llm, frontend=tmp_path / "missing") as client:
        assert "npm run build" in client.get("/").text
