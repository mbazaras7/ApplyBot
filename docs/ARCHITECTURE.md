# ApplyBot: Architecture and Design

This document explains how ApplyBot works, why it's built the way it is, and where it currently falls short. For an overview and quick start, see the [README](../README.md).

---

## The System Architecture

```mermaid
graph LR
    subgraph window [Desktop window - pywebview]
        UI[React app]
    end
    CLI[applybot tailor - CLI]
    UI -- HTTP + per-launch token --> API[FastAPI - local API]
    API --> RM[RunManager - one worker thread]
    CLI --> RM2[same run functions, in the foreground]
    RM --> G[LangGraph workflow]
    RM2 --> G
    G --> LLM[Anthropic API]
    G --> TEX[Tectonic - LaTeX to PDF]
    G --> DB[(applybot.db - history, profile)]
    G --> CP[(checkpoints.db - saved workflow state)]
```

- **One engine, several front doors.** The tailoring workflow is a LangGraph graph. The desktop app reaches it through a local HTTP API; the CLI calls the same functions directly. A future phone app or job-search batch would be another client of the same API.
- **Everything is local** except the calls to the Anthropic API: the API listens only on `127.0.0.1`, data lives in SQLite files in the user's data folder, and PDFs are compiled on the machine.

---

## How a run flows

The workflow is a [LangGraph](https://langchain-ai.github.io/langgraph/) state graph. Solid arrows always run; dotted arrows are chosen by a routing function that reads the state.

```mermaid
graph TD
    START([start]) --> load_cv
    load_cv --> index_cv
    index_cv --> fetch_job
    fetch_job --> extract_job
    extract_job --> analyse_and_plan
    analyse_and_plan --> start_run
    start_run -.->|fit at or above the threshold, or none set| generate_edits
    start_run -.->|fit below the threshold| fit_gate
    fit_gate -->|tailor anyway| generate_edits
    generate_edits --> validate
    validate -.->|passed| render_diff
    validate -.->|errors, retries left| generate_edits
    validate -.->|errors, out of retries| drop_failing
    drop_failing --> render_diff
    render_diff --> human_review
    human_review -.->|approve| compile
    human_review -.->|edit| recheck
    human_review -.->|reject| generate_edits
    recheck --> render_diff
    compile --> write_report
    write_report --> END([end])
```

| Step | What it does |
|---|---|
| `load_cv` | Parses the LaTeX CV into a frozen preamble, raw segments and addressable **blocks** (`summary.1`, `exp.<employer>.<n>`, `skills.<label>`), plus each subheading's arguments |
| `index_cv` | Embeds every block and subheading with a local model for semantic search |
| `fetch_job`, `extract_job` | Gets the posting's text (URL, PDF, HTML or text), then extracts structured requirements with LLM structured output |
| `analyse_and_plan` | A tool-use loop: the model calls `search_cv` per requirement, then classifies each as strength / rewrite target / gap and scores the overall fit (0-100) |
| `start_run` | Creates `runs/<timestamp>_<company>/`, saves the inputs, compiles the original for its page count |
| `fit_gate` | Only for a run with a fit threshold that scored below it: pauses the graph (`interrupt`) until the user says to tailor anyway, which continues from the saved analysis |
| `generate_edits` | The model returns edits keyed by block ID, guided by the analysis, the user's facts and their instructions |
| `validate` | Deterministic checks; failures are fed back for up to 2 retries, then the failing edits are dropped (and shown to the reviewer as rejected suggestions) |
| `render_diff`, `human_review` | Builds the review (the fit, every editable block, the diffs, problems), then pauses the graph (`interrupt`) until the reviewer answers |
| `recheck` | Re-validates the reviewer's own edits with the hand-edit rule (truthfulness warns, structure blocks) |
| `compile`, `write_report` | Applies the edits, compiles with Tectonic, writes `report.md` |

### Code layout

```
src/applybot/
├── cli.py            Typer CLI and its interactive reviewer
├── pipeline.py       The CLI's run: the graph in the foreground, review pauses answered in the terminal
├── desktop.py        `applybot app`: the API and its window in one process, plus the window's bridge
├── bundle.py         Finds files shipped with the packaged app (or in the repo)
├── launcher.py       The packaged window app's start: logs to a file, then `run_app`
├── selfcheck.py      `applybot check`: interface, database, LaTeX and the model, tested for real
├── agent/            State, nodes, routing (LangGraph)
├── latex/            Parser, renderer, compiler
├── llm/              Provider-neutral client + Anthropic implementation
├── tools/            fetch_job, extract_job, cv_index, analyse, generate_edits, validate, report
├── review/           The review request (diffs, blocks) and the CLI's review view
├── service/          Runs (RunManager), the job inbox (InboxManager), settings, the keychain, the profile
├── storage/          History and profile (SQLite via SQLModel), migrations, the data folder
└── api/              The local HTTP API (FastAPI)
frontend/             The desktop UI (React + TypeScript), built into frontend/dist
packaging/            The PyInstaller spec, the packaged programs' entry script and the icon
installer/            The Inno Setup script for Setup.exe
scripts/              OpenAPI export, fit-threshold calibration, the README screenshot, fetch_vendor
```

---

## The local API

`applybot app` runs the API on a free port; `applybot serve` runs it alone on `127.0.0.1:8765` for development (interactive docs at `/docs`).

```
POST /runs  ──202 {id}──>  poll GET /runs/{id}  (queued → running: "Analysing the fit" …)
   → awaiting_review:  GET /runs/{id}/review  →  POST /runs/{id}/decision  (approve | edit | reject)
   → below_fit:        POST /runs/{id}/tailor  or  POST /runs/{id}/dismiss   (only with a fit_threshold)
   → completed:        GET /runs/{id}/pdf,  GET /runs/{id}/report
```

| Endpoint | Does |
|---|---|
| `POST /runs` | Start a run. Only the job is needed (URL, text or file); the saved profile supplies the CV, facts and instructions. Inputs are checked before the run starts (400 for a bad CV or job file). With a `fit_threshold`, the run pauses instead of tailoring if it scores lower |
| `POST /runs/{id}/tailor`, `POST /runs/{id}/dismiss` | For a run paused below its threshold: tailor it anyway, or set it aside (409 for other runs). A dismissed run can still be tailored |
| `GET /runs`, `GET /runs/{id}` | History summaries; one run's status, step, error and results (no file contents) |
| `GET /runs/{id}/review`, `POST /runs/{id}/decision` | The review; the reviewer's answer (409 unless the run is waiting for review) |
| `POST /runs/{id}/preview` | Compile the CV with the given edits and return the PDF, saving nothing (structural errors → 422 with the problems) |
| `GET /runs/{id}/pdf`, `GET /runs/{id}/report` | The tailored PDF and report |
| `POST /runs/{id}/export` | Write the PDF, `.tex` and report into a folder, named after the job, never overwriting |
| `DELETE /runs/{id}` | Delete a run: its row, its saved state and its run folder (409 while it's still working) |
| `GET /inbox`, `POST /inbox`, `DELETE /inbox/{id}` | The collected jobs with their run's status, score and gaps; add links, a text or files (what couldn't be added is listed with the reason); remove one (its run stays) |
| `GET` / `PUT /inbox/{id}/text`, `POST /inbox/{id}/retry` | See the text that was read, give it yourself, or read the link again |
| `POST /inbox/check` | Start a run for each of these jobs, with a fit threshold (409 if one can't be checked, and then none is started) |
| `GET /profile`, `PUT /profile/cv`, `PUT /profile/instructions`, `/profile/facts` | The saved base CV, facts and instructions |
| `GET` / `PUT /settings`, `DELETE /settings/api-key`, `GET /settings/models` | The model and the API key (checked with Anthropic before it's saved, never sent back), and the models the key can use |

**No request waits for the LLM.** A `RunManager` runs the work on **one background thread** (on a small machine, two runs at once would compete for memory). Waiting work sits in a priority queue: the user's answers go before new runs, otherwise first come, first served. Each piece of work runs the graph to its next pause or to the end, recording each step it starts; clients poll. The review is read back from the checkpoint, so a run waiting for review survives the app closing. When the app closes, the running work finishes and the rest isn't started: a run with a waiting answer goes back to being paused, and queued new runs are marked failed on the next start (as is anything running during a crash).

**The inbox collects first and spends later.** Adding a link only downloads it, on its own threads (up to 4 at once), so a slow site never holds up a run. A page is `ready` if it looks like a posting (long enough, with enough words such as "experience" and "requirement"); a sign-in page, a list of jobs or a refusal is `needs_text`, and the user can paste the text. Links are compared without their tracking parameters to spot duplicates. API calls start only with `POST /inbox/check`, which gives each job a normal run. After a restart, links still being read are read again, and jobs whose check was interrupted go back to `ready` rather than restarting, because that would spend money without a click.

---

## The desktop app

### The window

`applybot app` starts the API in a background thread and opens a native window on it with **pywebview** (Windows' built-in Edge engine, so no browser and no bundled Chromium). Closing the window stops the server.

- **A per-launch token.** The window's URL carries a random token in its `#fragment` (which a browser never sends to a server); the app reads it, removes it from the address bar and sends `Authorization: Bearer <token>` on every call. Other programs on the computer can't use the API, and a leaked token dies with the session.
- **A small bridge to Python.** Things a web page can't do (Windows' folder picker, for "Save files…") are methods the window exposes through pywebview's `js_api`. The page checks the bridge exists, so the same UI runs in a normal browser during development, just without those buttons.
- The built React app (`frontend/dist`) is served at `/`.

### The frontend

React + TypeScript (Vite), styled with shadcn/ui and Tailwind.

| Folder | Holds | Shared with a future phone app? |
|---|---|---|
| `src/api/` | The typed client (openapi-fetch), the token, cache keys, and `schema.d.ts`, **generated** from the backend's OpenAPI description | Yes |
| `src/hooks/` | **Every** API read and write, as TanStack Query hooks, one file per area: `profile.ts`, `runs.ts` (`useRun` polls a run's progress), `settings.ts`, plus `useSetupStep.ts` | Yes |
| `src/lib/` | Plain functions: building the job form, turning review drafts into an edit plan | Yes |
| `src/pages/`, `src/components/` | Layout and UI state only; components grouped by tab (`profile/`, `run/`, `review/`, `history/`, `settings/`) | No: a phone app redraws these |

The API types come from one source: Pydantic models → `openapi.json` → `schema.d.ts`. A backend change that the frontend doesn't match is a TypeScript error, and CI fails if either generated file is out of date.

### The screens

- **New run:** the job, then the run's progress, then the review.
- **Review:** the fit at a glance (score and counts; reasoning, strengths, things to reword and gaps in dropdowns; a warning below 40). Every editable block, with a word diff of what changed: edit, revert or use the model's suggestion. A PDF preview compiled on request. Your own changes go back through the validators ("Check my edits") before Approve is offered. Suggestions the validators rejected are listed, and **Use anyway** adopts one as your edit, with the override recorded in the report.
- **Profile:** the base CV, facts and instructions.
- **History:** every run, searchable. A finished run shows its PDF and its report (rendered Markdown), with Save files and Delete; a run waiting for review opens the review.
- **Settings:** the API key and the model.

---

## Data

### Where things live

In the user's data folder (`%LOCALAPPDATA%\ApplyBot` on Windows; `APPLYBOT_DATA_DIR` overrides it):

| File | Owner | Contents |
|---|---|---|
| `applybot.db` | ApplyBot (SQLModel) | `run`: one row per run (status, step, company, role, fit, the inputs, and the finished files: tailored `.tex`, **PDF bytes**, report, edits, validation, review). `cv`: base CVs, each stored once (found by a SHA-256 of its content). `fact`, `profile`: the user's facts and instructions. `inbox_job`: collected jobs and their text, each pointing at its run once checked |
| `checkpoints.db` | LangGraph (`SqliteSaver`) | The graph state after every step, keyed by thread ID, so a paused review survives restarts |
| `settings.json` | ApplyBot | The chosen model (nothing secret) |
| `runs/` | ApplyBot | One folder per run made in the app (see below) |

The **API key** is not in any file: it's in the operating system's keychain (Windows Credential Manager, macOS Keychain, Linux Secret Service), through the `keyring` library. The key and the model are looked up in what the user saved first, then in the environment / `.env`, so the CLI and Docker (which has no keychain) keep working.

### What a run saves

Every run also writes a folder (`runs/<timestamp>_<company>/`), in the project for CLI runs and in the data folder for app runs:

| File | Contents |
|---|---|
| `report.md` | Fit score (and a warning if it's low), findings, every change (before / after / reason / words introduced), validation, review rounds, output |
| `tailored.tex`, `tailored.pdf` | The tailored CV |
| `original.tex`, `original.pdf` | The CV, unchanged, for comparison |
| `job.json`, `analysis.json` | The extracted job and the requirement-by-requirement analysis |
| `edits.json`, `validation.json`, `review.json` | The approved edits, validation results and review history |

### A run's life in the database

A run's row is created the moment it's submitted, so even a run that fails while reading the job is in the history. Its status moves `queued → running → awaiting_review → … → completed` (or `compile_failed` / `failed`, with the error; or `below_fit`, then possibly `dismissed`), and `step` says what it's doing now. `start_run` fills in the job and analysis (and marks a low score as `below_fit`), `render_diff` marks the run as awaiting review, and `write_report` stores the files. None of these writes happen in `human_review` or `fit_gate`, because those nodes re-run from the top when a paused run resumes. A run keeps its facts and instructions as text, so it still shows what it used after the profile changes.

Deleting a run removes its row, its checkpoints and its folder, but a folder only if it's **inside ApplyBot's own runs folder**, so a wrong stored path can never delete anything else.

The schema is managed with **Alembic** migrations (`storage/migrations/`), applied automatically when the database is opened. A test fails if the models and the migrations ever disagree.

---

## Packaging

PyInstaller turns ApplyBot into `dist/ApplyBot/` (about 390 MB), which runs on Windows with nothing installed:

```
dist/ApplyBot/
  ApplyBot.exe          the desktop window (no console; output goes to logs/applybot.log in the data folder)
  applybot-cli.exe      the command line, e.g. `applybot-cli check`
  _internal/            Python, the dependencies, and the shipped files:
    frontend/dist/                   the built interface
    applybot/storage/migrations/     Alembic reads these from disk
    vendor/tectonic/tectonic.exe     pinned to the Dockerfile's version, SHA-256 checked
    vendor/tectonic-cache/           the LaTeX packages, so the first compile works offline
    vendor/fastembed/                the embedding model
```

- **One question, one place.** `bundle.bundled(path)` returns a shipped file (under `sys._MEIPASS` in the package, under the repo root otherwise) or None. Each caller falls back to the computer's own tool: Tectonic on PATH, the model in `~/.cache`. So the same code runs packaged and from the repo.
- **Writable copies of read-only files.** The install folder may be read-only, but Tectonic adds packages to its cache when a CV needs one the sample didn't. The shipped cache is copied once into the data folder (to a temporary name first, so an interrupted copy is redone). The model is only read, so it's used in place, with `local_files_only` so loading never waits on the network.
- **Two programs, one analysis.** Both `.exe` files are built from `packaging/entry.py` and choose their role by file name. The console one exists because a windowed program can't print, and PowerShell doesn't wait for it.
- **Checked for real.** `applybot check` opens the database, compiles the sample CV and embeds a sentence. On the built package, with no network, it proves nothing was left out.

### The installer and releases

- **Inno Setup** (`installer/applybot.iss`) compresses the folder into one `ApplyBot-Setup-<version>.exe` (about 180 MB).
  - It installs **for the current user**, into `%LOCALAPPDATA%\Programs\ApplyBot`, so there's no administrator prompt and the folder is writable.
  - It adds a Start-menu entry and an optional desktop shortcut.
  - A fixed `AppId` makes a new version update the old one, closing a running ApplyBot first.
  - Uninstalling removes the program only. The data folder and the key in the keychain stay.
- **The icon:** `assets/icon.png` → `packaging/applybot.ico` (9 sizes) and the favicon, via `scripts/make_icon.py`. The window and taskbar take their icon from the `.exe`.
- **First run:** a banner shows the next thing to set up (key → model → CV, from `useSetupStep`) with a button to the tab where it's done. **Help** at the bottom of the sidebar explains each tab and the rules ApplyBot follows; a short overview (the four tabs as numbered steps, each with an Open button), text in `STEPS` in `pages/Help.tsx`.
- **The release workflow** (`.github/workflows/release.yml`) runs on Windows. It builds the folder, runs `check`, builds the installer, **installs it silently and runs `check` on the installed copy**, and keeps Setup.exe as an artifact.
  - It runs on pull requests that change the packaging.
  - For a `v*` tag that matches `pyproject.toml`'s version, it publishes a GitHub Release with the installer.
- **Unsigned:** code signing costs money, so Windows SmartScreen warns about an unknown publisher on first run.

---

## Testing and CI

- **No network in tests.** A scripted fake LLM, reviewer and embedder drive every backend path (retries, rejections, hand edits, the tool-use loop, background runs, restarts); the frontend tests use a fake API. No API calls or downloads.
- **Adversarial cases.** Tests feed the validators edits that invent skills, change metrics, break braces or smuggle in LaTeX structure, and give the model a custom prompt telling it to ignore the rules.
- **Backend:** 371 tests (pytest), strict mypy, ruff. **Frontend:** 80 tests (Vitest + React Testing Library), TypeScript, oxlint.
- **CI (GitHub Actions)** on every push: the backend job (ruff, formatting, mypy, pytest on Python 3.11 and 3.14, and a check that the exported OpenAPI description is up to date) and the frontend job (lint, type check, tests, build, and a check that the generated types match). Pull requests into `master` also build the Docker image and run the LaTeX compile tests inside it. The release workflow builds and test-installs the Windows installer when the packaging changes, and publishes it for version tags.

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
