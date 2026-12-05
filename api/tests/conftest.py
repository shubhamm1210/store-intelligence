import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "api"), str(ROOT / "pipeline")]

import database
from event_store import RunStore
from geometry import CameraGeometry


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = tmp_path / "events.db"
    monkeypatch.setattr(database, "DB_PATH", path)
    database.init_db()
    return path


@pytest.fixture
def run_factory(db_path):
    def start(source="input.mp4", camera_id="camera-a"):
        run = RunStore(source, camera_id, path=db_path)
        region = [[0, 0], [1, 0], [1, 1], [0, 1]]
        run.set_analytics_config(CameraGeometry.from_mapping({
            "entrance": {"start": [0, 0.5], "end": [1, 0.5], "inward": "positive"},
            "store_region": region,
            "zones": {name: region for name in ("browse", "checkout", "skin_care", "cash_counter", "makeup")},
            "browse_zones": ["browse", "skin_care", "makeup"], "checkout_zone": "checkout",
            "visit_coverage": True,
        }))
        return run
    return start


def add_event(run, event_type, track_id, zone=None, frame_no=0, video_timestamp=0, **fields):
    run.emit(event_type, track_id=track_id, zone=zone, frame_no=frame_no,
             video_timestamp=video_timestamp, **fields)


def complete_observation(run, visible=0):
    run.emit("occupancy_summary", frame_no=1000, video_timestamp=100, visible=visible, peak_visible=visible)
    run.finish()
