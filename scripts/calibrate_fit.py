"""Score how well a CV fits known postings, several times each, to choose the threshold
below which ApplyBot warns that a job doesn't fit.

    uv run python scripts/calibrate_fit.py [--runs 3] [--cv examples/main.tex]

Uses the real model (your saved key and model, or .env), so it costs API calls: one
extraction per posting plus one analysis per run. Prints a table and saves a copy to
runs/calibration/fit-<date>.md (local, like all run output).
"""

import argparse
import statistics
from datetime import datetime
from pathlib import Path

from applybot.latex.parser import parse
from applybot.service.settings import make_llm
from applybot.storage.paths import data_dir
from applybot.tools.analyse import analyse_and_plan
from applybot.tools.cv_index import CVIndex, FastEmbedder
from applybot.tools.extract_job import extract_job
from applybot.tools.fetch_job import fetch_job

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures"
# Postings whose fit we already know from reading them: True = the CV fits.
POSTINGS = [
    ("Accenture graduate", "Job_description_test.pdf", True),
    ("Vhi graduate (software engineering)", "Job_description_SEGrad_VHI.pdf", True),
    ("Ryanair IT Labs graduate", "Job_description_ITLabs_Ryanair.pdf", True),
    ("ElevenLabs full-stack", "Job_description_fullstack_elevenLabs.pdf", True),
    ("SRA DevOps Engineer III", "Job_description_devops3_SRA.pdf", False),
    ("UPS Programmer Associate", "Job_description_progasso_UPS.pdf", False),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=3, help="analyses per posting")
    parser.add_argument("--cv", type=Path, default=ROOT / "examples" / "main.tex")
    args = parser.parse_args()

    llm = make_llm(data_dir())
    embedder = FastEmbedder()
    doc = parse(args.cv.read_bytes().decode("utf-8"))
    index = CVIndex.build(doc, embedder)

    rows = []
    reasons: list[str] = []  # each run's reasoning, to diagnose an odd score
    for name, filename, fits in POSTINGS:
        path = FIXTURES / filename
        if not path.exists():
            print(f"skipped {name}: {filename} not found")
            continue
        job = extract_job(fetch_job(str(path)), llm)
        scores = []
        for run in range(1, args.runs + 1):
            analysis = analyse_and_plan(job, index, embedder, llm)
            scores.append(analysis.fit_score)
            reasons.append(f"- {name}, run {run} ({analysis.fit_score}): {analysis.fit_reasoning}")
            print(f"{name}: run {run} -> {analysis.fit_score}", flush=True)
        rows.append((name, fits, scores))

    lines = [
        f"# Fit calibration, {datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"CV: `{args.cv.name}` · model: `{llm.model}` · {args.runs} analyses per posting",
        "",
        "| Posting | Fits? | Scores | Mean | Spread |",
        "|---|---|---|---|---|",
    ]
    for name, fits, scores in rows:
        spread = max(scores) - min(scores)
        lines.append(
            f"| {name} | {'yes' if fits else 'no'} | {', '.join(map(str, scores))} "
            f"| {statistics.mean(scores):.0f} | {spread} |"
        )
    fitting = [s for _, fits, scores in rows if fits for s in scores]
    poor = [s for _, fits, scores in rows if not fits for s in scores]
    if fitting and poor:
        lines += [
            "",
            f"Lowest score of a fitting posting: **{min(fitting)}**. "
            f"Highest score of a poor fit: **{max(poor)}**.",
        ]
    table = "\n".join(lines) + "\n"
    print()
    print(table)
    table += "\n## Each run's reasoning\n\n" + "\n".join(reasons) + "\n"
    out = ROOT / "runs" / "calibration" / f"fit-{datetime.now():%Y%m%d-%H%M%S}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(table, encoding="utf-8")
    print(f"Saved {out}")


if __name__ == "__main__":
    main()
