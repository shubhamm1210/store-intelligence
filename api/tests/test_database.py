import sqlite3
from concurrent.futures import ThreadPoolExecutor

import pytest

import database
from event_store import RunStore
from routes.metrics import get_metrics
from store_db import connect, init_schema


def test_init_db_creates_shared_event_tables(tmp_path, monkeypatch):
    db_path = tmp_path / "data" / "events.db"
    monkeypatch.setattr(database, "DB_PATH", db_path)

    database.init_db()
    database.init_db()

    assert db_path.exists()
    tables = database.query("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")
    assert [row["name"] for row in tables] == ["events", "processing_runs", "sqlite_sequence", "zone_dwell"]


def test_fresh_database_returns_empty_query_results(db_path):
    assert database.query("SELECT * FROM events") == []
    assert database.query_one("SELECT COUNT(*) AS total FROM events")["total"] == 0


def test_parallel_initialization_of_shared_database(tmp_path):
    with ThreadPoolExecutor(max_workers=8) as workers:
        for batch in range(8):
            path = tmp_path / f"shared-{batch}.db"
            list(workers.map(init_schema, [path] * 8))
            with connect(path) as conn:
                assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"


def test_legacy_migration_preserves_and_isolates_ambiguous_rows(tmp_path, monkeypatch):
    path = tmp_path / "legacy.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    with connect(path) as conn:
        conn.executescript("""
            CREATE TABLE events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, event_type TEXT NOT NULL, track_id INTEGER,
                zone TEXT, timestamp TEXT NOT NULL, frame_no INTEGER, metadata TEXT
            );
            CREATE INDEX idx_events_type ON events(event_type);
            CREATE TABLE zone_dwell (
                track_id INTEGER NOT NULL, zone TEXT NOT NULL, entered_at REAL NOT NULL,
                exited_at REAL, PRIMARY KEY (track_id, zone, entered_at)
            );
            INSERT INTO events VALUES (42, 'person_entered', 5, 'entrance', 'legacy', 12, NULL);
            INSERT INTO zone_dwell VALUES (5, 'entrance', 100, 500);
        """)

    database.init_db()
    database.init_db()
    assert database.query_one("SELECT * FROM legacy_events")["id"] == 42
    assert database.query_one("SELECT * FROM legacy_zone_dwell")["exited_at"] == 500
    assert database.query("SELECT * FROM processing_runs") == []
    assert get_metrics()["run_status"] == "no_completed_run"

    run = RunStore("input.mp4", path=path)
    run.finish()
    database.init_db()
    assert get_metrics()["total_entries"] is None
    assert get_metrics()["avg_dwell_seconds"] is None
    assert database.query_one("SELECT COUNT(*) AS n FROM legacy_events")["n"] == 1


def test_run_constraints_preserve_camera_scope_and_closed_data(run_factory, db_path):
    run = run_factory()
    with pytest.raises(sqlite3.IntegrityError):
        with connect(db_path) as conn:
            conn.execute(
                """INSERT INTO events (run_id, camera_id, event_type, timestamp)
                   VALUES (?, 'wrong-camera', 'person_entered', 'processing')""",
                (run.run_id,),
            )
    run.update_dwell(5, "entrance", 0)
    run.finish()
    with pytest.raises(sqlite3.IntegrityError, match="closed run"):
        run.update_dwell(5, "entrance", 0, 10)
    with pytest.raises(sqlite3.IntegrityError, match="closed run"):
        run.emit("person_entered", track_id=5, frame_no=1, video_timestamp=0.1)
