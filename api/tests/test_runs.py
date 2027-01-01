from fastapi.testclient import TestClient

import pytest

from conftest import add_event, complete_observation


@pytest.fixture
def client(db_path):
    from main import app
    with TestClient(app) as client:
        yield client


def test_dashboard_pins_panels_to_the_selected_run(client, run_factory):
    empty = client.get("/dashboard").json()
    assert empty["metrics"]["run_id"] is None
    assert not empty["heatmap"]
    first = run_factory()
    complete_observation(first, visible=2)
    second = run_factory()
    complete_observation(second, visible=4)
    assert client.get("/dashboard").json()["metrics"]["visible_occupancy"] == 4
    response = client.get("/dashboard", params={"run_id": first.run_id})
    assert "public" not in response.headers.get("cache-control", "")
    assert response.json()["simulation"] is False
    for panel in ("metrics", "funnel", "heatmap", "anomalies"):
        assert response.json()[panel]["run_id"] == first.run_id
    assert client.get("/dashboard?run_id=missing").status_code == 404


def test_run_isolation_for_reprocessed_source_and_different_cameras(client, run_factory):
    first = run_factory(r"C:\private\CAM 2.mp4", "camera-a")
    repeat = run_factory(r"C:\private\CAM 2.mp4", "camera-a")
    other = run_factory(r"C:\private\CAM 2.mp4", "camera-b")
    assert len({first.run_id, repeat.run_id, other.run_id}) == 3

    for run, zone, dwell, anomaly in [
        (first, "skin_care", 12, "crowd"),
        (repeat, "cash_counter", 5, "queue"),
        (other, "makeup", 7, "loiter"),
    ]:
        run.set_source_properties(25, 1920, 1080)
        add_event(run, "person_entered", 5)
        add_event(run, "zone_entered", 5, zone)
        add_event(run, f"anomaly_{anomaly}", 5, zone, frame_no=25, video_timestamp=1)
        run.update_dwell(5, zone, 0, start_observed=True)
        run.update_dwell(5, zone, 0, dwell, outcome="complete")
        complete_observation(run, visible=1)

    for run, zone, dwell, anomaly in [
        (first, "skin_care", 12, "crowd"),
        (repeat, "cash_counter", 5, "queue"),
        (other, "makeup", 7, "loiter"),
    ]:
        params = {"run_id": run.run_id}
        metrics = client.get("/metrics", params=params).json()
        assert metrics["total_entries"] == 1
        assert metrics["visible_occupancy"] == 1
        assert metrics["avg_dwell_seconds"] == dwell
        assert metrics["camera_id"] == run.camera_id
        funnel = client.get("/funnel", params=params).json()
        assert [stage["count"] for stage in funnel["stages"]] == [0, 0, 0]
        zones = client.get("/zones/heatmap", params=params).json()
        assert [(row["zone"], row["avg_dwell_seconds"]) for row in zones["zones"] if row["dwell_samples"]] == [(zone, dwell)]
        anomalies = client.get("/anomalies", params=params).json()
        assert anomalies["summary"] == [{"event_type": f"anomaly_{anomaly}", "count": 1}]
        event, = anomalies["events"]
        assert (event["run_id"], event["camera_id"], event["track_id"], event["visit_id"]) == (
            run.run_id, run.camera_id, 5, None,
        )
        assert (event["frame_no"], event["video_timestamp"]) == (25, 1)
        assert event["timestamp"].endswith("Z")

    listings = client.get("/runs").json()["runs"]
    assert len(listings) == 3
    assert {r["source_filename"] for r in listings} == {"CAM 2.mp4"}
    assert all(r["finished_at"] and r["source_fps"] == 25 for r in listings)


def test_dwell_write_closes_only_the_selected_run(run_factory, db_path):
    import database

    first = run_factory()
    second = run_factory()
    for run in (first, second):
        run.update_dwell(5, "foh", 0)
    first.update_dwell(5, "foh", 0, 12)
    rows = database.query("SELECT run_id, exited_at FROM zone_dwell")
    assert {row["run_id"]: row["exited_at"] for row in rows} == {
        first.run_id: 12, second.run_id: None,
    }


def test_default_selects_latest_completion_and_reports_other_statuses(client, run_factory):
    for route in ("/metrics", "/funnel", "/zones/heatmap", "/anomalies"):
        response = client.get(route)
        assert response.status_code == 200
        assert response.json()["run_status"] == "no_completed_run"
        assert response.json()["run_id"] is None

    later_finish = run_factory()
    earlier_finish = run_factory()
    earlier_finish.finish()
    later_finish.finish()
    running = run_factory()
    failed = run_factory("rtsp://user:password@camera/path?token=secret")
    failed.finish(failure="opening video: RuntimeError")

    for route in ("/metrics", "/funnel", "/zones/heatmap", "/anomalies"):
        assert client.get(route).json()["run_id"] == later_finish.run_id
        for run_id, status, code in [
            (running.run_id, "running", 409),
            (failed.run_id, "failed", 409),
            ("unknown", "not_found", 404),
        ]:
            response = client.get(route, params={"run_id": run_id})
            assert response.status_code == code
            assert response.json()["detail"]["run_status"] == status

    listing = client.get("/runs").json()["runs"]
    failed_result = next(run for run in listing if run["run_id"] == failed.run_id)
    assert failed_result["failure"] == "opening video: RuntimeError"
    assert failed_result["source_filename"] == "stream"
    assert not any(secret in str(listing) for secret in ("password", "token=secret", "rtsp://"))


def test_scene_review_status_remains_visible_with_unsupported_analytics(client, run_factory):
    from geometry import CameraGeometry

    run = run_factory()
    metadata = {"schema_version": 1, "review_status": "reviewed", "provenance": {"kind": "model", "provider": "fixture"}}
    run.set_analytics_config(CameraGeometry(), scene=metadata)
    complete_observation(run)
    listed, = client.get("/runs").json()["runs"]
    assert listed["scene"] == metadata
    metrics = client.get("/metrics").json()
    assert metrics["scene"] == metadata
    assert metrics["total_entries"] is None
    assert metrics["availability"]["entrance_crossings"]["status"] == "unsupported"
    assert metrics["availability"]["entrance_crossings"]["reason"] == "Scene calibration requires human approval."
