"""Run discovery and a common scope for every analytics query."""

import json

from fastapi import APIRouter, HTTPException, Query

from database import query, query_one

router = APIRouter()

SCOPED_TABLES = """
WITH events AS (SELECT * FROM main.events WHERE run_id = :selected_run_id),
     zone_dwell AS (SELECT * FROM main.zone_dwell WHERE run_id = :selected_run_id)
"""


@router.get("/runs")
def list_runs(limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    runs = query(
        "SELECT * FROM processing_runs ORDER BY started_at DESC, run_id DESC LIMIT ? OFFSET ?",
        (limit, offset),
    )
    for run in runs:
        config = json.loads(run.pop("analytics_config") or "{}")
        run["capabilities"] = config.get("capabilities", {})
        run["scene"] = config.get("scene")
    return {"runs": runs}


class RunAnalytics:
    def __init__(self, run_id):
        if run_id is None:
            run = query_one(
                """SELECT * FROM processing_runs WHERE status = 'completed'
                   ORDER BY finished_at DESC, started_at DESC, run_id DESC LIMIT 1"""
            )
        else:
            run = query_one("SELECT * FROM processing_runs WHERE run_id = ?", (run_id,))
            if run is None:
                raise HTTPException(404, detail={"run_id": run_id, "run_status": "not_found"})
            if run["status"] != "completed":
                raise HTTPException(409, detail={
                    "run_id": run_id,
                    "run_status": run["status"],
                    "measurement_status": "incomplete_run",
                    "failure": run["failure"],
                })

        self.run_id = run["run_id"] if run is not None else None
        self.config = json.loads(run["analytics_config"] or "{}") if run is not None else {}
        self.capabilities = self.config.get("capabilities", {})
        self.selection = {
            "run_id": self.run_id,
            "camera_id": run["camera_id"] if run is not None else None,
            "run_status": "completed" if run is not None else "no_completed_run",
            "capabilities": self.capabilities,
            "scene": self.config.get("scene"),
        }

    def query(self, sql, **params):
        return query(SCOPED_TABLES + sql, {**params, "selected_run_id": self.run_id})

    def query_one(self, sql, **params):
        return query_one(SCOPED_TABLES + sql, {**params, "selected_run_id": self.run_id})
