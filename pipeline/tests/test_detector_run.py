import importlib.util
import json
import sys
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import pytest

PIPELINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE))

import event_store
from store_db import connect


@pytest.fixture
def detector(monkeypatch):
    fake_cv = SimpleNamespace(CAP_PROP_FPS=1, CAP_PROP_POS_MSEC=2)
    monkeypatch.setitem(sys.modules, "cv2", fake_cv)
    monkeypatch.setitem(sys.modules, "ultralytics", SimpleNamespace(YOLO=None))
    spec = importlib.util.spec_from_file_location("detector_under_test", PIPELINE / "detector.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Capture:
    def __init__(self, fps, positions):
        self.fps = fps
        self.positions = positions
        self.index = -1
        self.released = False

    def isOpened(self):
        return True

    def get(self, prop):
        return self.fps if prop == 1 else self.positions[self.index]

    def read(self):
        self.index += 1
        if self.index >= len(self.positions):
            return False, None
        return True, SimpleNamespace(shape=(100, 100, 3), index=self.index)

    def release(self):
        self.released = True


class Tracker:
    def add_callback(self, event, callback):
        assert event == "on_predict_postprocess_end"
        self.callback = callback

    def track(self, frame, **kwargs):
        x = 5 if frame.index < 8 else 40
        box = SimpleNamespace(tolist=lambda: [x, 30, x + 10, 50])
        self.callback(SimpleNamespace(results=[SimpleNamespace(boxes=SimpleNamespace(id=None, xyxy=[box]))]))
        return [SimpleNamespace(boxes=SimpleNamespace(id=[5], xyxy=[box]))]


def test_reprocessing_and_frame_skipping_keep_media_timing(detector, monkeypatch, tmp_path):
    path = tmp_path / "events.db"
    monkeypatch.setenv("EVENTS_DB", str(path))
    monkeypatch.setattr(detector, "YOLO", lambda model: Tracker())
    camera = tmp_path / "camera.json"
    camera.write_text(json.dumps({"zones": {"entrance": [[0, 0], [0.2, 0], [0.2, 1], [0, 1]]}}))
    summaries = []
    processing_times = []
    run_ids = []
    for step in (1, 7):
        ticks = count(0, step)
        monkeypatch.setattr(event_store, "utc_now", lambda: f"2026-01-01T00:00:{next(ticks):02d}Z")
        # No usable PTS after frame zero. Original indices set the 20 fps fallback.
        cap = Capture(20, [0] * 13)
        detector.cv2.VideoCapture = lambda source: cap
        run_id = detector.run("CAM 2.mp4", write_video=False, frame_step=4, max_frames=4,
                              camera_config=camera)
        run_ids.append(run_id)
        assert cap.released
        with connect(path) as conn:
            events = conn.execute(
                """SELECT event_type, frame_no, video_timestamp, timestamp FROM events
                   WHERE run_id = ? AND track_id = 5 ORDER BY id""", (run_id,),
            ).fetchall()
            dwell = conn.execute(
                """SELECT entered_at, exited_at FROM zone_dwell
                   WHERE run_id = ? AND zone = 'entrance'""", (run_id,),
            ).fetchone()
            summaries.append(([(r[0], r[1], r[2]) for r in events], tuple(dwell)))
            processing_times.append([r["timestamp"] for r in events])

    assert run_ids[0] != run_ids[1]
    expected = ([("zone_observed", 0, 0), ("zone_exited", 12, 0.6)], (0, 0.2))
    assert summaries == [expected, expected]
    assert processing_times[0] != processing_times[1]


def test_unusable_media_clock_marks_run_failed_with_safe_diagnostics(detector, monkeypatch, tmp_path):
    path = tmp_path / "events.db"
    monkeypatch.setenv("EVENTS_DB", str(path))
    cap = Capture(0, [0, 0])
    detector.cv2.VideoCapture = lambda source: cap
    monkeypatch.setattr(detector, "YOLO", lambda model: Tracker())
    with pytest.raises(RuntimeError, match="resolving media timestamp: ValueError"):
        detector.run("rtsp://username:secret@host/path", write_video=False)
    assert cap.released
    with connect(path) as conn:
        run = conn.execute("SELECT * FROM processing_runs").fetchone()
        assert run["finished_at"]
        assert (run["status"], run["source_fps"], run["source_filename"]) == ("failed", None, "stream")
        assert run["failure"] == "resolving media timestamp: ValueError"
        assert conn.execute("SELECT event_type FROM events ORDER BY id DESC").fetchone()[0] == "pipeline_failed"


@pytest.mark.parametrize(("width", "later_width", "status"), [
    (100, 100, "completed"), (101, 100, "failed"), (100, 101, "failed"),
])
def test_versioned_scene_checks_real_dimensions_and_persists_review(
    detector, monkeypatch, tmp_path, width, later_width, status,
):
    path = tmp_path / "events.db"
    monkeypatch.setenv("EVENTS_DB", str(path))

    class SceneCapture(Capture):
        def read(self):
            ok, frame = super().read()
            if ok and self.index > 0:
                frame.shape = (100, later_width, 3)
            return ok, frame

    detector.cv2.VideoCapture = lambda source: SceneCapture(20, [0, 50])
    model_calls = []

    def model_loader(name):
        model_calls.append(name)
        return Tracker()

    monkeypatch.setattr(detector, "YOLO", model_loader)
    camera = tmp_path / "scene.json"
    camera.write_text(json.dumps({
        "schema_version": 1, "camera_id": "cam-a",
        "source_dimensions": {"width": width, "height": 100},
        "regions": [{"id": "browse", "type": "browsing", "polygon": [[0, 0], [1, 0], [1, 1], [0, 1]]}],
        "provenance": {"kind": "model", "provider": "fixture"},
        "review": {"status": "proposed"},
    }))
    kwargs = dict(write_video=False, camera_id="cam-a", camera_config=camera)
    if status == "failed":
        with pytest.raises(RuntimeError, match="validating camera configuration"):
            detector.run("clip.mp4", **kwargs)
    else:
        detector.run("clip.mp4", **kwargs)

    with connect(path) as conn:
        run = conn.execute("SELECT * FROM processing_runs").fetchone()
        assert (run["status"], run["width"], run["height"]) == (status, 100, 100)
        if status == "completed":
            analytics = json.loads(run["analytics_config"])
            assert model_calls
            assert analytics["scene"]["review_status"] == "proposed"
            assert not any(analytics["capabilities"].values())
            assert not conn.execute("SELECT 1 FROM events WHERE event_type LIKE 'zone_%'").fetchone()
        else:
            assert bool(model_calls) == (width == 100)
