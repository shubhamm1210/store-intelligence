"""Definitions shared by the KPI, zone and visit progression endpoints."""

import json


def availability(scope, capability, has_observations=True, reason="There are no valid observations."):
    if scope.run_id is None:
        return {"status": "insufficient_observations", "reason": "No completed run is available."}
    if not scope.capabilities.get(capability):
        scene = scope.config.get("scene")
        reason = ("Scene calibration requires human approval."
                  if scene and scene["review_status"] != "approved"
                  else "The selected run lacks the required camera configuration.")
        return {"status": "unsupported", "reason": reason}
    if not has_observations:
        return {"status": "insufficient_observations", "reason": reason}
    return {"status": "available"}


def snapshot(scope):
    row = scope.query_one("""
        SELECT metadata FROM events WHERE event_type = 'occupancy_summary' ORDER BY id DESC LIMIT 1
    """)
    return json.loads(row["metadata"]) if row else None


def progression(scope, observed):
    supported = scope.capabilities.get("ordered_visit_progression") and observed
    if not supported:
        return None, None, None, None

    row = scope.query_one("""
        , visits AS (
            SELECT entry.visit_id, entry.track_id, MIN(entry.video_timestamp) AS entered_at,
                   MIN(exit.video_timestamp) AS exited_at
            FROM events entry
            JOIN events exit ON exit.visit_id = entry.visit_id AND exit.track_id = entry.track_id
                AND exit.event_type = 'person_exited' AND exit.video_timestamp > entry.video_timestamp
            WHERE entry.event_type = 'person_entered' AND entry.visit_id IS NOT NULL
                AND NOT EXISTS (
                    SELECT 1 FROM events gap WHERE gap.visit_id = entry.visit_id
                    AND gap.event_type IN ('track_observation_lost', 'visit_uncertain', 'visit_incomplete')
                )
            GROUP BY entry.visit_id, entry.track_id
        ), browsing AS (
            SELECT visit.*, (
                SELECT MIN(e.video_timestamp) FROM events e
                WHERE e.visit_id = visit.visit_id AND e.track_id = visit.track_id AND e.event_type = 'zone_entered'
                    AND e.zone IN (SELECT value FROM json_each(:browse_zones))
                    AND e.video_timestamp > visit.entered_at AND e.video_timestamp < visit.exited_at
            ) AS browsed_at FROM visits visit
        )
        SELECT COUNT(*) AS eligible, COUNT(browsed_at) AS browsed,
               COUNT(CASE WHEN EXISTS (
                   SELECT 1 FROM events e
                   WHERE e.visit_id = browsing.visit_id AND e.track_id = browsing.track_id
                     AND e.event_type = 'zone_entered' AND e.zone = :checkout_zone
                     AND e.video_timestamp > browsing.browsed_at AND e.video_timestamp < browsing.exited_at
               ) THEN 1 END) AS engaged
        FROM browsing
    """, browse_zones=json.dumps(scope.config["browse_zones"]), checkout_zone=scope.config["checkout_zone"])
    eligible, browsed, engaged = row["eligible"], row["browsed"], row["engaged"]
    return eligible, browsed, engaged, round(engaged * 100 / eligible, 1) if eligible else None


def dwell_summary(scope):
    return scope.query_one("""
        SELECT COUNT(*) AS samples, ROUND(AVG(exited_at - entered_at), 1) AS average
        FROM zone_dwell WHERE outcome = 'complete' AND exited_at IS NOT NULL
    """)
