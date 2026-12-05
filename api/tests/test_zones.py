from conftest import add_event
from routes import zones


def test_zone_heatmap_returns_only_entered_tracks(run_factory):
    run = run_factory()
    add_event(run, "person_entered", 1)
    add_event(run, "zone_entered", 1, "cash_counter")
    add_event(run, "zone_entered", 1, "cash_counter")
    add_event(run, "zone_entered", 2, "cash_counter")
    for track_id, entered_at, exited_at in [(1, 0, 1.4), (1, 2, 9), (2, 0, 50)]:
        run.update_dwell(track_id, "cash_counter", entered_at)
        run.update_dwell(track_id, "cash_counter", entered_at, exited_at)
    run.finish()

    result = zones.get_zone_heatmap()
    assert result["zones"] == [{
        "zone": "cash_counter",
        "unique_visitors": 1,
        "total_visits": 2,
        "avg_dwell_seconds": 4.2,
        "max_dwell_seconds": 7.0,
    }]
