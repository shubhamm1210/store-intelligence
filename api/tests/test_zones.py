from conftest import complete_observation
from routes.zones import get_zone_heatmap


def test_zone_heatmap_reports_samples_without_averaging_censored_intervals(run_factory):
    run = run_factory()
    for start, end, outcome in [(0, 4, "complete"), (8, 14, "complete"),
                                (15, 100, "right_censored"), (100, 200, "incomplete")]:
        run.update_dwell(1, "browse", start, start_observed=True)
        run.update_dwell(1, "browse", start, end, outcome=outcome)
    complete_observation(run)
    by_zone = {row["zone"]: row for row in get_zone_heatmap()["zones"]}
    assert by_zone["browse"] == {
        "zone": "browse", "zone_entries": 4, "observed_intervals": 4, "dwell_samples": 2,
        "avg_dwell_seconds": 5, "max_dwell_seconds": 6, "incomplete_intervals": 1,
        "censored_intervals": 1,
    }
    assert by_zone["checkout"]["dwell_samples"] == 0
    assert by_zone["checkout"]["avg_dwell_seconds"] is None
