"""Files shipped with ApplyBot: the built interface, Tectonic, its LaTeX packages and the
embedding model.

In the packaged app they're in PyInstaller's folder (`sys._MEIPASS`); from the repo, in the
project folder. `bundled()` is the one place that knows the difference; callers fall back
to the computer's own tools when it returns None.
"""

import sys
from pathlib import Path

# src/applybot/bundle.py -> the repository root, where frontend/dist is when not packaged.
REPO_ROOT = Path(__file__).resolve().parents[2]

# Where the spec puts the bundled tools (scripts/fetch_vendor.py downloads them).
TECTONIC = "vendor/tectonic/tectonic.exe"
TECTONIC_CACHE = "vendor/tectonic-cache"
FASTEMBED = "vendor/fastembed"
FRONTEND = "frontend/dist"
SAMPLE_CV = "tests/fixtures/sample_cv.tex"  # for `applybot check`


def is_frozen() -> bool:
    """True inside the packaged app (PyInstaller sets `sys.frozen`)."""
    return getattr(sys, "frozen", False) is True


def bundled(relative: str) -> Path | None:
    """The shipped file or folder at `relative` (e.g. "vendor/tectonic/tectonic.exe"), or
    None if it isn't there.
    """
    # sys._MEIPASS only exists in the packaged app, so mypy doesn't know it.
    root = Path(sys._MEIPASS) if is_frozen() else REPO_ROOT  # type: ignore[attr-defined]
    path = root / relative
    if path.exists():
        return path
    return None
