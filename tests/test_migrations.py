"""The database schema comes from Alembic migrations, and they must match the models."""

import sqlite3
from pathlib import Path

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlmodel import SQLModel, create_engine

from applybot.storage.history import HistoryStore, alembic_config
from applybot.storage.models import RunStatus
from applybot.storage.profile import ProfileStore

# The run table exactly as create_all made it before migrations (copied from a real database).
M8_SCHEMA = """
CREATE TABLE run (
    id INTEGER NOT NULL, thread_id VARCHAR NOT NULL, created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL, status VARCHAR(15) NOT NULL, error VARCHAR,
    company VARCHAR, title VARCHAR, fit_score INTEGER, run_dir VARCHAR NOT NULL,
    base_cv_tex VARCHAR NOT NULL, job_json VARCHAR NOT NULL, analysis_json VARCHAR NOT NULL,
    edits_json VARCHAR, validation_json VARCHAR, review_json VARCHAR, tailored_tex VARCHAR,
    tailored_pdf BLOB, report_md VARCHAR, original_pages INTEGER, tailored_pages INTEGER,
    PRIMARY KEY (id)
);
CREATE UNIQUE INDEX ix_run_thread_id ON run (thread_id);
CREATE INDEX ix_run_created_at ON run (created_at);
INSERT INTO run VALUES (
    1, 'thread-1', '2026-11-18 20:25:18.000000', '2026-11-18 20:26:00.000000', 'completed',
    NULL, 'Vhi', 'Graduate', 80, 'runs/x', 'cv', '{}', '{}', NULL, NULL, NULL, NULL,
    X'25504446', '# Report', 1, 1
);
"""


HEAD = "0005"


def version(db: Path) -> str:
    [(revision,)] = sqlite3.connect(db).execute("SELECT version_num FROM alembic_version")
    return str(revision)


def test_new_database_is_created_at_the_latest_version(tmp_path: Path) -> None:
    HistoryStore(tmp_path / "new.db").close()
    assert version(tmp_path / "new.db") == HEAD


def test_milestone_8_database_is_upgraded_and_keeps_its_runs(tmp_path: Path) -> None:
    db = tmp_path / "m8.db"
    with sqlite3.connect(db) as conn:
        conn.executescript(M8_SCHEMA)

    store = HistoryStore(db)
    run = store.get_run(1)
    assert run is not None
    assert (run.company, run.status, run.tailored_pdf) == ("Vhi", RunStatus.completed, b"%PDF")
    assert (run.facts_md, run.custom_prompt, run.step) == ("", "", None)  # new columns
    store.update_run(1, job_json=None)  # job columns are optional now
    cv = ProfileStore(store.engine).get_cv(run.cv_id)  # its CV moved to the cv table
    store.close()
    assert cv is not None and cv.tex == "cv"
    assert version(db) == HEAD


def test_migrations_match_the_models(tmp_path: Path) -> None:
    """If a model changes without a migration, this fails: write the migration."""
    engine = create_engine(f"sqlite:///{tmp_path / 'db.db'}")
    HistoryStore(tmp_path / "db.db").close()
    with engine.connect() as conn:
        differences = compare_metadata(MigrationContext.configure(conn), SQLModel.metadata)
    assert differences == []


def test_downgrade_and_upgrade_again(tmp_path: Path) -> None:
    db = tmp_path / "db.db"
    HistoryStore(db).close()
    engine = create_engine(f"sqlite:///{db}")
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0001")
    assert version(db) == "0001"
    HistoryStore(db).close()  # opening upgrades it again
    assert version(db) == HEAD


def runs_at_0002(db: Path, cvs: list[str]) -> None:
    """A database as 9A/9B left it, with one run per CV text given."""
    with sqlite3.connect(db) as conn:
        conn.executescript(M8_SCHEMA.split("INSERT INTO")[0])
    engine = create_engine(f"sqlite:///{db}")
    with engine.begin() as conn:
        command.stamp(alembic_config(conn), "0001")
        command.upgrade(alembic_config(conn), "0002")
        for n, tex in enumerate(cvs, start=1):
            conn.exec_driver_sql(
                "INSERT INTO run (id, thread_id, created_at, updated_at, status, base_cv_tex,"
                " facts_md, custom_prompt) VALUES (?, ?, ?, ?, 'completed', ?, '', '')",
                (n, f"t{n}", f"2026-11-2{n} 10:00:00.000000", "2026-11-29 10:00:00.000000", tex),
            )


def test_0003_moves_each_distinct_cv_into_the_cv_table(tmp_path: Path) -> None:
    db = tmp_path / "db.db"
    runs_at_0002(db, ["cv A", "cv B", "cv A"])
    HistoryStore(db).close()  # upgrades to the latest version

    with sqlite3.connect(db) as conn:
        cvs = conn.execute("SELECT id, tex, created_at FROM cv ORDER BY id").fetchall()
        links = conn.execute("SELECT id, cv_id FROM run ORDER BY id").fetchall()
        columns = [row[1] for row in conn.execute("PRAGMA table_info(run)")]
    assert [(id_, tex) for id_, tex, _ in cvs] == [(1, "cv A"), (2, "cv B")]  # A stored once
    assert cvs[0][2].startswith("2026-11-21")  # dated by the oldest run that used it
    assert links == [(1, 1), (2, 2), (3, 1)]
    assert "base_cv_tex" not in columns


def test_0003_downgrade_puts_the_cv_text_back(tmp_path: Path) -> None:
    db = tmp_path / "db.db"
    runs_at_0002(db, ["cv A", "cv B", "cv A"])
    HistoryStore(db).close()
    engine = create_engine(f"sqlite:///{db}")
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0002")
    with sqlite3.connect(db) as conn:
        texts = conn.execute("SELECT base_cv_tex FROM run ORDER BY id").fetchall()
        tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master")}
    assert texts == [("cv A",), ("cv B",), ("cv A",)]
    assert not {"cv", "fact", "profile"} & tables


def test_0004_downgrade_keeps_runs_the_old_version_can_read(tmp_path: Path) -> None:
    db = tmp_path / "db.db"
    runs_at_0002(db, ["cv A", "cv B"])
    store = HistoryStore(db)
    run = store.get_run(1)
    assert run is not None and (run.status, run.fit_threshold) == (RunStatus.completed, None)
    store.update_run(2, status=RunStatus.below_fit, fit_threshold=55)
    store.close()

    engine = create_engine(f"sqlite:///{db}")
    with engine.begin() as conn:
        command.downgrade(alembic_config(conn), "0003")
    with sqlite3.connect(db) as conn:
        statuses = conn.execute("SELECT status FROM run ORDER BY id").fetchall()
    assert statuses == [("completed",), ("failed",)]
