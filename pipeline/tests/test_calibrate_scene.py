import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "pipeline"))

from calibrate_scene import SceneDraft
from scene import SceneConfiguration


def test_five_provisional_configs_are_valid_and_disable_capabilities():
    paths = sorted((ROOT / "camera-scenes").glob("cam-*.json"))
    assert len(paths) == 5
    for path in paths:
        scene = SceneConfiguration.from_mapping(json.loads(path.read_text(encoding="utf-8")))
        assert scene.camera_id == path.stem
        assert scene.review_status == "proposed"
        assert scene.notes and not scene.regions and not scene.boundaries
        geometry = scene.analytics_geometry(scene.camera_id, *scene.source_dimensions)
        assert not any(geometry.analytics_config()["capabilities"].values())


def test_calibration_edits_validate_and_require_new_approval(tmp_path):
    initial = {
        "schema_version": 1, "camera_id": "fixture", "source_dimensions": {"width": 100, "height": 100},
        "provenance": {"kind": "manual", "provider": "local-fixture"}, "review": {"status": "proposed"},
        "regions": [],
    }
    with pytest.raises(ValueError, match="dimensions"):
        SceneDraft(initial, (100, 99))
    draft = SceneDraft(initial, (100, 100))
    with pytest.raises(ValueError, match="verified semantic"):
        draft.approve("reviewer")
    draft.save_region(None, "inside", "store", [[0, .5], [1, .5], [1, 1], [0, 1]])
    draft.save_region(None, "door", "entrance", [[.3, .4], [.7, .4], [.7, .6], [.3, .6]])
    points = [[.35, .5], [.65, .5], [.5, .75], [.5, .25]]
    with pytest.raises(ValueError, match="direction disagrees"):
        draft.save_boundary("door", points, "negative", .015)
    assert not draft.data.get("entrance_boundaries")
    draft.save_boundary("door", points, "positive", .015)
    draft.approve("reviewer")
    scene = SceneConfiguration.from_mapping(json.loads(draft.as_json()))
    assert scene.analytics_geometry("fixture", 100, 100).entrance is not None
    path = tmp_path / "approved.json"
    draft.export(path)
    with pytest.raises(FileExistsError):
        draft.export(path)
    draft.save_region("inside", "inside", "store", [[0, .5], [1, .5], [1, .95], [0, .95]])
    assert draft.data["review"] == {"status": "proposed"}
    assert json.loads(path.read_text(encoding="utf-8"))["review"]["status"] == "approved"
