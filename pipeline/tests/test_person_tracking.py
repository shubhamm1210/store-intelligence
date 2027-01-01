import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from person_tracking import PersonTracker


def result(boxes, ids=None):
    return SimpleNamespace(boxes=SimpleNamespace(
        id=ids, xyxy=[SimpleNamespace(tolist=lambda box=box: list(box)) for box in boxes],
    ))


class SimulatedModel:
    def __init__(self, raw, matched, ids, *, skip_callback=False):
        self.raw = raw
        self.tracked = result(matched, ids)
        self.callback = None
        self.skip_callback = skip_callback

    def add_callback(self, event, callback):
        assert event == "on_predict_postprocess_end"
        self.callback = callback

    def track(self, frame, **options):
        assert options["classes"] == [0]
        assert options["conf"] == 0.25
        prediction = SimpleNamespace(results=[result(self.raw)])
        if not self.skip_callback:
            self.callback(prediction)
        prediction.results[0] = self.tracked
        return prediction.results


def make_tracker(model):
    return PersonTracker(model, confidence=.25, iou=.5, device="cpu")


def test_raw_detections_survive_matched_result_replacement():
    raw = ((10, 10, 20, 20), (40, 40, 50, 50))
    tracker = make_tracker(SimulatedModel(raw, raw[:1], [7]))
    frame = tracker.observe(None)
    assert frame.detections == raw
    assert frame.tracks == ((7, *raw[0]),)
    assert frame.unmatched_detections == 1


def test_no_tracker_output_does_not_turn_raw_boxes_into_tracked_occupancy():
    raw = ((10, 10, 20, 20),)
    tracker = make_tracker(SimulatedModel(raw, raw, None))
    frame = tracker.observe(None)
    assert frame.detections == raw and frame.tracks == ()
    assert frame.unmatched_detections == 1


def test_missing_raw_callback_fails_instead_of_silently_using_matched_boxes():
    tracker = make_tracker(SimulatedModel((), (), None, skip_callback=True))
    with pytest.raises(RuntimeError, match="not captured"):
        tracker.observe(None)
