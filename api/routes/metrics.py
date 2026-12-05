from fastapi import APIRouter
from routes.runs import RunAnalytics

router = APIRouter()


@router.get("/metrics")
def get_metrics(run_id: str | None = None):
    scope = RunAnalytics(run_id)
    query, query_one = scope.query, scope.query_one
    # Keep KPI denominators consistent with the funnel: distinct track IDs
    # that actually crossed the store-entry line.
    counts = query_one("""
        SELECT
            COUNT(DISTINCT CASE WHEN event_type = 'person_entered' THEN track_id END) AS total_entries,
            COUNT(DISTINCT CASE WHEN event_type = 'person_exited' THEN track_id END) AS total_exits
        FROM events
    """)
    total_entries = counts["total_entries"] or 0
    total_exits = counts["total_exits"] or 0

    latest_states = query("""
        SELECT e.track_id, e.event_type
        FROM events e
        JOIN (
            SELECT track_id, MAX(id) AS latest_id
            FROM events
            WHERE event_type IN ('person_entered', 'person_exited')
              AND track_id IS NOT NULL
            GROUP BY track_id
        ) latest ON latest.latest_id = e.id
    """)
    currently_inside = sum(1 for row in latest_states if row["event_type"] == "person_entered")

    entered_tracks = """
        SELECT DISTINCT track_id
        FROM events
        WHERE event_type = 'person_entered' AND track_id IS NOT NULL
    """
    dwell = query_one(f"""
        SELECT AVG(exited_at - entered_at) AS avg_dwell
        FROM zone_dwell
        WHERE exited_at IS NOT NULL AND track_id IN ({entered_tracks})
    """)
    avg_dwell_seconds = round(dwell["avg_dwell"] or 0, 1)

    converters = query_one(f"""
        SELECT COUNT(DISTINCT track_id) AS converted
        FROM events
        WHERE event_type = 'zone_entered'
          AND zone = 'cash_counter'
          AND track_id IN ({entered_tracks})
    """)
    converted = converters["converted"] or 0
    conversion_rate = round(converted / total_entries * 100, 1) if total_entries else 0.0

    movement_events = query("""
        SELECT event_type, track_id
        FROM events
        WHERE event_type IN ('person_entered', 'person_exited')
          AND track_id IS NOT NULL
        ORDER BY id
    """)
    inside_tracks = set()
    peak = 0
    for event in movement_events:
        if event["event_type"] == "person_entered":
            inside_tracks.add(event["track_id"])
        else:
            inside_tracks.discard(event["track_id"])
        peak = max(peak, len(inside_tracks))

    zone_visits = query(f"""
        SELECT zone, COUNT(DISTINCT track_id) AS visits
        FROM events
        WHERE event_type = 'zone_entered'
          AND zone IS NOT NULL
          AND track_id IN ({entered_tracks})
        GROUP BY zone
        ORDER BY visits DESC
    """)

    return {
        **scope.selection,
        "total_entries": total_entries,
        "total_exits": total_exits,
        "currently_inside": currently_inside,
        "peak_occupancy": peak,
        "avg_dwell_seconds": avg_dwell_seconds,
        "conversion_rate_pct": conversion_rate,
        "converted_count": converted,
        "zone_popularity": zone_visits,
    }
