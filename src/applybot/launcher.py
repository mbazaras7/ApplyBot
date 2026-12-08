"""The packaged app's entry point: what ApplyBot.exe runs (see packaging/applybot.spec).

ApplyBot.exe is a windowed program, so it has no console. Python then sets `sys.stdout`
and `sys.stderr` to None, and anything that writes to them (uvicorn's logging, a warning,
the traceback of a crash) fails. `log_to_file` gives them a log file in the data folder
instead, which is also where to look when something goes wrong.
"""

import sys
from pathlib import Path

LOG_NAME = "applybot.log"
MAX_LOG_BYTES = 1_000_000  # then the log starts over, keeping one old copy


def log_to_file(folder: Path) -> Path | None:
    """Point missing output streams at `folder/logs/applybot.log`; the log's path, or None
    if there was a console already (running from a terminal)."""
    if sys.stdout is not None and sys.stderr is not None:
        return None
    logs = folder / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    path = logs / LOG_NAME
    if path.exists() and path.stat().st_size > MAX_LOG_BYTES:
        path.replace(path.with_suffix(".old.log"))
    stream = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - open for the app's life
    sys.stdout = sys.stdout or stream
    sys.stderr = sys.stderr or stream
    return path


def main() -> None:
    from applybot.desktop import run_app
    from applybot.storage.paths import data_dir

    folder = data_dir()
    log_to_file(folder)
    run_app(folder)
