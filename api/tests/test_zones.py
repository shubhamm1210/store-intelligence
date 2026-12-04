import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(API_DIR))

from routes import zones  # noqa: E402


def test_zone_heatmap_returns_only_entered_tracks(monkeypatch):
    def query(sql, params=()):
        if "FROM events e" in sql:
            assert "event_type = 'person_entered'" in sql
            return [{"zone": "cash_counter", "unique_visitors": 1, "total_visits": 2}]
        assert "track_id IN" in sql
        return [{
            "zone": "cash_counter",
            "avg_dwell_seconds": 4.2,
            "max_dwell_seconds": 7.0,
            "dwell_records": 1,
        }]

    monkeypatch.setattr(zones, "query", query)
    result = zones.get_zone_heatmap()
    assert result["zones"] == [{
        "zone": "cash_counter",
        "unique_visitors": 1,
        "total_visits": 2,
        "avg_dwell_seconds": 4.2,
        "max_dwell_seconds": 7.0,
    }]
