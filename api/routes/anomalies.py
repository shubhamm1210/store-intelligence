import json

from fastapi import APIRouter, Query

from routes.retail import availability, snapshot
from routes.runs import RunAnalytics

router = APIRouter()


@router.get("/anomalies")
def get_anomalies(
    type: str | None = Query(None, description="Filter by type: crowd | loiter | queue"),
    limit: int = Query(50, ge=1, le=500),
    run_id: str | None = None,
):
    scope = RunAnalytics(run_id)
    observed = snapshot(scope) is not None
    supported = {
        "anomaly_crowd": availability(scope, "visible_occupancy", observed),
        "anomaly_loiter": availability(scope, "zone_dwell", observed),
        "anomaly_queue": availability(scope, "checkout_zone_observation", observed),
    }
    types = json.dumps([kind for kind, state in supported.items() if state["status"] == "available"])
    rows = scope.query(
        """SELECT * FROM events
           WHERE event_type IN (SELECT value FROM json_each(:types))
             AND (:event_type IS NULL OR event_type = :event_type)
           ORDER BY timestamp DESC, id DESC LIMIT :limit""",
        types=types,
        event_type=f"anomaly_{type}" if type else None,
        limit=limit,
    )
    # Preserve the existing summary semantics within the selected run.
    summary = scope.query("""
        SELECT event_type, COUNT(*) AS count
        FROM events
        WHERE event_type IN (SELECT value FROM json_each(:types))
        GROUP BY event_type
        ORDER BY count DESC
    """, types=types)
    return {
        **scope.selection, "summary": summary, "events": rows, "total": len(rows),
        "availability": supported,
    }
