from fastapi import APIRouter

from routes.retail import availability, snapshot
from routes.runs import RunAnalytics

router = APIRouter()


@router.get("/zones/heatmap")
def get_zone_heatmap(run_id: str | None = None):
    scope = RunAnalytics(run_id)
    observed = scope.capabilities.get("zone_dwell") and snapshot(scope) is not None
    rows = scope.query("""
        SELECT zone, COUNT(*) AS observed_intervals,
               COUNT(CASE WHEN start_observed = 1 THEN 1 END) AS zone_entries,
               COUNT(CASE WHEN outcome = 'incomplete' THEN 1 END) AS incomplete_intervals,
               COUNT(CASE WHEN outcome IN ('left_censored', 'right_censored', 'both_censored') THEN 1 END)
                   AS censored_intervals,
               COUNT(CASE WHEN outcome = 'complete' AND exited_at IS NOT NULL THEN 1 END) AS dwell_samples,
               ROUND(AVG(CASE WHEN outcome = 'complete' THEN exited_at - entered_at END), 1) AS avg_dwell_seconds,
               ROUND(MAX(CASE WHEN outcome = 'complete' THEN exited_at - entered_at END), 1) AS max_dwell_seconds
        FROM zone_dwell GROUP BY zone
    """) if observed else []
    by_zone = {row["zone"]: row for row in rows}
    result = [
        by_zone.get(zone, {"zone": zone, "observed_intervals": 0, "zone_entries": 0, "dwell_samples": 0,
                           "incomplete_intervals": 0, "censored_intervals": 0,
                           "avg_dwell_seconds": None, "max_dwell_seconds": None})
        for zone in scope.config.get("zones", [])
    ] if observed else []
    return {
        **scope.selection, "zones": result,
        "availability": {"zone_dwell": availability(scope, "zone_dwell", observed)},
    }
