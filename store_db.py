"""Connection and schema shared by the detector and API."""

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import monotonic, sleep

LOCK_TIMEOUT = 15


def database_path():
    default = Path(__file__).resolve().parent / "pipeline" / "events.db"
    return Path(os.environ.get("EVENTS_DB", default)).expanduser()


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


@contextmanager
def connect(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=LOCK_TIMEOUT)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:
            yield conn
    finally:
        conn.close()


SCHEMA = (
    """CREATE TABLE IF NOT EXISTS processing_runs (
        run_id TEXT PRIMARY KEY NOT NULL,
        camera_id TEXT NOT NULL,
        source_filename TEXT NOT NULL,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        source_fps REAL CHECK (source_fps > 0),
        width INTEGER CHECK (width > 0),
        height INTEGER CHECK (height > 0),
        status TEXT NOT NULL CHECK (status IN ('running', 'completed', 'failed')),
        failure TEXT,
        UNIQUE (run_id, camera_id),
        CHECK ((status = 'running') = (finished_at IS NULL)),
        CHECK ((status = 'failed') = (failure IS NOT NULL))
    )""",
    """CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id TEXT NOT NULL,
        camera_id TEXT NOT NULL,
        event_type TEXT NOT NULL,
        track_id INTEGER,
        visit_id TEXT,
        zone TEXT,
        timestamp TEXT NOT NULL,
        frame_no INTEGER CHECK (frame_no >= 0),
        video_timestamp REAL CHECK (video_timestamp >= 0),
        metadata TEXT,
        FOREIGN KEY (run_id, camera_id) REFERENCES processing_runs (run_id, camera_id),
        CHECK ((frame_no IS NULL) = (video_timestamp IS NULL))
    )""",
    """CREATE TABLE IF NOT EXISTS zone_dwell (
        run_id TEXT NOT NULL,
        camera_id TEXT NOT NULL,
        track_id INTEGER NOT NULL,
        zone TEXT NOT NULL,
        entered_at REAL NOT NULL CHECK (entered_at >= 0),
        exited_at REAL CHECK (exited_at >= entered_at),
        PRIMARY KEY (run_id, track_id, zone, entered_at),
        FOREIGN KEY (run_id, camera_id) REFERENCES processing_runs (run_id, camera_id)
    )""",
    """CREATE INDEX IF NOT EXISTS idx_runs_status_finished
       ON processing_runs (status, finished_at DESC, started_at DESC, run_id DESC)""",
    """CREATE INDEX IF NOT EXISTS idx_events_run_type_track
       ON events (run_id, event_type, track_id)""",
    """CREATE INDEX IF NOT EXISTS idx_events_run_id
       ON events (run_id, id)""",
    """CREATE TRIGGER IF NOT EXISTS events_require_running_run BEFORE INSERT ON events
       WHEN (SELECT status FROM processing_runs WHERE run_id = NEW.run_id) <> 'running'
       BEGIN SELECT RAISE(ABORT, 'Cannot append events to a closed run'); END""",
    """CREATE TRIGGER IF NOT EXISTS dwell_insert_requires_running_run BEFORE INSERT ON zone_dwell
       WHEN (SELECT status FROM processing_runs WHERE run_id = NEW.run_id) <> 'running'
       BEGIN SELECT RAISE(ABORT, 'Cannot open dwell in a closed run'); END""",
    """CREATE TRIGGER IF NOT EXISTS dwell_update_requires_running_run BEFORE UPDATE ON zone_dwell
       WHEN (SELECT status FROM processing_runs WHERE run_id = OLD.run_id) <> 'running'
       BEGIN SELECT RAISE(ABORT, 'Cannot change dwell in a closed run'); END""",
)


def enable_wal(conn):
    # Changing the journal mode can fail immediately on concurrent first access,
    # even with a connection busy timeout.
    deadline = monotonic() + LOCK_TIMEOUT
    while True:
        try:
            mode = conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
            if mode != "wal":
                raise RuntimeError("SQLite did not enable WAL mode")
            return
        except sqlite3.OperationalError as exc:
            primary_code = exc.sqlite_errorcode & 0xff
            if primary_code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) or monotonic() >= deadline:
                raise
            sleep(0.05)


def init_schema(path):
    """Archive pre-run tables intact and initialize the scoped schema atomically."""
    with connect(path) as conn:
        enable_wal(conn)
        conn.execute("BEGIN IMMEDIATE")
        for table in ("events", "zone_dwell"):
            columns = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            if columns and "run_id" not in columns:
                conn.execute(f"ALTER TABLE {table} RENAME TO legacy_{table}")
        for statement in SCHEMA:
            conn.execute(statement)
        run_columns = {row["name"] for row in conn.execute("PRAGMA table_info(processing_runs)")}
        if "analytics_config" not in run_columns:
            conn.execute("ALTER TABLE processing_runs ADD COLUMN analytics_config TEXT")
        dwell_columns = {row["name"] for row in conn.execute("PRAGMA table_info(zone_dwell)")}
        if "outcome" not in dwell_columns:
            conn.execute("""ALTER TABLE zone_dwell ADD COLUMN outcome TEXT
                            CHECK (outcome IN ('complete', 'incomplete', 'left_censored',
                                               'right_censored', 'both_censored'))""")
            conn.execute("ALTER TABLE zone_dwell ADD COLUMN end_reason TEXT")
        if "start_observed" not in dwell_columns:
            conn.execute("ALTER TABLE zone_dwell ADD COLUMN start_observed INTEGER CHECK (start_observed IN (0, 1))")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_events_run_visit ON events (run_id, visit_id, video_timestamp)")
