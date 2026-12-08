"""`applybot app`: the real server in a thread, with a fake window that calls it."""

import socket
from pathlib import Path
from urllib.parse import urlsplit

import httpx
import pytest
from typer.testing import CliRunner

from applybot import desktop
from applybot.api.openapi import openapi_schema
from applybot.cli import app


def port_is_free(port: int) -> bool:
    with socket.socket() as probe:
        return probe.connect_ex(("127.0.0.1", port)) != 0


def test_app_serves_the_window_and_stops_when_it_closes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<title>ApplyBot UI</title>", encoding="utf-8")
    monkeypatch.setenv("APPLYBOT_FRONTEND_DIR", str(dist))
    seen: dict[str, object] = {}

    def fake_window(url: str, folder: Path) -> None:
        """Do what the React app will: load the page, then call the API with the token."""
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        token = parts.fragment.removeprefix("token=")
        seen["url"], seen["port"] = url, parts.port
        seen["page"] = httpx.get(f"{base}/").text
        seen["without_token"] = httpx.get(f"{base}/profile").status_code
        seen["with_token"] = httpx.get(
            f"{base}/profile", headers={"Authorization": f"Bearer {token}"}
        ).status_code
        seen["health"] = httpx.get(f"{base}/health").status_code

    desktop.run_app(tmp_path / "data", window=fake_window)

    assert str(seen["url"]).startswith("http://127.0.0.1:")  # this computer only
    assert "#token=" in str(seen["url"])
    assert "ApplyBot UI" in str(seen["page"])
    assert (seen["without_token"], seen["with_token"], seen["health"]) == (401, 200, 200)
    assert isinstance(seen["port"], int) and port_is_free(seen["port"])  # stopped


def test_every_launch_gets_a_new_token(tmp_path: Path) -> None:
    urls: list[str] = []
    for _ in range(2):
        desktop.run_app(tmp_path / "data", window=lambda url, folder: urls.append(url))
    tokens = {urlsplit(url).fragment for url in urls}
    assert len(tokens) == 2


def test_cli_app_command(monkeypatch: pytest.MonkeyPatch, data_dir: Path) -> None:
    calls: list[Path] = []
    monkeypatch.setattr(desktop, "run_app", lambda folder: calls.append(folder))
    result = CliRunner().invoke(app, ["app"])
    assert result.exit_code == 0, result.output
    assert calls == [data_dir]


def test_openapi_schema_describes_the_api() -> None:
    schema = openapi_schema()
    assert {"/runs", "/profile", "/profile/facts/{fact_id}", "/settings"} <= schema["paths"].keys()
    assert "ProfileView" in schema["components"]["schemas"]


def test_bridge_returns_the_chosen_folder() -> None:
    class FakeWindow:
        def __init__(self, chosen: list[str] | None) -> None:
            self.chosen = chosen
            self.dialogs: list[object] = []

        def create_file_dialog(self, dialog_type: object) -> list[str] | None:
            self.dialogs.append(dialog_type)
            return self.chosen

    import webview

    bridge = desktop.DesktopBridge()
    bridge._window = FakeWindow(["C:/Users/me/Documents"])
    assert bridge.choose_folder() == "C:/Users/me/Documents"
    assert bridge._window.dialogs == [webview.FileDialog.FOLDER]

    bridge._window = FakeWindow(None)  # cancelled
    assert bridge.choose_folder() is None


def test_bridge_exposes_only_its_methods() -> None:
    # pywebview hands the page every public attribute of the bridge and walks into each one.
    # A public window attribute made it walk the window's native objects, flooding the console.
    bridge = desktop.DesktopBridge()
    bridge._window = object()
    assert [name for name in dir(bridge) if not name.startswith("_")] == ["choose_folder"]
