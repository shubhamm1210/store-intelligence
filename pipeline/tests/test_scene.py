import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scene import SceneConfiguration, parse_camera_settings, reject_duplicate_fields
from scene_provider import (InvalidSceneProposal, RepresentativeFrame, SceneProviderFailure,
                            SceneRequest, propose_scene)


def rectangle(x0, y0, x1, y1):
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


@pytest.fixture
def data():
    return {
        "schema_version": 1, "camera_id": "cam-a", "source_dimensions": {"width": 1920, "height": 1080},
        "regions": [
            {"id": "floor", "type": "store", "polygon": rectangle(0, .5, 1, 1)},
            {"id": "door", "type": "entrance", "polygon": rectangle(.3, .4, .7, .6)},
            {"id": "shelves", "type": "browsing", "polygon": rectangle(.1, .6, .4, .9), "confidence": .9},
            {"id": "register", "type": "checkout", "polygon": rectangle(.6, .6, .9, .9)},
            {"id": "queue-area", "type": "waiting", "polygon": rectangle(.4, .6, .55, .9)},
            {"id": "aisle", "type": "passage", "polygon": rectangle(0, .6, .1, .9)},
            {"id": "unclassified", "type": "unknown", "polygon": rectangle(.9, .6, 1, .9),
             "confidence": None, "uncertainty": "Partially obscured"},
        ],
        "entrance_boundaries": [{"region_id": "door", "start": [.35, .5], "end": [.65, .5],
                                 "inward": "positive", "inside_reference": [.5, .7],
                                 "outside_reference": [.5, .3]}],
        "provenance": {"kind": "manual", "provider": "fixture"},
        "review": {"status": "approved", "reviewer": "reviewer-a"},
        "analytics": {"visit_coverage": True, "entrance_coverage": True, "initial_occupancy": 0},
    }


def calibrated(scene):
    return scene.analytics_geometry("cam-a", 1920, 1080)


def test_multiple_scene_types_compile_into_existing_geometry(data):
    scene = SceneConfiguration.from_mapping(data)
    assert {region.kind for region in scene.regions} == {
        "store", "entrance", "browsing", "checkout", "waiting", "passage", "unknown",
    }
    assert scene.regions[-1].uncertainty == "Partially obscured"
    geometry = calibrated(scene)
    assert tuple(geometry.zones) == ("shelves", "register", "queue-area", "aisle")
    assert geometry.browse_zones == ("shelves",)
    assert geometry.entrance.distance((.5, .7)) > 0
    assert all(geometry.analytics_config()["capabilities"].values())


@pytest.mark.parametrize("coordinate", [-.2, 1.01, float("nan"), float("inf"), True, "0.5"])
def test_invalid_polygon_coordinates(data, coordinate):
    data["regions"][2]["polygon"][0][0] = coordinate
    with pytest.raises(ValueError, match="normalized image"):
        SceneConfiguration.from_mapping(data)


@pytest.mark.parametrize("vertices", [
    [[.1, .1], [.8, .9], [.2, .8], [.9, .1]],  # Crosses with nonzero signed area.
    [[.1, .1], [.8, .8], [.1, .8], [.8, .1]],  # Bow tie.
])
def test_self_intersecting_polygons_are_rejected(data, vertices):
    data["regions"][2]["polygon"] = vertices
    with pytest.raises(ValueError, match="self-intersect"):
        SceneConfiguration.from_mapping(data)


def test_degenerate_polygon_and_duplicate_ids_are_rejected(data):
    data["regions"][2]["polygon"] = [[.1, .1], [.2, .2], [.3, .3]]
    with pytest.raises(ValueError):
        SceneConfiguration.from_mapping(data)
    data["regions"][2]["polygon"] = rectangle(.1, .6, .4, .9)
    data["regions"][2]["id"] = data["regions"][1]["id"]
    with pytest.raises(ValueError, match="Duplicate region"):
        SceneConfiguration.from_mapping(data)


@pytest.mark.parametrize(("field", "value", "message"), [
    ("start", [.65, .5], "finite entrance"),
    ("end", [.9, .5], "entire boundary"),
    ("region_id", "shelves", "entrance region"),
    ("inward", "negative", "direction disagrees"),
    ("inside_reference", [.5, .505], "direction disagrees"),
])
def test_invalid_entrance_boundaries(data, field, value, message):
    data["entrance_boundaries"][0][field] = value
    with pytest.raises(ValueError, match=message):
        SceneConfiguration.from_mapping(data)


def test_gate_cannot_bridge_a_concavity(data):
    data["regions"][1]["polygon"] = [
        [.1, .1], [.9, .1], [.9, .9], [.65, .9], [.65, .35], [.35, .35], [.35, .9], [.1, .9],
    ]
    data["entrance_boundaries"][0].update(start=[.2, .6], end=[.8, .6])
    with pytest.raises(ValueError, match="entire boundary"):
        SceneConfiguration.from_mapping(data)


def test_boundary_references_must_also_match_store_polygon(data):
    data["regions"][0]["polygon"] = rectangle(0, .8, 1, 1)
    with pytest.raises(ValueError, match="configured store region"):
        SceneConfiguration.from_mapping(data)


@pytest.mark.parametrize(("removed", "disabled"), [
    ("entrance", {"entrance_crossings", "store_occupancy", "checkout_engagement", "ordered_visit_progression"}),
    ("checkout", {"checkout_zone_observation", "checkout_engagement", "ordered_visit_progression"}),
])
def test_absent_regions_do_not_enable_unsupported_metrics(data, removed, disabled):
    data["regions"] = [region for region in data["regions"] if region["type"] != removed]
    if removed == "entrance":
        data.pop("entrance_boundaries")
    capabilities = calibrated(SceneConfiguration.from_mapping(data)).analytics_config()["capabilities"]
    assert {name for name, supported in capabilities.items() if not supported} == disabled


def test_multiple_entrances_and_checkouts_are_retained_without_single_region_claims(data):
    data["regions"].extend([
        {"id": "door-b", "type": "entrance", "polygon": rectangle(.75, .4, .9, .6)},
        {"id": "register-b", "type": "checkout", "polygon": rectangle(.75, .6, .8, .75)},
    ])
    data["entrance_boundaries"].append(dict(data["entrance_boundaries"][0], region_id="door-b",
                                            start=[.76, .5], end=[.89, .5]))
    scene = SceneConfiguration.from_mapping(data)
    assert len(scene.boundaries) == 2
    geometry = calibrated(scene)
    assert geometry.entrance is geometry.checkout_zone is None
    assert "register-b" in geometry.zones
    assert not geometry.analytics_config()["capabilities"]["checkout_engagement"]


def test_dimensions_camera_and_unknown_region_label(data):
    scene = SceneConfiguration.from_mapping(data)
    with pytest.raises(ValueError, match="dimensions"):
        scene.analytics_geometry("cam-a", 1280, 720)
    with pytest.raises(ValueError, match="camera identifier"):
        scene.analytics_geometry("other", 1920, 1080)
    data["regions"][-1]["type"] = "escalator"
    with pytest.raises(ValueError, match="region type"):
        SceneConfiguration.from_mapping(data)


@pytest.mark.parametrize("status", ["proposed", "reviewed"])
def test_unapproved_model_geometry_cannot_enable_analytics(data, status):
    data["provenance"]["kind"] = "model"
    data["review"] = {"status": status, **({"reviewer": "reviewer-a"} if status == "reviewed" else {})}
    scene = SceneConfiguration.from_mapping(data)
    assert scene.metadata()["review_status"] == status
    assert not any(calibrated(scene).analytics_config()["capabilities"].values())


def test_existing_manual_geometry_and_malformed_versioned_config(data):
    manual = parse_camera_settings({
        "entrance": {"start": [0, .5], "end": [1, .5], "inward": "positive"},
        "zones": {"browsing": rectangle(.1, .6, .4, .9)},
    })
    assert manual.analytics_config()["capabilities"]["entrance_crossings"]
    assert manual.analytics_config()["capabilities"]["zone_dwell"]
    data.pop("schema_version")
    with pytest.raises(ValueError, match="missing"):
        parse_camera_settings(data)
    with pytest.raises(ValueError, match="duplicate fields"):
        json.loads('{"schema_version":1,"schema_version":2}', object_pairs_hook=reject_duplicate_fields)


class FixtureProvider:
    def __init__(self, response):
        self.response = response

    def propose(self, request):
        assert request.frames[0].frame_index == 40
        return self.response


def test_offline_provider_and_invalid_responses(data, tmp_path):
    frame = tmp_path / "fixture.jpg"
    frame.write_bytes(b"offline fixture metadata only")
    request = SceneRequest("cam-a", 1920, 1080, (RepresentativeFrame(frame, 40, 1.4),))
    with pytest.raises(InvalidSceneProposal, match="proposals only"):
        propose_scene(FixtureProvider(data), request)
    with pytest.raises(InvalidSceneProposal, match="object"):
        propose_scene(FixtureProvider("invalid serialized output"), request)
    data["review"] = {"status": "proposed"}
    data["provenance"]["kind"] = "fixture"
    scene = propose_scene(FixtureProvider(data), request)
    assert scene.review_status == "proposed"
    assert not any(calibrated(scene).analytics_config()["capabilities"].values())
    data["source_dimensions"]["height"] = 720
    with pytest.raises(InvalidSceneProposal, match="dimensions"):
        propose_scene(FixtureProvider(data), request)


def test_provider_failure_does_not_leak_private_error(tmp_path):
    frame = tmp_path / "local.jpg"
    frame.touch()
    request = SceneRequest("cam-a", 1920, 1080, (RepresentativeFrame(frame, 0, 0),))

    class FailingProvider:
        def propose(self, request):
            raise OSError("private provider path")

    with pytest.raises(SceneProviderFailure, match="could not produce") as exc:
        propose_scene(FailingProvider(), request)
    assert "private provider path" not in str(exc.value)
