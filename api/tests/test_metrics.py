from conftest import complete_observation
from event_store import RunStore
from routes.metrics import get_metrics


def test_unavailable_measurements_and_valid_zero_are_distinct(run_factory, db_path):
    assert get_metrics()["total_entries"] is None
    legacy = RunStore("legacy.mp4", path=db_path)
    legacy.finish()
    assert get_metrics()["availability"]["entrance_crossings"]["status"] == "unsupported"
    run = run_factory()
    complete_observation(run)
    metrics = get_metrics()
    assert metrics["total_entries"] == metrics["total_exits"] == metrics["visible_occupancy"] == 0
    assert metrics["dwell_samples"] == 0
    assert metrics["avg_dwell_seconds"] is None
    assert metrics["estimated_store_occupancy"] is None
    assert metrics["checkout_engagement_rate_pct"] is None
    assert metrics["availability"]["checkout_engagement"]["status"] == "insufficient_observations"


def test_detection_and_tracker_occupancy_are_separate_from_legacy_snapshots(run_factory):
    prior = run_factory()
    complete_observation(prior, visible=3)
    metrics = get_metrics(prior.run_id)
    assert metrics["visible_occupancy"] == 3
    assert metrics["detected_visible_occupancy"] is None
    assert metrics["tracked_visible_occupancy"] is None

    run = run_factory()
    run.emit("occupancy_summary", frame_no=20, video_timestamp=1, visible=3, peak_visible=4,
             tracked_visible=0, peak_tracked_visible=2)
    run.finish()
    metrics = get_metrics(run.run_id)
    assert metrics["detected_visible_occupancy"] == 3
    assert metrics["tracked_visible_occupancy"] == 0
    assert metrics["peak_detected_visible_occupancy"] == 4
    assert metrics["peak_tracked_visible_occupancy"] == 2
