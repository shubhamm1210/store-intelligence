import sqlite3
import sys
from pathlib import Path

import pytest

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

from routes import metrics  # noqa: E402


@pytest.fixture
def event_database(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.executescript("""
        CREATE TABLE events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            track_id INTEGER,
            zone TEXT,
            timestamp TEXT,
            frame_no INTEGER,
            metadata TEXT
        );
        CREATE TABLE zone_dwell (
            track_id INTEGER NOT NULL,
            zone TEXT NOT NULL,
            entered_at REAL NOT NULL,
            exited_at REAL
        );
    """)

    def query(sql, params=()):
        return [dict(row) for row in connection.execute(sql, params).fetchall()]

    def query_one(sql, params=()):
        row = connection.execute(sql, params).fetchone()
        return dict(row) if row is not None else None

    monkeypatch.setattr(metrics, "query", query)
    monkeypatch.setattr(metrics, "query_one", query_one)
    yield connection
    connection.close()


def add_event(db, event_type, track_id, zone=None):
    db.execute(
        "INSERT INTO events (event_type, track_id, zone, timestamp) VALUES (?, ?, ?, ?)",
        (event_type, track_id, zone, "2026-12-04T00:00:00Z"),
    )
    db.commit()


def test_downstream_events_without_store_entry_are_excluded(event_database):
    db = event_database
    add_event(db, "person_entered", 1)
    add_event(db, "zone_entered", 1, "cash_counter")
    add_event(db, "person_exited", 1)
    add_event(db, "zone_entered", 2, "cash_counter")
    add_event(db, "zone_entered", 2, "bottom_shelf")

    result = metrics.get_metrics()
    assert result["total_entries"] == 1
    assert result["total_exits"] == 1
    assert result["currently_inside"] == 0
    assert result["converted_count"] == 1
    assert result["conversion_rate_pct"] == 100.0
    assert result["zone_popularity"] == [{"zone": "cash_counter", "visits": 1}]


def test_empty_database_returns_consistent_zero_metrics(event_database):
    result = metrics.get_metrics()
    assert result["total_entries"] == 0
    assert result["total_exits"] == 0
    assert result["currently_inside"] == 0
    assert result["peak_occupancy"] == 0
    assert result["avg_dwell_seconds"] == 0
    assert result["converted_count"] == 0
    assert result["conversion_rate_pct"] == 0.0
    assert result["zone_popularity"] == []
