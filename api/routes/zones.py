from fastapi import APIRouter
from routes.runs import RunAnalytics

router = APIRouter()


@router.get("/zones/heatmap")
def get_zone_heatmap(run_id: str | None = None):
    scope = RunAnalytics(run_id)
    query = scope.query
    # Only visitors who crossed the configured store-entry line contribute
    # to in-store zone analytics.
    entered_tracks = """
        SELECT DISTINCT track_id
        FROM events
        WHERE event_type = 'person_entered' AND track_id IS NOT NULL
    """
    visits = query(f"""
        SELECT e.zone, COUNT(DISTINCT e.track_id) AS unique_visitors,
               COUNT(*) AS total_visits
        FROM events e
        WHERE e.event_type = 'zone_entered'
          AND e.zone IS NOT NULL
          AND e.track_id IN ({entered_tracks})
        GROUP BY e.zone
        ORDER BY unique_visitors DESC
    """)
    dwell = query(f"""
        SELECT zone,
               ROUND(AVG(exited_at - entered_at), 1) AS avg_dwell_seconds,
               ROUND(MAX(exited_at - entered_at), 1) AS max_dwell_seconds,
               COUNT(*) AS dwell_records
        FROM zone_dwell
        WHERE exited_at IS NOT NULL
          AND track_id IN ({entered_tracks})
        GROUP BY zone
        ORDER BY avg_dwell_seconds DESC
    """)
    dwell_map = {row["zone"]: row for row in dwell}
    result = []
    for visit in visits:
        zone = visit["zone"]
        zone_dwell = dwell_map.get(zone, {})
        result.append({
            "zone": zone,
            "unique_visitors": visit["unique_visitors"],
            "total_visits": visit["total_visits"],
            "avg_dwell_seconds": zone_dwell.get("avg_dwell_seconds", 0),
            "max_dwell_seconds": zone_dwell.get("max_dwell_seconds", 0),
        })
    return {**scope.selection, "zones": result}
