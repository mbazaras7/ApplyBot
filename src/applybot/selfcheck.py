"""`applybot check`: is everything ApplyBot needs here, and does it work?

Each check does the real thing on a small scale: open the database (running the
migrations), compile the sample CV, embed a sentence. Run on a freshly built package, it
proves the build is complete: nothing was left out of the spec, and the bundled tools work
without a download. CI runs it after building the package.
"""

import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path

from applybot.bundle import FASTEMBED, SAMPLE_CV, TECTONIC, bundled, is_frozen
from applybot.desktop import frontend_folder
from applybot.latex.compiler import compile_tex
from applybot.storage.history import open_history
from applybot.tools.cv_index import FastEmbedder

EMBEDDING_SIZE = 384  # numbers per text for bge-small


class CheckFailed(Exception):
    """A check found a problem; the message says what."""


def check_interface() -> None:
    folder = frontend_folder()
    if folder is None or not (folder / "index.html").exists():
        raise CheckFailed("the interface isn't built (npm run build in frontend/)")


def check_database() -> None:
    open_history()  # creates the database if needed and runs the migrations


def check_latex() -> None:
    if is_frozen() and bundled(TECTONIC) is None:
        raise CheckFailed("Tectonic isn't bundled")
    sample = bundled(SAMPLE_CV)
    if sample is None:
        raise CheckFailed("the sample CV isn't bundled")
    with tempfile.TemporaryDirectory() as tmp:
        tex = Path(tmp) / "sample_cv.tex"
        shutil.copy(sample, tex)
        result = compile_tex(tex)
    if not result.success:
        raise CheckFailed("the sample CV didn't compile:\n" + result.log[-1500:])


def check_embeddings() -> None:
    if is_frozen() and bundled(FASTEMBED) is None:
        raise CheckFailed("the embedding model isn't bundled")
    vector = FastEmbedder().embed_query("deployment pipelines")
    if len(vector) != EMBEDDING_SIZE:
        raise CheckFailed(f"expected {EMBEDDING_SIZE} numbers per text, got {len(vector)}")


CHECKS: list[tuple[str, Callable[[], None]]] = [
    ("Interface", check_interface),
    ("Database", check_database),
    ("LaTeX (Tectonic)", check_latex),
    ("Embedding model", check_embeddings),
]


def run_checks(checks: list[tuple[str, Callable[[], None]]]) -> list[tuple[str, str | None]]:
    """Each check's name and its problem (None if it passed). Every check runs, even after
    one fails, so one run shows everything that's wrong."""
    results: list[tuple[str, str | None]] = []
    for name, check in checks:
        try:
            check()
        except Exception as error:  # report anything, e.g. a missing DLL, not only CheckFailed
            results.append((name, str(error) or type(error).__name__))
        else:
            results.append((name, None))
    return results
