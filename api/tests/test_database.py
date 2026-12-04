import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

import database  # noqa: E402


def test_init_db_creates_shared_event_tables(tmp_path, monkeypatch):
    db_path = tmp_path / "data" / "events.db"
    monkeypatch.setattr(database, "DB_PATH", db_path)

    database.init_db()

    assert db_path.exists()
    tables = database.query(
        "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name"
    )
    assert [row["name"] for row in tables] == ["events", "sqlite_sequence", "zone_dwell"]


def test_fresh_database_returns_empty_query_results(tmp_path, monkeypatch):
    db_path = tmp_path / "events.db"
    monkeypatch.setattr(database, "DB_PATH", db_path)

    database.init_db()

    assert database.query("SELECT * FROM events") == []
    assert database.query_one("SELECT COUNT(*) AS total FROM events")["total"] == 0
