import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from counter import PersonCounter
from geometry import CameraGeometry


def box(tid, x, y):
    return tid, x - 5, y - 20, x + 5, y


def setup(**options):
    config = {
        "entrance": {"start": [0.3, 0.5], "end": [0.7, 0.5], "inward": "positive", "tolerance": 0.02},
        "store_region": [[0, 0.5], [1, 0.5], [1, 1], [0, 1]],
        "zones": {"browse": [[0.1, 0.6], [0.45, 0.6], [0.45, 0.9], [0.1, 0.9]]},
        **options,
    }
    return PersonCounter(100, 100, Mock(), CameraGeometry.from_mapping(config))


def feed(counter, points, times=None):
    for i, y in enumerate(points):
        tracks = [] if y is None else [box(7, *(y if isinstance(y, tuple) else (40, y)))]
        counter.update(tracks, i, i / 10 if times is None else times[i])


def events(counter, kind):
    return [call.kwargs for call in counter.store.emit.call_args_list if call.args[0] == kind]


def test_confirmed_inward_outward_and_repeat_visit():
    pc = setup()
    feed(pc, [40, 40, 60, 60, 40, 40, 60, 60, 40, 40])
    entries = events(pc, "person_entered")
    exits = events(pc, "person_exited")
    assert [e["frame_no"] for e in entries] == [3, 7]
    assert [e["frame_no"] for e in exits] == [5, 9]
    assert [e["visit_id"] for e in entries] == [e["visit_id"] for e in exits]
    assert len({e["visit_id"] for e in entries}) == 2


@pytest.mark.parametrize("points", [
    [40, 40, 49, 51, 49, 51, 60, 40],
    [(80, 40), (80, 40), (80, 60), (80, 60)],
    [40, 40, None, 60, 60],
])
def test_no_unsupported_crossings(points):
    pc = setup()
    feed(pc, points)
    assert pc.total_entries == pc.total_exits == 0


def test_appearance_inside_and_confirmed_exit_without_fabricated_visit():
    pc = setup()
    feed(pc, [60, 60, 40, 40])
    assert pc.total_entries == 0 and pc.total_exits == 1
    assert events(pc, "person_exited")[0]["visit_id"] is None


def test_short_occlusion_does_not_fabricate_exit_and_can_resume_same_side():
    pc = setup()
    feed(pc, [40, 40, 60, 60, None, 60, 60, 40, 40])
    entry, = events(pc, "person_entered")
    lost, = events(pc, "track_observation_lost")
    resumed, = events(pc, "track_observation_resumed")
    exit, = events(pc, "person_exited")
    assert lost["last_seen_frame"] == 3 and exit["frame_no"] == 8
    assert {e["visit_id"] for e in (entry, lost, resumed, exit)} == {entry["visit_id"]}


def test_permanent_loss_and_crossing_after_long_gap_are_uncertain():
    pc = setup()
    feed(pc, [40, 40, 60, 60, 40, 40], [0, .1, .2, .3, 2, 2.1])
    assert pc.total_entries == 1 and pc.total_exits == 0
    lost, = events(pc, "track_observation_lost")
    uncertain, = events(pc, "visit_uncertain")
    assert lost["frame_no"] == 4 and uncertain["frame_no"] == 3
    assert lost["reason"] == "media_gap"


def test_clip_end_marks_open_visit_incomplete_without_exit():
    pc = setup()
    feed(pc, [40, 40, 60, 60])
    pc.finish()
    assert events(pc, "visit_incomplete")[0]["frame_no"] == 3
    assert pc.total_exits == 0


def test_repeated_zone_dwell_uses_footpoints_and_stable_intervals():
    pc = setup()
    feed(pc, [55, 55, 70, 71, 56, 73, 55, 55, 75, 75, 55, 55])
    rows = [c for c in pc.store.update_dwell.call_args_list if c.kwargs.get("outcome")]
    assert [c.kwargs["outcome"] for c in rows] == ["complete", "complete"]
    assert [c.args[2:4] for c in rows] == [(0.2, 0.5), (0.8, 0.9)]
    assert len(events(pc, "zone_entered")) == 2


def test_zone_at_clip_start_and_end_is_censored():
    pc = setup()
    feed(pc, [70, 70, 55, 55, 70, 70])
    pc.finish()
    rows = [c for c in pc.store.update_dwell.call_args_list if c.kwargs.get("outcome")]
    assert [c.kwargs["outcome"] for c in rows] == ["left_censored", "right_censored"]
    assert [c.args[2:4] for c in rows] == [(0, 0.1), (0.4, 0.5)]


def test_zone_gap_never_adds_unobserved_dwell():
    pc = setup()
    feed(pc, [55, 55, 70, 70, None], [0, .1, .2, .3, 2])
    row = pc.store.update_dwell.call_args_list[-1]
    assert row.args[2:4] == (0.2, 0.3)
    assert row.kwargs["outcome"] == "incomplete"


def test_visible_occupancy_is_independent_of_invalid_negative_store_estimate():
    pc = setup(entrance_coverage=True, initial_occupancy=0)
    feed(pc, [60, 60, 40, 40])
    pc.finish()
    summary, = events(pc, "occupancy_summary")
    assert pc.store_count == -1
    assert (summary["visible"], summary["peak_visible"], summary["estimated"]) == (0, 1, None)


def test_store_occupancy_can_be_estimated_with_declared_coverage_and_initial_count():
    pc = setup(entrance_coverage=True, initial_occupancy=0)
    feed(pc, [40, 40, 60, 60])
    pc.finish()
    summary, = events(pc, "occupancy_summary")
    assert (summary["visible"], summary["estimated"], summary["peak_estimated"]) == (1, 1, 1)


def test_visible_occupancy_includes_observed_boxes_without_tracker_ids():
    pc = setup()
    pc.update([], 0, 0, observed_boxes=[box(7, 40, 70)[1:]])
    pc.finish()
    assert events(pc, "occupancy_summary")[0]["visible"] == 1
    assert events(pc, "occupancy_summary")[0]["tracked_visible"] == 0
    assert not events(pc, "person_entered")


def test_frame_step_gap_uses_media_time_even_when_tracker_id_persists():
    pc = setup(max_gap_seconds=0.75)
    pc.update([box(7, 40, 40)], 0, 0)
    pc.update([box(7, 40, 40)], 24, 0.8)
    pc.update([box(7, 40, 60)], 25, 0.84)
    pc.update([box(7, 40, 60)], 26, 0.87)
    lost, = events(pc, "track_observation_lost")
    assert lost["reason"] == "media_gap"
    assert lost["last_seen_frame"] == 0
    assert pc.total_entries == 0
    assert not events(pc, "track_observation_resumed")


def test_short_gap_with_unobserved_inward_movement_invalidates_estimate():
    pc = setup(entrance_coverage=True, initial_occupancy=2)
    feed(pc, [40, 40, None, 60, 60])
    pc.finish()
    assert pc.total_entries == 0
    assert events(pc, "occupancy_summary")[0]["estimated"] is None


def test_anomaly_cooldown_uses_video_time():
    pc = setup(max_gap_seconds=20)
    tracks = [box(tid, 40, 70) for tid in range(8)]
    for frame, time in enumerate([0, 5, 11]):
        pc.update(tracks, frame, time)
    assert [e["video_timestamp"] for e in events(pc, "anomaly_crowd")] == [0, 11]
