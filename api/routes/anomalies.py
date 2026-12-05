from fastapi import APIRouter, Query

from routes.runs import RunAnalytics

router = APIRouter()


@router.get("/anomalies")
def get_anomalies(
    type: str | None = Query(None, description="Filter by type: crowd | loiter | queue"),
    limit: int = Query(50, ge=1, le=500),
    run_id: str | None = None,
):
    scope = RunAnalytics(run_id)
    rows = scope.query(
        """SELECT * FROM events
           WHERE event_type GLOB 'anomaly_*' AND (:event_type IS NULL OR event_type = :event_type)
           ORDER BY timestamp DESC, id DESC LIMIT :limit""",
        event_type=f"anomaly_{type}" if type else None,
        limit=limit,
    )
    # Preserve the existing summary semantics within the selected run.
    summary = scope.query("""
        SELECT event_type, COUNT(*) AS count
        FROM events
        WHERE event_type GLOB 'anomaly_*'
        GROUP BY event_type
        ORDER BY count DESC
    """)
    return {**scope.selection, "summary": summary, "events": rows, "total": len(rows)}
