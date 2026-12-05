"""SQLite access for the API."""

import sys
from pathlib import Path

# Keep the existing `cd api; uvicorn main:app` entry point.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from store_db import connect, database_path, init_schema

DB_PATH = database_path()


def init_db():
    init_schema(DB_PATH)


def query(sql, params=()):
    with connect(DB_PATH) as conn:
        return [dict(row) for row in conn.execute(sql, params)]


def query_one(sql, params=()):
    with connect(DB_PATH) as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row is not None else None
