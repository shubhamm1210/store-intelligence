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
