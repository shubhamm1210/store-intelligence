from conftest import add_event
from routes import metrics


def test_downstream_events_without_store_entry_are_excluded(run_factory):
    db = run_factory()
    add_event(db, "person_entered", 1)
    add_event(db, "zone_entered", 1, "cash_counter")
    add_event(db, "person_exited", 1)
    add_event(db, "zone_entered", 2, "cash_counter")
    add_event(db, "zone_entered", 2, "bottom_shelf")

    db.finish()
    result = metrics.get_metrics()
    assert result["total_entries"] == 1
    assert result["total_exits"] == 1
    assert result["currently_inside"] == 0
    assert result["converted_count"] == 1
    assert result["conversion_rate_pct"] == 100.0
    assert result["zone_popularity"] == [{"zone": "cash_counter", "visits": 1}]


def test_empty_database_returns_consistent_zero_metrics(run_factory):
    db = run_factory()
    db.finish()
    result = metrics.get_metrics()
    assert result["total_entries"] == 0
    assert result["total_exits"] == 0
    assert result["currently_inside"] == 0
    assert result["peak_occupancy"] == 0
    assert result["avg_dwell_seconds"] == 0
    assert result["converted_count"] == 0
    assert result["conversion_rate_pct"] == 0.0
    assert result["zone_popularity"] == []
