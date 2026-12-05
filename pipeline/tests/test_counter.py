import sys
from unittest.mock import Mock
from pathlib import Path

import pytest

PIPELINE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE_DIR))

import counter  # noqa: E402


@pytest.fixture
def counter_instance(monkeypatch):
    monkeypatch.setattr(counter, "get_zone", lambda *args, **kwargs: "skin_care")
    return counter.PersonCounter(frame_h=100, frame_w=100, store=Mock())


def track(track_id, foot_y):
    return (track_id, 10, foot_y - 10, 20, foot_y)


def test_downward_footpoint_crossing_counts_one_entry(counter_instance):
    pc = counter_instance
    pc.update([track(7, 40)], frame_no=1, video_timestamp=1)
    pc.update([track(7, 60)], frame_no=2, video_timestamp=2)
    assert pc.total_entries == 1
    assert pc.total_exits == 0
    assert pc.currently_inside == 1


def test_upward_footpoint_crossing_counts_one_exit(counter_instance):
    pc = counter_instance
    pc.update([track(7, 40)], frame_no=1, video_timestamp=1)
    pc.update([track(7, 60)], frame_no=2, video_timestamp=2)
    pc.update([track(7, 40)], frame_no=3, video_timestamp=3)
    assert pc.total_entries == 1
    assert pc.total_exits == 1
    assert pc.currently_inside == 0


def test_same_track_can_reenter_after_exit(counter_instance):
    pc = counter_instance
    pc.update([track(7, 40)], frame_no=1, video_timestamp=1)
    pc.update([track(7, 60)], frame_no=2, video_timestamp=2)
    pc.update([track(7, 40)], frame_no=3, video_timestamp=3)
    pc.update([track(7, 60)], frame_no=4, video_timestamp=4)
    entries = [event for event in pc.store.emit.call_args_list if event[0][0] == "person_entered"]
    assert len(entries) == 2
    assert entries[0][1].get("re_entry") is None
    assert entries[1][1]["re_entry"] is True
    assert pc.total_entries == 2
    assert pc.total_exits == 1
    assert pc.currently_inside == 1


def test_stationary_track_does_not_create_entries(counter_instance):
    pc = counter_instance
    for frame in range(5):
        pc.update([track(7, 40)], frame_no=frame, video_timestamp=frame)
    assert pc.total_entries == 0
    assert pc.total_exits == 0


def test_missing_active_track_is_counted_as_exit(counter_instance):
    pc = counter_instance
    pc.update([track(7, 40)], frame_no=1, video_timestamp=1)
    pc.update([track(7, 60)], frame_no=2, video_timestamp=2)
    pc.update([], frame_no=3, video_timestamp=3)
    assert pc.total_exits == 1
    assert pc.currently_inside == 0
    assert 7 in pc.exited


def test_returns_zone_annotation(counter_instance):
    result = counter_instance.update([track(3, 20)], frame_no=1, video_timestamp=1)
    assert result == [(3, 10, 10, 20, 20, "skin_care")]


def test_anomaly_cooldowns_use_media_time(counter_instance, monkeypatch):
    monkeypatch.setattr(counter, "get_zone", lambda *_: "cash_counter")
    tracks = [track(track_id, 40) for track_id in range(8)]
    for frame, timestamp in enumerate((0, 5, 11, 16)):
        counter_instance.update(tracks, frame_no=frame, video_timestamp=timestamp)
    alerts = [(call.args[0], call.kwargs["video_timestamp"])
              for call in counter_instance.store.emit.call_args_list
              if call.args[0].startswith("anomaly_")]
    assert alerts == [("anomaly_crowd", 0), ("anomaly_queue", 0),
                      ("anomaly_crowd", 11), ("anomaly_queue", 16)]
