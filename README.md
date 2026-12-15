# ApplyBot

[![CI](https://github.com/mbazaras7/ApplyBot/actions/workflows/ci.yml/badge.svg)](https://github.com/mbazaras7/ApplyBot/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/mbazaras7/ApplyBot)](https://github.com/mbazaras7/ApplyBot/releases/latest)

**An AI agent that tailors a LaTeX CV to a job posting, without inventing experience, and with a human approving every change.**

**[Download for Windows](https://github.com/mbazaras7/ApplyBot/releases/latest)** · [How it works](#how-it-works) · [Architecture](docs/ARCHITECTURE.md)

> **Status:** v2 is complete: a local desktop app for Windows with an installer. v1, the command-line tool, still works alongside it. See the [roadmap](#roadmap).

---

## What it does

- **Reads a job posting** from a link, a PDF or HTML file, or pasted text, and pulls out its requirements.
- **Searches your CV for evidence** of each requirement, scores how well you fit, and lists your strengths and gaps. A poor fit is flagged clearly.
- **Proposes targeted edits** to your bullets, summary and skills, rewording what you've done in the job's language.
- **Checks every edit automatically:** no invented skills, no changed numbers, no broken LaTeX.
- **Puts you in control:** review every change as a word-level diff, edit any part of your CV, preview the PDF, then approve. Nothing is compiled until you do.
- **Keeps a history** of every application: the tailored PDF and a report of every change and why it was made, ready to reopen, save or delete.

**It never invents experience.** ApplyBot can reword, reorder and emphasise what your CV already says (plus extra true facts you give it), but it can't add skills, employers, numbers or achievements that aren't there.

---

## The desktop app

Everything runs on your own computer, with no accounts. You bring your own Anthropic API key, which is stored in your operating system's keychain.

| Tab | What's there |
|---|---|
| **New run** | Give a job, watch the agent work, then review: fit, strengths and gaps, every edit as a diff, a PDF preview, approve or reject |
| **Profile** | Your base CV, extra true facts (projects, skills, courses) and your own instructions for the tailoring, saved for every run |
| **History** | Every run, searchable: its tailored CV and report, save its files to a folder, or finish a review you left open |
| **Settings** | Your API key (checked before it's saved, never shown again) and the model |

**A run, from posting to review:** paste a job, get the fit score, strengths and gaps, then go through each edit and preview the PDF.

![Pasting a job posting, the fit summary appearing, then reviewing the edits and opening the PDF preview](assets/Run.gif)

**The history:** every run, searchable, with its tailored CV and report.

![Searching the run history and opening a run to see its tailored CV and report](assets/History.gif)

<table>
  <tr>
    <td width="33%"><img src="assets/NewRun.png" alt="The New run tab: give a job as a link, a file or pasted text"></td>
    <td width="33%"><img src="assets/Profile.png" alt="The Profile tab: the base CV, your instructions and extra facts"></td>
    <td width="33%"><img src="assets/Settings.png" alt="The Settings tab: the API key stored in the Windows keychain and the model"></td>
  </tr>
  <tr>
    <td align="center"><b>New run</b></td>
    <td align="center"><b>Profile</b></td>
    <td align="center"><b>Settings</b></td>
  </tr>
</table>

---

## Tech stack

**Python** · **LangGraph** (agent workflow with human-in-the-loop) · **Anthropic API** (structured output, tool use) · **Pydantic** · **fastembed** (local semantic search) · **FastAPI** (local API) · **SQLite + SQLModel** (history) · **Alembic** (migrations) · **React + TypeScript** (Vite, shadcn/ui, Tailwind, TanStack Query) · **pywebview** (desktop window) · **Typer + Rich** (CLI) · **Tectonic** (LaTeX) · **Docker**

---

## How it works

1. **Parse** the LaTeX CV into addressable blocks. The preamble and structure are frozen.
2. **Analyse** the job: an agent loop searches the CV for evidence of each requirement and scores the fit.
3. **Generate** edits keyed by block ID. The model never writes raw LaTeX.
4. **Validate** every edit with deterministic checks, retrying with the errors if any fail.
5. **Review:** the workflow pauses until you approve, edit or reject. Only then does it compile the PDF and write the report.

The app talks to the agent through a local HTTP API, so the same engine serves the desktop window, the command line and, later, a phone app.

**→ Full architecture, design decisions and current limitations: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)**

---

## Quick start

**Install it (Windows 10 or 11):** download `ApplyBot-Setup-<version>.exe` from the [latest release](https://github.com/mbazaras7/ApplyBot/releases/latest) and run it. No administrator rights are needed, and nothing else needs installing. A banner at the top shows what to set up next (your API key, the model, your CV), and **Help** in the sidebar explains every tab.

The installer isn't code-signed (that costs money), so Windows SmartScreen may say "Windows protected your PC". Choose **More info → Run anyway**. Uninstalling removes the program but keeps your history, CVs and saved key.

**Or run it from source.** You need [uv](https://docs.astral.sh/uv/), [Node.js](https://nodejs.org) (once, to build the interface) and [Tectonic](https://tectonic-typesetting.github.io) for the PDFs.

```bash
uv sync
cd frontend && npm install && npm run build && cd ..
uv run applybot app       # opens ApplyBot in its own window
```

**From the command line:**

```bash
cp .env.example .env      # then set ANTHROPIC_API_KEY and ANTHROPIC_MODEL
uv run applybot tailor path/to/main.tex --job-file job.pdf
uv run applybot history   # past runs
```

The job can also be a URL (`--job-url`) or pasted text (`--job-text`). The review happens in the terminal:

![The command-line review: fit score, gaps, and each proposed edit as a word-level diff](assets/review-screen.svg)

**Or with Docker** (command line, with Tectonic and everything else included):

```bash
docker build --target app -t applybot .
docker run -it --rm --env-file .env -v "${PWD}:/work" applybot tailor main.tex --job-file job.pdf
```

---

## Roadmap

v1 was a complete command-line tool. **v2 turns it into a local desktop app**: everything runs on your machine, with no accounts.

- [x] **Run history:** every tailored CV, its PDF and its report stored in a local database
- [x] **Desktop app:** upload your CV, add extra true facts (projects, skills, courses not on the CV), and adjust the tailoring with your own instructions
- [x] **Interactive review:** fit score, strengths and gaps; edit each section with a PDF preview; approve to produce the tailored CV
- [x] **History viewer:** browse past applications with their tailored CV and report side by side
- [x] **Installer:** one download, with no Python, Node or LaTeX setup needed

**After v2:**

- **Automatic job search:** find matching jobs through a job-search API using your filters and key terms, tailor a CV for each, and review them rapid-fire (accept / edit / reject).
- **iPhone app:** review and approve tailored CVs from your phone.

Also planned: full LaTeX editing in the app, automatic repair when a CV fails to compile, and more tailoring options (coursework from a transcript, restructured skills sections).

---

## Development

```bash
# Backend
uv run ruff check . && uv run mypy && uv run pytest
uv run applybot serve           # the API on its own: http://127.0.0.1:8765/docs

# Frontend (in frontend/)
npm run dev                     # with `applybot serve` running: http://localhost:5173
npm run lint && npm run typecheck && npm test
```

After changing the API, regenerate the frontend's types: `uv run python scripts/export_openapi.py`, then `npm run gen:api` in `frontend/`. CI fails if they're out of date.

Tests run without network or API calls (a scripted fake LLM, reviewer and embedder, and a fake API for the frontend). See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#testing-and-ci) for details.

### Building the packaged app

A folder that runs ApplyBot on Windows with nothing else installed (Python, the interface, Tectonic with its LaTeX packages, and the embedding model are all inside):

```bash
uv sync --group package
cd frontend && npm run build && cd ..
uv run python scripts/fetch_vendor.py                  # Tectonic, its packages, the model -> build/vendor
uv run pyinstaller packaging/applybot.spec --noconfirm  # -> dist/ApplyBot/
dist/ApplyBot/applybot-cli.exe check                   # checks everything works, offline
```

`dist/ApplyBot/ApplyBot.exe` opens the app. `applybot-cli.exe` is the command line (`check`, `tailor`, `history`, …). `uv run applybot check` runs the same checks from the repo.

Then the installer, with [Inno Setup 6](https://jrsoftware.org/isinfo.php):

```bash
iscc /DAppVersion=2.0.0 installer/applybot.iss         # -> dist/installer/ApplyBot-Setup-2.0.0.exe
```

**Releases are built by CI:** pushing a tag like `v2.0.0` builds the installer on Windows, installs it, checks the installed app, and publishes it as a GitHub Release. The icon comes from `assets/icon.png` (`uv run python scripts/make_icon.py` after changing it).
