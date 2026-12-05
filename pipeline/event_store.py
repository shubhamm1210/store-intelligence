"""Persist processing runs, events and dwell intervals in SQLite."""

import json
import re
import sys
from pathlib import Path, PurePosixPath
from uuid import uuid4

# Keep the existing `python pipeline/detector.py` entry point.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store_db import connect, database_path, init_schema, utc_now


def source_filename(source):
    if isinstance(source, int):
        return f"device-{source}"
    source = str(source)
    if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]+:", source):
        # URL paths and query parameters can also contain credentials.
        return "stream"
    name = PurePosixPath(source.replace("\\", "/")).name
    return re.sub(r"[^a-zA-Z0-9 ._-]", "_", name).strip(" .")[:255] or "video"


class RunStore:
    def __init__(self, source, camera_id=None, path=None):
        self.path = database_path() if path is None else path
        self.run_id = uuid4().hex
        filename = source_filename(source)
        if camera_id is not None and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 ._-]{0,127}", camera_id):
            raise ValueError("Camera ID must be a short label using letters, digits, spaces, dots, underscores or hyphens")
        self.camera_id = camera_id or Path(filename).stem[:128] or "camera"
        init_schema(self.path)
        with connect(self.path) as conn:
            conn.execute(
                """INSERT INTO processing_runs (run_id, camera_id, source_filename, started_at, status)
                   VALUES (?, ?, ?, ?, 'running')""",
                (self.run_id, self.camera_id, filename, utc_now()),
            )
            payload = self._insert_event(conn, "pipeline_started")
        print(json.dumps(payload))

    def set_source_properties(self, fps, width, height):
        with connect(self.path) as conn:
            conn.execute(
                """UPDATE processing_runs SET source_fps = ?, width = ?, height = ?
                   WHERE run_id = ? AND status = 'running'""",
                (fps, width, height, self.run_id),
            )

    def set_analytics_config(self, geometry, *, scene=None):
        config = geometry.analytics_config()
        if scene is not None:
            config["scene"] = scene
        with connect(self.path) as conn:
            conn.execute(
                "UPDATE processing_runs SET analytics_config = ? WHERE run_id = ? AND status = 'running'",
                (json.dumps(config), self.run_id),
            )

    def finish(self, *, failure=None, **summary):
        status = "failed" if failure is not None else "completed"
        timestamp = utc_now()
        with connect(self.path) as conn:
            event_type = "pipeline_failed" if failure is not None else "pipeline_finished"
            payload = self._insert_event(conn, event_type, timestamp=timestamp, **summary)
            result = conn.execute(
                """UPDATE processing_runs SET status = ?, finished_at = ?, failure = ?
                   WHERE run_id = ? AND status = 'running'""",
                (status, timestamp, failure, self.run_id),
            )
            if result.rowcount != 1:
                raise RuntimeError("Processing run is already closed")
        print(json.dumps(payload))

    def _insert_event(self, conn, event_type, track_id=None, zone=None, frame_no=None,
                      video_timestamp=None, visit_id=None, timestamp=None, **extra):
        timestamp = timestamp or utc_now()
        conn.execute(
            """INSERT INTO events
               (run_id, camera_id, event_type, track_id, visit_id, zone, timestamp, frame_no, video_timestamp, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (self.run_id, self.camera_id, event_type, track_id, visit_id, zone,
             timestamp, frame_no, video_timestamp, json.dumps(extra) if extra else None),
        )
        return {
            "run_id": self.run_id, "camera_id": self.camera_id, "event_type": event_type,
            "track_id": track_id, "visit_id": visit_id, "zone": zone, "timestamp": timestamp,
            "frame_no": frame_no, "video_timestamp": video_timestamp, **extra,
        }

    def emit(self, event_type, **fields):
        with connect(self.path) as conn:
            payload = self._insert_event(conn, event_type, **fields)
        print(json.dumps(payload))

    def update_dwell(self, track_id, zone, entered_at, exited_at=None, *,
                     outcome=None, end_reason=None, start_observed=None):
        with connect(self.path) as conn:
            if exited_at is None:
                conn.execute(
                    """INSERT INTO zone_dwell (run_id, camera_id, track_id, zone, entered_at, start_observed)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (self.run_id, self.camera_id, track_id, zone, entered_at, start_observed),
                )
            else:
                result = conn.execute(
                    """UPDATE zone_dwell SET exited_at = ?, outcome = ?, end_reason = ?
                       WHERE run_id = ? AND track_id = ? AND zone = ? AND entered_at = ?
                         AND exited_at IS NULL""",
                    (exited_at, outcome, end_reason, self.run_id, track_id, zone, entered_at),
                )
                if result.rowcount != 1:
                    raise RuntimeError("No open dwell interval for this run and track")
