from conftest import add_event
from routes import funnel


def test_funnel_deduplicates_tracker_ids_and_caps_later_stages(run_factory):
    db = run_factory()

    # Track 1 enters, browses repeatedly, reaches billing, and exits.
    add_event(db, "person_entered", 1)
    add_event(db, "person_entered", 1)  # duplicate event for the same tracker
    add_event(db, "zone_entered", 1, "skin_care")
    add_event(db, "zone_entered", 1, "makeup")
    add_event(db, "zone_entered", 1, "cash_counter")
    add_event(db, "person_exited", 1)

    # Track 2 enters and reaches billing, but never browses.
    add_event(db, "person_entered", 2)
    add_event(db, "zone_entered", 2, "cash_counter")
    add_event(db, "person_exited", 2)

    # Track 3 has downstream events but never entered; it must be excluded.
    add_event(db, "zone_entered", 3, "skin_care")
    add_event(db, "zone_entered", 3, "cash_counter")
    add_event(db, "person_exited", 3)

    db.finish()
    result = funnel.get_funnel()
    stages = {stage["stage"]: stage for stage in result["stages"]}

    assert stages["entered"]["count"] == 2
    assert stages["browsed"]["count"] == 1
    assert stages["reached_billing"]["count"] == 1
    assert stages["converted"]["count"] == 1
    assert result["overall_conversion_pct"] == 50.0


def test_empty_event_table_returns_zero_counts(run_factory):
    db = run_factory()
    db.finish()
    result = funnel.get_funnel()

    assert [stage["count"] for stage in result["stages"]] == [0, 0, 0, 0]
    assert result["overall_conversion_pct"] == 0.0
