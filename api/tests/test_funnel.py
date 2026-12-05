from conftest import add_event, complete_observation
from routes.funnel import get_funnel
from routes.metrics import get_metrics


def record_visit(run, visit, track, start, sequence):
    add_event(run, "person_entered", track, video_timestamp=start, visit_id=visit)
    for i, zone in enumerate(sequence, start=1):
        add_event(run, "zone_entered", track, zone, video_timestamp=start + i, visit_id=visit)
    add_event(run, "person_exited", track, video_timestamp=start + 5, visit_id=visit)


def test_ordered_visit_progression_with_reentry_split_people_and_reversed_stages(run_factory):
    run = run_factory()
    record_visit(run, "v1", 7, 0, ["browse", "checkout"])
    record_visit(run, "v2", 7, 10, ["checkout", "browse"])
    record_visit(run, "v3", 8, 20, ["browse"])
    record_visit(run, "v4", 9, 30, ["checkout"])
    record_visit(run, "v5", 10, 40, ["browse", "checkout"])
    add_event(run, "track_observation_lost", 10, video_timestamp=42.5, visit_id="v5")
    complete_observation(run)

    funnel = get_funnel()
    metrics = get_metrics()
    assert [stage["count"] for stage in funnel["stages"]] == [4, 3, 1]
    assert metrics["total_entries"] == 5 and metrics["total_exits"] == 5
    assert metrics["checkout_engaged_visits"] == 1
    assert funnel["checkout_engagement_rate_pct"] == metrics["checkout_engagement_rate_pct"] == 25


def test_checkout_before_entry_or_after_exit_is_excluded(run_factory):
    run = run_factory()
    record_visit(run, "visit-one", 7, 5, ["browse"])
    add_event(run, "zone_entered", 7, "checkout", video_timestamp=2, visit_id="visit-one")
    add_event(run, "zone_entered", 7, "checkout", video_timestamp=11, visit_id="visit-one")
    complete_observation(run)
    assert [stage["count"] for stage in get_funnel()["stages"]] == [1, 1, 0]
    assert get_funnel()["checkout_engagement_rate_pct"] == 0


def test_funnel_never_joins_browsing_and_checkout_across_cameras(run_factory):
    browse = run_factory(camera_id="camera-a")
    checkout = run_factory(camera_id="camera-b")
    record_visit(browse, "v1", 7, 0, ["browse"])
    record_visit(checkout, "v1", 7, 0, ["checkout"])
    complete_observation(browse)
    complete_observation(checkout)
    for run in (browse, checkout):
        assert get_funnel(run.run_id)["checkout_engagement_rate_pct"] == 0
