"""`bundled()`: finding shipped files in the packaged app and in the repo."""

import sys
from pathlib import Path

import pytest

from applybot import bundle


@pytest.fixture
def packaged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Pretend to be the packaged app, unpacked into tmp_path (what PyInstaller sets)."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    return tmp_path


def test_finds_a_shipped_file_in_the_packaged_app(packaged: Path) -> None:
    tectonic = packaged / "vendor" / "tectonic" / "tectonic.exe"
    tectonic.parent.mkdir(parents=True)
    tectonic.write_bytes(b"")
    assert bundled_path(bundle.TECTONIC) == tectonic.resolve()


def test_finds_a_shipped_folder_in_the_packaged_app(packaged: Path) -> None:
    (packaged / "vendor" / "fastembed").mkdir(parents=True)
    assert bundled_path(bundle.FASTEMBED) == (packaged / "vendor" / "fastembed").resolve()


def test_missing_in_the_packaged_app_is_none(packaged: Path) -> None:
    assert bundle.bundled(bundle.TECTONIC) is None


def test_packaged_app_never_looks_in_the_repo(packaged: Path) -> None:
    # pyproject.toml exists in the repo, but not in the (empty) unpacked folder.
    assert (bundle.REPO_ROOT / "pyproject.toml").exists()
    assert bundle.bundled("pyproject.toml") is None


def test_from_the_repo_looks_in_the_repo() -> None:
    assert not bundle.is_frozen()
    assert bundle.bundled("pyproject.toml") == bundle.REPO_ROOT / "pyproject.toml"


def test_missing_in_the_repo_is_none() -> None:
    assert bundle.bundled("vendor/no-such-tool.exe") is None


def bundled_path(relative: str) -> Path:
    found = bundle.bundled(relative)
    assert found is not None, f"{relative} not found"
    return Path(found).resolve()
