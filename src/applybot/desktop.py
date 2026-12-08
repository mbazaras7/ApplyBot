"""The desktop app: the API and its window, in one process.

    applybot app
      -> start the API on a free port of 127.0.0.1, in a background thread
      -> open a native window (pywebview, using Windows' built-in Edge engine) on it
      -> when the window closes, stop the server

The window is the only thing told the per-launch token (in the URL's #fragment, which a
browser never sends to the server), so other programs on this computer can't use the API.
"""

import os
import secrets
import socket
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import uvicorn

from applybot.api.app import create_app
from applybot.bundle import FRONTEND, bundled
from applybot.service.runs import RunManager
from applybot.service.settings import make_llm

STARTUP_TIMEOUT = 30.0

WindowOpener = Callable[[str, Path], None]


def frontend_folder() -> Path | None:
    """The built React app (`npm run build` in frontend/): shipped inside the packaged app,
    or frontend/dist in the repo. APPLYBOT_FRONTEND_DIR overrides it. None if it isn't
    built; the API then serves a page saying how to build it."""
    override = os.environ.get("APPLYBOT_FRONTEND_DIR")
    return Path(override) if override else bundled(FRONTEND)


def free_port() -> int:
    """A port nothing is using right now (the OS picks one when asked for port 0)."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port: int = probe.getsockname()[1]
        return port


class DesktopBridge:
    """Python methods the page can call as `window.pywebview.api.<name>()` (pywebview's
    js_api), for things a web page can't do itself, like a native folder picker. Only the
    window ApplyBot opens has it; in a normal browser it doesn't exist."""

    def __init__(self) -> None:
        # Private (underscore): pywebview exposes every public attribute to the page and walks
        # into it, which for the window means its whole native object tree.
        self._window: Any = None  # set once the window exists

    def choose_folder(self) -> str | None:
        """Windows' folder picker; the chosen folder, or None if cancelled."""
        import webview

        chosen = self._window.create_file_dialog(webview.FileDialog.FOLDER)
        return chosen[0] if chosen else None


def open_window(url: str, folder: Path) -> None:
    """Open the app's window on `url` and wait until the user closes it."""
    import webview  # imported here: only `applybot app` needs it

    bridge = DesktopBridge()
    bridge._window = webview.create_window(
        "ApplyBot", url, width=1200, height=800, min_size=(900, 600), js_api=bridge
    )
    # The window's browser data (e.g. remembered UI settings) lives in the data folder.
    webview.start(private_mode=False, storage_path=str(folder / "webview"))


def run_app(folder: Path, window: WindowOpener = open_window, port: int | None = None) -> None:
    """Run ApplyBot as a desktop app until its window is closed."""
    token = secrets.token_urlsafe(32)
    port = port or free_port()
    manager = RunManager(folder, lambda: make_llm(folder), out_root=folder / "runs")
    app = create_app(manager, folder, token=token, frontend=frontend_folder())
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    thread = threading.Thread(target=server.run, name="applybot-server", daemon=True)
    thread.start()

    deadline = time.monotonic() + STARTUP_TIMEOUT
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            raise RuntimeError("The ApplyBot server didn't start.")
        time.sleep(0.05)
    try:
        window(f"http://127.0.0.1:{port}/#token={token}", folder)
    finally:
        server.should_exit = True  # uvicorn's way to stop: finish requests, run shutdown
        thread.join(timeout=STARTUP_TIMEOUT)
