# main.py — FastAPI application
# Run: uvicorn main:app --host 0.0.0.0 --port 8000

import os

from fastapi import FastAPI, Response
from routes.metrics import get_metrics
from routes.funnel import get_funnel
from routes.zones import get_zone_heatmap
from routes.anomalies import get_anomalies
from fastapi.middleware.cors import CORSMiddleware

from routes.metrics import router as metrics_router
from routes.funnel import router as funnel_router
from routes.anomalies import router as anomalies_router
from routes.zones import router as zones_router
from routes.runs import router as runs_router
from database import init_db, query_one

# Ensure the shared event schema exists before the first dashboard request.
init_db()

app = FastAPI(
    title="Store Intelligence API",
    description="Retail analytics from the YOLOv8 + ByteTrack detection pipeline",
    version="2.0.0",
)

# Comma-separated frontend origins, e.g. https://your-dashboard.vercel.app
allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_methods=["GET", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(runs_router, tags=["Runs"])
app.include_router(metrics_router, tags=["Metrics"])
app.include_router(funnel_router, tags=["Funnel"])
app.include_router(anomalies_router, tags=["Anomalies"])
app.include_router(zones_router, tags=["Zones"])


@app.get("/dashboard")
def dashboard(response: Response, run_id: str | None = None):
    """Pin all panels to a single completed run and batch dashboard reads."""
    metrics = get_metrics(run_id)
    selected = metrics["run_id"]
    if selected is None:
        return dict(metrics=metrics, funnel={}, heatmap={}, anomalies={})
    if getattr(app.state, "simulation", False):
        response.headers["Cache-Control"] = "public, max-age=60, s-maxage=3600"
    return dict(metrics=metrics, funnel=get_funnel(selected),
                heatmap=get_zone_heatmap(selected),
                anomalies=get_anomalies(type=None, limit=30, run_id=selected),
                simulation=getattr(app.state, "simulation", False))


@app.get("/health")
def health():
    query_one("SELECT 1 AS ok")
    return {"status": "ok", "database": "connected"}


@app.get("/")
def root():
    return {
        "service": "Store Intelligence API",
        "version": "2.0.0",
        "docs": "/docs",
        "endpoints": ["/metrics", "/funnel", "/anomalies", "/zones/heatmap", "/runs", "/health"],
    }
