# database.py — shared SQLite connection for the API.
# The API and CV pipeline resolve the same default file in local development.
# Set EVENTS_DB=/data/events.db when both containers share a mounted volume.

import os
import sqlite3
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = REPO_ROOT / "pipeline" / "events.db"
DB_PATH = Path(os.environ.get("EVENTS_DB", str(DEFAULT_DB))).expanduser()


def get_conn():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=15, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 15000")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn


def init_db():
    """Create the event schema so a fresh API deployment has valid empty states."""
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                track_id INTEGER,
                zone TEXT,
                timestamp TEXT NOT NULL,
                frame_no INTEGER,
                metadata TEXT
            );

            CREATE TABLE IF NOT EXISTS zone_dwell (
                track_id INTEGER NOT NULL,
                zone TEXT NOT NULL,
                entered_at REAL NOT NULL,
                exited_at REAL,
                PRIMARY KEY (track_id, zone, entered_at)
            );

            CREATE INDEX IF NOT EXISTS idx_events_type ON events(event_type);
            CREATE INDEX IF NOT EXISTS idx_events_track ON events(track_id);
            CREATE INDEX IF NOT EXISTS idx_events_timestamp ON events(timestamp);
            """
        )
        conn.commit()
    finally:
        conn.close()


def query(sql: str, params: tuple = ()):
    conn = get_conn()
    try:
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def query_one(sql: str, params: tuple = ()):
    conn = get_conn()
    try:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()
