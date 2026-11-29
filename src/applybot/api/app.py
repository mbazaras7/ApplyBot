"""The HTTP API: a thin layer that turns requests into RunManager calls.

Every endpoint is a plain `def`: FastAPI runs those in a thread pool, which suits code
that blocks on SQLite. The tailoring itself happens in the RunManager's worker thread,
so no request waits for the LLM; clients poll GET /runs/{id} instead.
"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

import anthropic
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response

from applybot.agent.state import ReviewDecision
from applybot.api.schemas import (
    Accepted,
    ErrorDetail,
    KeyDeleted,
    PreviewFailure,
    RunCreated,
    RunDetail,
    SettingsUpdate,
    SettingsView,
)
from applybot.latex.compiler import CompilerNotFoundError
from applybot.latex.parser import LatexParseError, parse
from applybot.review.diff import ReviewRequest
from applybot.service.keychain import KeychainError, delete_api_key, save_api_key
from applybot.service.runs import (
    PreviewError,
    RunInputs,
    RunManager,
    RunNotFoundError,
    RunStateError,
)
from applybot.service.settings import (
    AnthropicUnreachableError,
    InvalidKeyError,
    ModelChoice,
    SdkFactory,
    Settings,
    list_models,
    resolve_api_key,
    resolve_model,
    save_settings,
)
from applybot.storage.models import RunStatus, RunSummary
from applybot.tools.fetch_job import FetchError, file_to_text
from applybot.tools.generate_edits import EditPlan

OptionalText = Annotated[str | None, Form()]
DEV_ORIGIN = "http://localhost:5173"  # Vite, the React development server (M10)
# How error and PDF responses look, for the generated docs at /docs.
ERROR: dict[str, Any] = {"model": ErrorDetail}
PDF: dict[str, Any] = {"content": {"application/pdf": {}}, "description": "A PDF file."}


def create_app(
    manager: RunManager, data_folder: Path, sdk_factory: SdkFactory = anthropic.Anthropic
) -> FastAPI:
    """The API over `manager`'s runs, with settings kept in `data_folder`.

    `sdk_factory` makes the Anthropic client used to check keys and list models
    (a fake in tests).
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        yield
        manager.close()  # on shutdown: let the running step finish, close the files

    app = FastAPI(title="ApplyBot", lifespan=lifespan)
    # CORS: a browser only lets a web page (the React app) call this API if the API names
    # the page's origin as allowed. Any other website open in the browser stays blocked.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type"],
    )

    # Errors from the service become HTTP status codes in one place.
    @app.exception_handler(RunNotFoundError)
    def not_found(request: Request, error: RunNotFoundError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status.HTTP_404_NOT_FOUND)

    @app.exception_handler(RunStateError)
    def conflict(request: Request, error: RunStateError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status.HTTP_409_CONFLICT)

    @app.exception_handler(InvalidKeyError)
    def invalid_key(request: Request, error: InvalidKeyError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status.HTTP_400_BAD_REQUEST)

    @app.exception_handler(PreviewError)
    def preview_failed(request: Request, error: PreviewError) -> JSONResponse:
        problems = [p.model_dump() for p in error.problems]
        return JSONResponse(
            {"detail": str(error), "problems": problems},
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        )

    @app.exception_handler(AnthropicUnreachableError)
    @app.exception_handler(KeychainError)
    @app.exception_handler(CompilerNotFoundError)
    def unavailable(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)

    @app.get("/health", tags=["health"], summary="Check the server is running")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post(
        "/runs",
        status_code=status.HTTP_202_ACCEPTED,
        tags=["runs"],
        summary="Start tailoring a CV to a job",
        responses={400: ERROR},
    )
    def start_run(
        cv: Annotated[UploadFile, File(description="The LaTeX CV (main.tex).")],
        facts: Annotated[str, Form()] = "",
        custom_prompt: Annotated[str, Form()] = "",
        job_url: OptionalText = None,
        job_text: OptionalText = None,
        job_file: Annotated[UploadFile | None, File()] = None,
    ) -> RunCreated:
        """Start tailoring; the run continues in the background."""
        if sum(x is not None for x in (job_url, job_text, job_file)) != 1:
            raise bad_request("Give exactly one of job_url, job_text or job_file.")
        # Only web addresses: a file path here would let a caller read the server's files.
        if job_url is not None and not job_url.startswith(("http://", "https://")):
            raise bad_request("job_url must start with http:// or https://.")
        try:
            cv_tex = cv.file.read().decode("utf-8")
            parse(cv_tex)  # reject a CV that can't be parsed now, not minutes later
            if job_file is not None:
                job_text = file_to_text(job_file.filename or "job", job_file.file.read())
        except UnicodeDecodeError as error:
            raise bad_request("The CV must be a UTF-8 text file.") from error
        except (LatexParseError, FetchError) as error:
            raise bad_request(str(error)) from error

        inputs = RunInputs(
            cv_tex=cv_tex,
            facts=facts,
            custom_prompt=custom_prompt,
            job_source=job_url,
            job_text=job_text,
        )
        return RunCreated(id=manager.submit(inputs))

    @app.get("/runs", tags=["runs"], summary="List past runs, newest first")
    def list_runs(limit: int = 50) -> list[RunSummary]:
        return manager.store.list_runs(limit)

    @app.get(
        "/runs/{run_id}",
        tags=["runs"],
        summary="A run's progress and results",
        responses={404: ERROR},
    )
    def get_run(run_id: int) -> RunDetail:
        return RunDetail.of(manager.get(run_id))

    @app.get(
        "/runs/{run_id}/review",
        tags=["review"],
        summary="The edits waiting for review",
        responses={404: ERROR, 409: ERROR},
    )
    def get_review(run_id: int) -> ReviewRequest:
        return manager.review(run_id)

    @app.post(
        "/runs/{run_id}/decision",
        status_code=status.HTTP_202_ACCEPTED,
        tags=["review"],
        summary="Approve, edit or reject the edits",
        responses={404: ERROR, 409: ERROR},
    )
    def decide(run_id: int, decision: ReviewDecision) -> Accepted:
        """Approve, reject (with a comment) or send hand-edited text."""
        manager.decide(run_id, decision)
        return Accepted(id=run_id, status=RunStatus.queued)

    @app.post(
        "/runs/{run_id}/preview",
        response_class=Response,
        tags=["review"],
        summary="Compile a PDF with these edits, without saving them",
        responses={
            200: PDF,
            404: ERROR,
            409: ERROR,
            422: {"model": PreviewFailure},
            503: ERROR,
        },
    )
    def preview(run_id: int, plan: EditPlan) -> Response:
        """The CV compiled with these edits, as a PDF. Changes nothing in the run."""
        return Response(manager.preview(run_id, plan), media_type="application/pdf")

    @app.get(
        "/runs/{run_id}/pdf",
        response_class=Response,
        tags=["runs"],
        summary="The tailored CV as a PDF",
        responses={200: PDF, 404: ERROR},
    )
    def get_pdf(run_id: int) -> Response:
        pdf = manager.get(run_id).tailored_pdf
        if pdf is None:
            raise not_ready(run_id, "PDF")
        return Response(pdf, media_type="application/pdf")

    @app.get(
        "/runs/{run_id}/report",
        response_class=PlainTextResponse,
        tags=["runs"],
        summary="The run's report, as Markdown",
        responses={404: ERROR},
    )
    def get_report(run_id: int) -> PlainTextResponse:
        report = manager.get(run_id).report_md
        if report is None:
            raise not_ready(run_id, "report")
        return PlainTextResponse(report, media_type="text/markdown")

    def settings_view() -> SettingsView:
        key, source = resolve_api_key()
        return SettingsView(
            model=resolve_model(data_folder), api_key_set=key is not None, api_key_source=source
        )

    @app.get("/settings", tags=["settings"], summary="The current settings (never the key)")
    def get_settings() -> SettingsView:
        return settings_view()

    @app.put(
        "/settings",
        tags=["settings"],
        summary="Change the model and/or the API key",
        responses={400: ERROR, 503: ERROR},
    )
    def update_settings(update: SettingsUpdate) -> SettingsView:
        """Change the model and/or the API key. A new key is checked with Anthropic first,
        and nothing is saved if it's rejected."""
        if update.api_key is not None:
            key = update.api_key.get_secret_value().strip()
            if not key:
                raise bad_request("The API key is empty.")
            list_models(key, sdk_factory)  # raises if Anthropic rejects it
            save_api_key(key)
        if update.model is not None:
            save_settings(data_folder, Settings(model=update.model.strip() or None))
        return settings_view()

    @app.delete("/settings/api-key", tags=["settings"], summary="Remove the stored API key")
    def remove_api_key() -> KeyDeleted:
        return KeyDeleted(deleted=delete_api_key())

    @app.get(
        "/settings/models",
        tags=["settings"],
        summary="The models the API key can use",
        responses={400: ERROR, 503: ERROR},
    )
    def get_models() -> list[ModelChoice]:
        """The models the current key can use, for choosing one."""
        key, _ = resolve_api_key()
        if key is None:
            raise bad_request("No API key: add one first.")
        return list_models(key, sdk_factory)

    return app


def cors_origins() -> list[str]:
    """Origins allowed to call the API from a browser: APPLYBOT_CORS_ORIGINS
    (comma-separated), by default the frontend's development server."""
    value = os.environ.get("APPLYBOT_CORS_ORIGINS", DEV_ORIGIN)
    return [origin.strip() for origin in value.split(",") if origin.strip()]


def bad_request(message: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, message)


def not_ready(run_id: int, what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"Run {run_id} has no {what} yet.")
