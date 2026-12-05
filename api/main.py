# main.py — FastAPI application
# Run: uvicorn main:app --host 0.0.0.0 --port 8000

import os

from fastapi import FastAPI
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
