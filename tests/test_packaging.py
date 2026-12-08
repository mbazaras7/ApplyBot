"""The packaged app: each part prefers what's shipped with it, and falls back to this
computer's own tools when run from the repo. `bundled()` is faked here (its own tests are
in test_bundle.py), so these run without building anything."""

import os
import shutil
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from applybot import bundle, desktop, launcher
from applybot.latex import compiler
from applybot.tools import cv_index


def shipping(files: dict[str, Path]) -> Callable[[str], Path | None]:
    """A fake `bundled()`: these files are shipped, nothing else is."""
    return lambda relative: files.get(relative)


@pytest.fixture
def shipped_tools(tmp_path: Path) -> dict[str, Path]:
    tectonic = tmp_path / "app" / "vendor" / "tectonic" / "tectonic.exe"
    tectonic.parent.mkdir(parents=True)
    tectonic.write_bytes(b"")
    cache = tmp_path / "app" / "vendor" / "tectonic-cache"
    (cache / "bundles").mkdir(parents=True)
    (cache / "bundles" / "package.tar").write_text("latex packages", encoding="utf-8")
    return {bundle.TECTONIC: tectonic, bundle.TECTONIC_CACHE: cache}


# --- Tectonic -------------------------------------------------------------------------


def test_the_bundled_tectonic_comes_before_the_one_on_path(
    shipped_tools: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(compiler, "bundled", shipping(shipped_tools))
    monkeypatch.setattr(shutil, "which", lambda name: f"C:/on-path/{name}.exe")
    command = compiler._command("cv.tex", Path("out"))
    assert command[0] == str(shipped_tools[bundle.TECTONIC])


def test_from_the_repo_tectonic_comes_from_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(compiler, "bundled", shipping({}))
    monkeypatch.setattr(shutil, "which", lambda name: f"C:/on-path/{name}.exe")
    assert compiler._command("cv.tex", Path("out"))[0] == "C:/on-path/tectonic.exe"
    assert compiler._environment() is None  # its own cache, as before


def test_the_bundled_tectonic_uses_a_cache_seeded_from_the_shipped_one(
    shipped_tools: dict[str, Path], monkeypatch: pytest.MonkeyPatch, data_dir: Path
) -> None:
    monkeypatch.setattr(compiler, "bundled", shipping(shipped_tools))
    environment = compiler._environment()
    assert environment is not None
    cache = Path(environment["TECTONIC_CACHE_DIR"])
    assert cache == data_dir / "tectonic-cache"
    assert (cache / "bundles" / "package.tar").read_text(encoding="utf-8") == "latex packages"
    assert environment["PATH"] == os.environ["PATH"]  # the rest is unchanged


def test_the_cache_is_seeded_only_once(
    shipped_tools: dict[str, Path], monkeypatch: pytest.MonkeyPatch, data_dir: Path
) -> None:
    monkeypatch.setattr(compiler, "bundled", shipping(shipped_tools))
    compiler.tex_cache()
    # Tectonic adds packages a CV needs to its cache; seeding again must not undo that.
    added = data_dir / "tectonic-cache" / "bundles" / "another.tar"
    added.write_text("downloaded later", encoding="utf-8")
    compiler.tex_cache()
    assert added.exists()


def test_an_interrupted_seed_is_redone(
    shipped_tools: dict[str, Path], monkeypatch: pytest.MonkeyPatch, data_dir: Path
) -> None:
    monkeypatch.setattr(compiler, "bundled", shipping(shipped_tools))
    leftover = data_dir / "tectonic-cache.partial"
    leftover.mkdir(parents=True)
    (leftover / "half-copied").write_text("", encoding="utf-8")
    cache = compiler.tex_cache()
    assert (cache / "bundles" / "package.tar").exists()
    assert not leftover.exists()


# --- The embedding model --------------------------------------------------------------


def test_the_bundled_model_is_read_without_the_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cv_index, "bundled", shipping({bundle.FASTEMBED: tmp_path}))
    embedder = cv_index.FastEmbedder()
    assert (embedder.cache_dir, embedder.local_only) == (tmp_path, True)


def test_from_the_repo_the_model_is_downloaded_to_the_home_cache(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(cv_index, "bundled", shipping({}))
    embedder = cv_index.FastEmbedder()
    assert (embedder.cache_dir, embedder.local_only) == (cv_index.CACHE_DIR, False)


def test_a_chosen_cache_folder_may_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # fetch_vendor.py passes the folder to fill, even when a bundled model exists.
    monkeypatch.setattr(cv_index, "bundled", shipping({bundle.FASTEMBED: tmp_path / "app"}))
    embedder = cv_index.FastEmbedder(cache_dir=tmp_path / "new")
    assert (embedder.cache_dir, embedder.local_only) == (tmp_path / "new", False)


# --- The interface ----------------------------------------------------------------------


def test_the_interface_is_the_shipped_one(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APPLYBOT_FRONTEND_DIR", raising=False)
    monkeypatch.setattr(desktop, "bundled", shipping({bundle.FRONTEND: tmp_path}))
    assert desktop.frontend_folder() == tmp_path


def test_the_interface_override_wins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APPLYBOT_FRONTEND_DIR", str(tmp_path / "mine"))
    monkeypatch.setattr(desktop, "bundled", shipping({bundle.FRONTEND: tmp_path}))
    assert desktop.frontend_folder() == tmp_path / "mine"


def test_no_interface_built_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APPLYBOT_FRONTEND_DIR", raising=False)
    monkeypatch.setattr(desktop, "bundled", shipping({}))
    assert desktop.frontend_folder() is None


# --- The window app's log -------------------------------------------------------------


def test_a_windowed_app_logs_to_a_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    path = launcher.log_to_file(tmp_path)
    assert path == tmp_path / "logs" / "applybot.log"
    print("server started")
    sys.stderr.write("a warning\n")
    sys.stdout.close()  # the same stream; flushes it, and frees the file for tmp_path cleanup
    assert path.read_text(encoding="utf-8") == "server started\na warning\n"


def test_with_a_console_nothing_changes(tmp_path: Path) -> None:
    stdout, stderr = sys.stdout, sys.stderr
    assert launcher.log_to_file(tmp_path) is None
    assert (sys.stdout, sys.stderr) == (stdout, stderr)
    assert not (tmp_path / "logs").exists()


def test_a_full_log_starts_over(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "applybot.log").write_bytes(b"x" * (launcher.MAX_LOG_BYTES + 1))
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    path = launcher.log_to_file(tmp_path)
    assert path is not None
    sys.stdout.close()
    assert path.stat().st_size == 0
    assert (logs / "applybot.old.log").stat().st_size == launcher.MAX_LOG_BYTES + 1
