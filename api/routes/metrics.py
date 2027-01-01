from fastapi import APIRouter

from routes.retail import availability, dwell_summary, progression, snapshot
from routes.runs import RunAnalytics

router = APIRouter()


@router.get("/metrics")
def get_metrics(run_id: str | None = None):
    scope = RunAnalytics(run_id)
    frame = snapshot(scope)
    observed = frame is not None
    frame = frame or {}
    separated = "tracked_visible" in frame
    detected_visible = frame.get("visible") if separated else None
    counts = scope.query_one("""
        SELECT COUNT(CASE WHEN event_type = 'person_entered' THEN 1 END) AS entries,
               COUNT(CASE WHEN event_type = 'person_exited' THEN 1 END) AS exits
        FROM events
    """)
    crossing = availability(scope, "entrance_crossings", observed)
    dwell = dwell_summary(scope)
    eligible, _, engaged, rate = progression(scope, observed)
    return {
        **scope.selection,
        "total_entries": counts["entries"] if crossing["status"] == "available" else None,
        "total_exits": counts["exits"] if crossing["status"] == "available" else None,
        "visible_occupancy": frame.get("visible"),
        "peak_visible_occupancy": frame.get("peak_visible"),
        "detected_visible_occupancy": detected_visible,
        "peak_detected_visible_occupancy": frame.get("peak_visible") if separated else None,
        "tracked_visible_occupancy": frame.get("tracked_visible"),
        "peak_tracked_visible_occupancy": frame.get("peak_tracked_visible"),
        "estimated_store_occupancy": frame.get("estimated"),
        "peak_estimated_store_occupancy": frame.get("peak_estimated"),
        "avg_dwell_seconds": dwell["average"],
        "dwell_samples": dwell["samples"] if scope.capabilities.get("zone_dwell") else None,
        "eligible_visits": eligible,
        "checkout_engaged_visits": engaged,
        "checkout_engagement_rate_pct": rate,
        "availability": {
            "entrance_crossings": crossing,
            "visible_occupancy": availability(scope, "visible_occupancy", frame.get("visible") is not None),
            "detected_visible_occupancy": availability(
                scope, "visible_occupancy", detected_visible is not None,
                "This run does not have separate detector and tracker occupancy measurements.",
            ),
            "store_occupancy": availability(scope, "store_occupancy", frame.get("estimated") is not None,
                                            "Initial occupancy or continuous entrance coverage could not be reconciled."),
            "zone_dwell": availability(scope, "zone_dwell", dwell["samples"] > 0,
                                      "No zone interval has both an observed start and an observed end."),
            "checkout_engagement": availability(scope, "checkout_engagement", rate is not None,
                                               "No fully observed, completed visits are eligible."),
        },
    }
