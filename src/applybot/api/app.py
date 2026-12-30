"""The HTTP API: a thin layer that turns requests into RunManager calls.

Every endpoint is a plain `def`: FastAPI runs those in a thread pool, which suits code
that blocks on SQLite. The tailoring itself happens in the RunManager's worker thread,
so no request waits for the LLM; clients poll GET /runs/{id} instead.
"""

import os
import secrets
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

import anthropic
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from applybot.agent.state import ReviewDecision
from applybot.api.schemas import (
    Accepted,
    CvSummary,
    ErrorDetail,
    ExportRequest,
    ExportResult,
    FactIn,
    FactView,
    InboxAdded,
    InboxCheck,
    InboxJobView,
    InboxSkipped,
    InboxText,
    InboxView,
    InstructionsUpdate,
    KeyDeleted,
    PreviewFailure,
    ProfileView,
    RunCreated,
    RunDetail,
    SettingsUpdate,
    SettingsView,
)
from applybot.latex.compiler import CompilerNotFoundError
from applybot.latex.parser import LatexParseError, parse
from applybot.review.diff import ReviewRequest
from applybot.service.inbox import Added, InboxJobNotFoundError, InboxManager, InboxStateError
from applybot.service.keychain import KeychainError, delete_api_key, save_api_key
from applybot.service.profile import NoCvError, profile_inputs
from applybot.service.runs import (
    ExportError,
    PreviewError,
    RunManager,
    RunNotFoundError,
    RunStateError,
)
from applybot.service.settings import (
    AnthropicUnreachableError,
    InvalidKeyError,
    ModelChoice,
    SdkFactory,
    list_models,
    load_settings,
    resolve_api_key,
    resolve_model,
    update_settings,
)
from applybot.storage.models import RunStatus, RunSummary
from applybot.storage.profile import ProfileStore
from applybot.tools.fetch_job import FetchError, file_to_text
from applybot.tools.generate_edits import EditPlan

OptionalText = Annotated[str | None, Form()]
DEV_ORIGIN = "http://localhost:5173"  # Vite, the React development server
# With a token, every path starting with one of these needs it (not /health or the app).
PROTECTED = ("/runs", "/inbox", "/settings", "/profile", "/docs", "/redoc", "/openapi.json")
PLACEHOLDER = """<!doctype html><title>ApplyBot</title>
<body style="font-family: system-ui; margin: 3rem">
<h1>ApplyBot is running</h1>
<p>The interface hasn't been built yet. In the <code>frontend</code> folder, run
<code>npm run build</code>, then start ApplyBot again.</p></body>"""
# How error and PDF responses look, for the generated docs at /docs.
ERROR: dict[str, Any] = {"model": ErrorDetail}
PDF: dict[str, Any] = {"content": {"application/pdf": {}}, "description": "A PDF file."}


def create_app(
    manager: RunManager,
    data_folder: Path,
    sdk_factory: SdkFactory = anthropic.Anthropic,
    *,
    token: str | None = None,
    frontend: Path | None = None,
    inbox: InboxManager | None = None,
) -> FastAPI:
    """The API over `manager`'s runs, with settings kept in `data_folder`.

    `sdk_factory` makes the Anthropic client used to check keys and list models
    (a fake in tests). With a `token`, API calls must send `Authorization: Bearer
    <token>`. `frontend` is the folder of the built React app, served at `/`.
    `inbox` is given by tests, to read links without the network.
    """
    profile = ProfileStore(manager.store.engine)
    jobs = inbox or InboxManager(manager)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        jobs.start()
        yield
        jobs.close()
        manager.close()  # on shutdown: let the running step finish, close the files

    app = FastAPI(title="ApplyBot", lifespan=lifespan)
    # CORS: a browser only lets a web page (the React app) call this API if the API names
    # the page's origin as allowed. Any other website open in the browser stays blocked.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins(),
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )

    if token is not None:
        expected = f"Bearer {token}".encode()

        @app.middleware("http")
        async def require_token(
            request: Request, call_next: Callable[[Request], Awaitable[Any]]
        ) -> Any:
            """Only the window ApplyBot opened knows the token, so other programs on this
            computer can't use the API. (OPTIONS is a browser's CORS check: no token.)"""
            path = request.url.path
            if request.method != "OPTIONS" and path.startswith(PROTECTED):
                sent = request.headers.get("authorization", "").encode()
                # compare_digest takes the same time whatever matches, so the time a
                # wrong guess takes doesn't reveal how much of it was right.
                if not secrets.compare_digest(sent, expected):
                    return JSONResponse(
                        {"detail": "Missing or wrong token."},
                        status_code=status.HTTP_401_UNAUTHORIZED,
                    )
            return await call_next(request)

    # Errors from the service become HTTP status codes in one place.
    @app.exception_handler(RunNotFoundError)
    @app.exception_handler(InboxJobNotFoundError)
    def not_found(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status.HTTP_404_NOT_FOUND)

    @app.exception_handler(RunStateError)
    @app.exception_handler(InboxStateError)
    def conflict(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status.HTTP_409_CONFLICT)

    @app.exception_handler(ExportError)
    @app.exception_handler(NoCvError)
    def refused(request: Request, error: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=status.HTTP_400_BAD_REQUEST)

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
        job_url: OptionalText = None,
        job_text: OptionalText = None,
        job_file: Annotated[UploadFile | None, File()] = None,
        cv: Annotated[
            UploadFile | None, File(description="A CV for this run only (default: profile)")
        ] = None,
        facts: Annotated[str | None, Form(description="Default: the profile's facts")] = None,
        custom_prompt: Annotated[
            str | None, Form(description="Default: the profile's instructions")
        ] = None,
        fit_threshold: Annotated[
            int | None,
            Form(ge=0, le=100, description="Pause below this fit score (default: always tailor)"),
        ] = None,
    ) -> RunCreated:
        """Start tailoring the saved profile's CV to a job; the run continues in the
        background. A CV, facts or instructions sent here are used instead, for this run."""
        if sum(x is not None for x in (job_url, job_text, job_file)) != 1:
            raise bad_request("Give exactly one of job_url, job_text or job_file.")
        # Only web addresses: a file path here would let a caller read the server's files.
        if job_url is not None and not job_url.startswith(("http://", "https://")):
            raise bad_request("job_url must start with http:// or https://.")
        inputs = profile_inputs(
            profile,
            cv=read_cv(cv) if cv is not None else None,
            facts=facts,
            custom_prompt=custom_prompt,
        )
        if job_file is not None:
            try:
                job_text = file_to_text(job_file.filename or "job", job_file.file.read())
            except FetchError as error:
                raise bad_request(str(error)) from error

        job = {"job_source": job_url, "job_text": job_text, "fit_threshold": fit_threshold}
        return RunCreated(id=manager.submit(inputs.model_copy(update=job)))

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
        "/runs/{run_id}/tailor",
        status_code=status.HTTP_202_ACCEPTED,
        tags=["runs"],
        summary="Tailor a run that stopped below its fit threshold",
        responses={404: ERROR, 409: ERROR},
    )
    def tailor_anyway(run_id: int) -> Accepted:
        """Continue from the saved analysis; the job isn't read or analysed again."""
        manager.tailor_anyway(run_id)
        return Accepted(id=run_id, status=RunStatus.queued)

    @app.post(
        "/runs/{run_id}/dismiss",
        tags=["runs"],
        summary="Set aside a run that stopped below its fit threshold",
        responses={404: ERROR, 409: ERROR},
    )
    def dismiss(run_id: int) -> RunDetail:
        """The run can still be tailored later."""
        manager.dismiss(run_id)
        return RunDetail.of(manager.get(run_id))

    @app.post(
        "/runs/{run_id}/preview",
        response_class=Response,
        tags=["review"],
        summary="Compile a PDF with these edits, without saving them",
        responses={
            200: PDF,
            404: ERROR,
            409: ERROR,
            422: {
                "model": PreviewFailure,
                "description": "The edits have problems, or the CV didn't compile.",
            },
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

    @app.delete(
        "/runs/{run_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["runs"],
        summary="Delete a run, its saved state and its run folder",
        responses={404: ERROR, 409: ERROR},
    )
    def delete_run(run_id: int) -> None:
        manager.delete(run_id)

    @app.post(
        "/runs/{run_id}/export",
        tags=["runs"],
        summary="Save the tailored PDF, LaTeX and report into a folder",
        responses={400: ERROR, 404: ERROR},
    )
    def export_run(run_id: int, request: ExportRequest) -> ExportResult:
        files = manager.export(run_id, Path(request.folder))
        return ExportResult(files=[str(path) for path in files])

    # --- Inbox: jobs collected to be checked together -------------------------------------

    def inbox_job_view(job_id: int) -> InboxJobView:
        job = jobs.get(job_id)
        return InboxJobView.of(job, jobs.store.runs_of([job]).get(job.run_id or 0))

    @app.get("/inbox", tags=["inbox"], summary="The collected jobs, newest first")
    def get_inbox() -> InboxView:
        collected = jobs.store.list_jobs()
        runs = jobs.store.runs_of(collected)
        return InboxView(
            jobs=[InboxJobView.of(job, runs.get(job.run_id or 0)) for job in collected],
            fit_threshold=load_settings(data_folder).fit_threshold,
        )

    @app.post("/inbox", tags=["inbox"], summary="Add jobs", responses={400: ERROR})
    def add_to_inbox(
        links: Annotated[str | None, Form(description="Links, one per line")] = None,
        text: Annotated[str | None, Form(description="One job's text")] = None,
        files: Annotated[
            list[UploadFile] | None, File(description="PDF, HTML or text files")
        ] = None,
    ) -> InboxAdded:
        """Links are read in the background, free of charge; nothing is checked yet. A job
        that can't be added is listed in `skipped` and doesn't stop the others."""
        results: list[Added] = []
        if links is not None:
            results.append(jobs.add_links(links))
        if text is not None:
            results.append(jobs.add_text(text))
        for file in files or []:
            results.append(jobs.add_file(file.filename or "job", file.file.read()))
        if not results:
            raise bad_request("Give links, a text or files.")
        return InboxAdded(
            jobs=[InboxJobView.of(job) for added in results for job in added.jobs],
            skipped=[
                InboxSkipped(item=skipped.item, reason=skipped.reason)
                for added in results
                for skipped in added.skipped
            ],
        )

    @app.post(
        "/inbox/check",
        status_code=status.HTTP_202_ACCEPTED,
        tags=["inbox"],
        summary="Check jobs' fit, and tailor the good ones",
        responses={400: ERROR, 404: ERROR, 409: ERROR},
    )
    def check_inbox(request: InboxCheck) -> InboxView:
        """Starts one run per job with the saved profile. Jobs scoring below the threshold
        stop before any edits are written. If one job can't be checked, none is started."""
        jobs.check(request.job_ids, request.fit_threshold, profile_inputs(profile))
        update_settings(data_folder, fit_threshold=request.fit_threshold)
        return get_inbox()

    @app.get(
        "/inbox/{job_id}/text",
        tags=["inbox"],
        summary="The text read for a job",
        responses={404: ERROR},
    )
    def get_inbox_text(job_id: int) -> InboxText:
        return InboxText.model_construct(text=jobs.get(job_id).text or "")

    @app.put(
        "/inbox/{job_id}/text",
        tags=["inbox"],
        summary="Give a job's text yourself",
        responses={400: ERROR, 404: ERROR, 409: ERROR},
    )
    def put_inbox_text(job_id: int, update: InboxText) -> InboxJobView:
        """For a site that couldn't be read. Your text is used as it is."""
        if not update.text.strip():
            raise bad_request("The job's text is empty.")
        jobs.set_text(job_id, update.text)
        return inbox_job_view(job_id)

    @app.post(
        "/inbox/{job_id}/retry",
        status_code=status.HTTP_202_ACCEPTED,
        tags=["inbox"],
        summary="Read a job's link again",
        responses={404: ERROR, 409: ERROR},
    )
    def retry_inbox_job(job_id: int) -> InboxJobView:
        jobs.retry(job_id)
        return inbox_job_view(job_id)

    @app.delete(
        "/inbox/{job_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["inbox"],
        summary="Remove a job from the inbox (its run stays in the history)",
        responses={404: ERROR},
    )
    def remove_inbox_job(job_id: int) -> None:
        jobs.remove(job_id)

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
    def put_settings(update: SettingsUpdate) -> SettingsView:
        """Change the model and/or the API key. A new key is checked with Anthropic first,
        and nothing is saved if it's rejected."""
        if update.api_key is not None:
            key = update.api_key.get_secret_value().strip()
            if not key:
                raise bad_request("The API key is empty.")
            list_models(key, sdk_factory)  # raises if Anthropic rejects it
            save_api_key(key)
        if update.model is not None:
            update_settings(data_folder, model=update.model.strip() or None)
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

    # --- Profile: what every run starts from ---------------------------------------------

    def profile_view() -> ProfileView:
        saved = profile.active_cv()
        return ProfileView(
            cv=CvSummary.of(saved) if saved else None,
            facts=[FactView.of(fact) for fact in profile.list_facts()],
            instructions=profile.get_profile().instructions,
        )

    @app.get("/profile", tags=["profile"], summary="Your saved CV, facts and instructions")
    def get_profile() -> ProfileView:
        return profile_view()

    @app.put(
        "/profile/cv",
        tags=["profile"],
        summary="Upload your base CV (.tex)",
        responses={400: ERROR},
    )
    def put_cv(
        cv: Annotated[UploadFile, File(description="The LaTeX CV (main.tex).")],
    ) -> ProfileView:
        tex, name = read_cv(cv)
        saved = profile.save_cv(tex, name)  # the same file again reuses the stored copy
        profile.update_profile(cv_id=saved.id)
        return profile_view()

    @app.put("/profile/instructions", tags=["profile"], summary="Save your own instructions")
    def put_instructions(update: InstructionsUpdate) -> ProfileView:
        profile.update_profile(instructions=update.instructions.strip())
        return profile_view()

    @app.post(
        "/profile/facts",
        status_code=status.HTTP_201_CREATED,
        tags=["profile"],
        summary="Add a fact",
    )
    def add_fact(fact: FactIn) -> FactView:
        return FactView.of(profile.add_fact(fact.kind, fact.text.strip()))

    @app.put(
        "/profile/facts/{fact_id}",
        tags=["profile"],
        summary="Change a fact",
        responses={404: ERROR},
    )
    def update_fact(fact_id: int, fact: FactIn) -> FactView:
        updated = profile.update_fact(fact_id, fact.kind, fact.text.strip())
        if updated is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"No fact {fact_id}.")
        return FactView.of(updated)

    @app.delete(
        "/profile/facts/{fact_id}",
        status_code=status.HTTP_204_NO_CONTENT,
        tags=["profile"],
        summary="Delete a fact",
        responses={404: ERROR},
    )
    def delete_fact(fact_id: int) -> None:
        if not profile.delete_fact(fact_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"No fact {fact_id}.")

    # --- The app itself, at / (after the API routes, so they take precedence) ----------

    if frontend is not None and (frontend / "index.html").exists():
        app.mount("/", StaticFiles(directory=frontend, html=True), name="frontend")
    else:

        @app.get("/", include_in_schema=False)
        def placeholder() -> HTMLResponse:
            return HTMLResponse(PLACEHOLDER)

    return app


def read_cv(upload: UploadFile) -> tuple[str, str]:
    """An uploaded CV's text and file name, checked now rather than minutes into a run."""
    try:
        tex = upload.file.read().decode("utf-8")
        parse(tex)
    except UnicodeDecodeError as error:
        raise bad_request("The CV must be a UTF-8 text file.") from error
    except LatexParseError as error:
        raise bad_request(str(error)) from error
    return tex, upload.filename or "main.tex"


def cors_origins() -> list[str]:
    """Origins allowed to call the API from a browser: APPLYBOT_CORS_ORIGINS
    (comma-separated), by default the frontend's development server."""
    value = os.environ.get("APPLYBOT_CORS_ORIGINS", DEV_ORIGIN)
    return [origin.strip() for origin in value.split(",") if origin.strip()]


def bad_request(message: str) -> HTTPException:
    return HTTPException(status.HTTP_400_BAD_REQUEST, message)


def not_ready(run_id: int, what: str) -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, f"Run {run_id} has no {what} yet.")
