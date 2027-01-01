"""Public read-only preview. No access to the operator's local data."""
import json
import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from typing import Literal

from fastapi import FastAPI
from fastapi.responses import FileResponse

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "backend"), str(root)]
scratch = tempfile.TemporaryDirectory()
os.environ["EVENTS_DB"] = str(Path(scratch.name) / "simulation.db")

from main import app as analytics
from store_db import connect

analytics.state.simulation = True
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/api", analytics)


@analytics.get("/samples/{clip}")
def observations(clip: Literal["gallery", "crossing"]):
    """Per-frame detections and matched tracks from the distributed MP4 file."""
    return FileResponse(root / "backend" / "observations" / f"{clip}.json",
                        media_type="application/json",
                        headers={"Cache-Control": "public, max-age=60, s-maxage=3600"})


def simulate(conn, scenario, visitors, hour):
    """Deterministic example events, processed by the regular analytics queries."""
    zones = ["skincare", "fragrance", "makeup", "hair_care", "checkout"]
    config = dict(zones=zones, browse_zones=zones[:-1], checkout_zone="checkout",
                  capabilities={name: True for name in (
                      "ordered_visit_progression", "checkout_engagement", "zone_dwell",
                      "entrance_crossings", "visible_occupancy", "store_occupancy",
                      "checkout_zone_observation")})
    start = datetime(2026, 1, 1, hour, tzinfo=timezone.utc)
    def stamp(seconds):
        return (start + timedelta(seconds=seconds)).isoformat()

    conn.execute("""INSERT INTO processing_runs
        (run_id,camera_id,source_filename,started_at,status,analytics_config)
        VALUES (?, 'simulation', 'synthetic', ?, 'running', ?)""",
        (scenario, stamp(0), json.dumps(config)))

    def event(kind, seconds, track=None, zone=None, **metadata):
        conn.execute("""INSERT INTO events
            (run_id,camera_id,event_type,track_id,visit_id,zone,timestamp,frame_no,video_timestamp,metadata)
            VALUES (?, 'simulation', ?, ?, ?, ?, ?, ?, ?, ?)""",
            (scenario, kind, track, str(track) if track else None, zone,
             stamp(seconds), seconds * 25, seconds, json.dumps(metadata)))

    changes = []
    for track in range(1, visitors + 1):
        entered = track * (6 if hour == 16 else 12)
        event("person_entered", entered, track)
        now = entered + 4
        route = [] if track % 7 == 0 else [zones[track % 4]]
        if route and track % 3 == 0:
            route.append(zones[(track + 1) % 4])
        if route and track % 5 < (3 if hour == 16 else 2):
            route.append("checkout")
        for zone in route:
            duration = 12 + (track * 17 + len(zone)) % 55
            event("zone_entered", now, track, zone)
            if duration >= 64:
                event("anomaly_loiter", now + 60, track, zone)
            conn.execute("""INSERT INTO zone_dwell
                (run_id,camera_id,track_id,zone,entered_at,exited_at,start_observed,outcome)
                VALUES (?, 'simulation', ?, ?, ?, ?, 1, 'complete')""",
                (scenario, track, zone, now, now + duration))
            now += duration + 3
        event("person_exited", now, track)
        changes.extend([(entered, 1), (now, -1)])
    occupancy = peak = 0
    for seconds, delta in sorted(changes):
        occupancy += delta
        peak = max(peak, occupancy)
        if occupancy == 15 and delta > 0:
            event("anomaly_crowd", seconds)
    event("occupancy_summary", seconds + 1, visible=0, tracked_visible=0, estimated=0,
          peak_visible=peak, peak_tracked_visible=peak, peak_estimated=peak)
    conn.execute("UPDATE processing_runs SET finished_at=?, status='completed' WHERE run_id=?",
                 (stamp(seconds + 1), scenario))


with connect(os.environ["EVENTS_DB"]) as db:
    simulate(db, "morning", 27, 10)
    simulate(db, "afternoon", 62, 16)
