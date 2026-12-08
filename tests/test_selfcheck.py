"""`applybot check`: every check runs, problems are reported, and the exit code says
whether everything works (what CI relies on after building the package)."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from applybot import selfcheck
from applybot.cli import app


def passes() -> None:
    pass


def fails() -> None:
    raise selfcheck.CheckFailed("Tectonic isn't bundled")


def crashes() -> None:
    raise OSError("DLL load failed")


def test_every_check_runs_and_reports_its_problem() -> None:
    results = selfcheck.run_checks([("A", fails), ("B", passes), ("C", crashes)])
    assert results == [("A", "Tectonic isn't bundled"), ("B", None), ("C", "DLL load failed")]


def test_cli_check_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(selfcheck, "CHECKS", [("Interface", passes), ("Database", passes)])
    result = CliRunner().invoke(app, ["check"])
    assert result.exit_code == 0, result.output
    assert "OK    Interface" in result.output
    assert "Everything works." in result.output


def test_cli_check_fails_with_exit_code_1(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(selfcheck, "CHECKS", [("Interface", passes), ("LaTeX", fails)])
    result = CliRunner().invoke(app, ["check"])
    assert result.exit_code == 1
    assert "FAIL  LaTeX: Tectonic isn't bundled" in result.output


def test_interface_check_finds_a_missing_build(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("APPLYBOT_FRONTEND_DIR", str(tmp_path))  # no index.html in it
    with pytest.raises(selfcheck.CheckFailed, match="isn't built"):
        selfcheck.check_interface()


def test_database_check_creates_and_migrates(data_dir: Path) -> None:
    selfcheck.check_database()
    assert (data_dir / "applybot.db").exists()


def test_the_packaged_app_needs_its_own_tectonic(monkeypatch: pytest.MonkeyPatch) -> None:
    # Tectonic on this computer's PATH doesn't count: the package must work without it.
    monkeypatch.setattr(selfcheck, "is_frozen", lambda: True)
    monkeypatch.setattr(selfcheck, "bundled", lambda relative: None)
    with pytest.raises(selfcheck.CheckFailed, match="Tectonic isn't bundled"):
        selfcheck.check_latex()


def test_the_packaged_app_needs_its_own_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(selfcheck, "is_frozen", lambda: True)
    monkeypatch.setattr(selfcheck, "bundled", lambda relative: None)
    with pytest.raises(selfcheck.CheckFailed, match="model isn't bundled"):
        selfcheck.check_embeddings()
