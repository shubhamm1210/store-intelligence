import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "api"), str(ROOT / "pipeline")]

import database
from event_store import RunStore


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "events.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()
    return path


@pytest.fixture
def run_factory(db_path):
    def start(source="input.mp4", camera_id="camera-a"):
        return RunStore(source, camera_id, path=db_path)
    return start


def add_event(run, event_type, track_id, zone=None, frame_no=0, video_timestamp=0, **fields):
    run.emit(event_type, track_id=track_id, zone=zone, frame_no=frame_no,
             video_timestamp=video_timestamp, **fields)
