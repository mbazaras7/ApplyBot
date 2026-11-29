"""The API's OpenAPI description, without starting a server.

FastAPI builds this from the routes and Pydantic models (it's what /docs shows). The
frontend generates its TypeScript types from it, so both sides share one definition of
the data.
"""

import tempfile
from pathlib import Path
from typing import Any

from applybot.api.app import create_app
from applybot.service.runs import ReadOnlyLLM, RunManager


def openapi_schema() -> dict[str, Any]:
    # A throwaway data folder: building the app needs a RunManager, but nothing runs.
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        manager = RunManager(Path(folder), ReadOnlyLLM)
        try:
            return create_app(manager, Path(folder)).openapi()
        finally:
            manager.close()
