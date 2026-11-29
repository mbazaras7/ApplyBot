"""Real job postings (backend, full-stack, infrastructure) through the whole workflow.

The LLM is scripted, so this checks everything around it: reading each PDF, passing the
posting to the model, and getting to an approved, tailored CV.
"""

from pathlib import Path

import pytest
from fakes import GOOD_ACME, FakeEmbedder, ScriptedLLM, ScriptedReviewer, approve

from applybot.pipeline import run_tailor

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE = FIXTURES / "sample_cv.tex"
POSTINGS = [
    ("Job_description_SEGrad_VHI.pdf", "Vhi IT Graduate"),  # backend / graduate
    ("Job_description_fullstack_elevenLabs.pdf", "Full-Stack Engineer"),
    ("Job_description_devops3_SRA.pdf", "DevOps Engineer III"),  # infrastructure
]


@pytest.mark.parametrize(("name", "title"), POSTINGS)
def test_posting_runs_end_to_end(tmp_path: Path, name: str, title: str) -> None:
    posting = FIXTURES / name
    if not posting.exists():  # the postings are left out of the Docker image
        pytest.skip(f"{name} not present")
    llm = ScriptedLLM([[GOOD_ACME]])
    result = run_tailor(
        SAMPLE, llm, ScriptedReviewer([approve]), job_source=str(posting),
        out_root=tmp_path, compile_pdf=False, embedder=FakeEmbedder(),
    )  # fmt: skip

    [extraction] = llm.extract_prompts
    assert title in extraction  # the PDF's text reached the model
    assert "\r" not in extraction  # line endings normalised
    assert title in llm.edit_prompts[0]  # the posting is shown again when writing edits
    assert [e.block_id for e in result.plan.edits] == [GOOD_ACME["block_id"]]
    assert (result.run_dir / "tailored.tex").exists()
