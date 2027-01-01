"""Validate versioned scene configurations and compile the supported analytics geometry."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace

from geometry import CameraGeometry, Entrance, contains, contains_segment, point, polygon

REGION_TYPES = frozenset({"store", "entrance", "browsing", "checkout", "waiting", "passage", "unknown"})
DWELL_TYPES = frozenset({"browsing", "checkout", "waiting", "passage"})
ANALYTICS_OPTIONS = frozenset({"stable_frames", "max_gap_seconds", "initial_occupancy",
                              "visit_coverage", "entrance_coverage"})
SCENE_FIELDS = frozenset({"schema_version", "camera_id", "source_dimensions", "regions",
                          "provenance", "review", "entrance_boundaries", "analytics"})


def object_fields(value, required, optional=(), *, name):
    if not isinstance(value, Mapping):
        raise ValueError(f"{name} must be an object")
    if not set(required) <= value.keys() or value.keys() - set(required) - set(optional):
        raise ValueError(f"{name} has missing or unexpected fields")
    return value


def label(value, name):
    if not isinstance(value, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 ._-]{0,127}", value):
        raise ValueError(f"Invalid {name}")
    return value


def choice(value, choices, name):
    if not isinstance(value, str) or value not in choices:
        raise ValueError(f"Invalid {name}")
    return value


def dimensions(width, height):
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError("Source dimensions must be positive integer pixels")
    return width, height


def reject_duplicate_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Camera configuration contains duplicate fields")
    return result


def parse_camera_settings(value):
    """Recognize a versioned scene or preserve the Phase 2 manual format."""
    if not isinstance(value, Mapping):
        raise ValueError("Camera configuration must be an object")
    if SCENE_FIELDS.intersection(value):
        return SceneConfiguration.from_mapping(value)
    return CameraGeometry.from_mapping(value)


@dataclass(frozen=True)
class Region:
    region_id: str
    kind: str
    polygon: tuple
    confidence: float | None
    uncertainty: str | None

    @classmethod
    def from_mapping(cls, value):
        data = object_fields(value, ("id", "type", "polygon"), ("confidence", "uncertainty"), name="region")
        confidence = data.get("confidence")
        if confidence is not None and (type(confidence) not in (int, float) or not 0 <= confidence <= 1):
            raise ValueError("Region confidence must be between zero and one")
        uncertainty = data.get("uncertainty")
        if uncertainty is not None and (
            not isinstance(uncertainty, str) or not uncertainty.strip() or len(uncertainty) > 200
        ):
            raise ValueError("Region uncertainty must be a short explanation")
        return cls(label(data["id"], "region identifier"), choice(data["type"], REGION_TYPES, "region type"),
                   polygon(data["polygon"]), confidence, uncertainty)


@dataclass(frozen=True)
class DirectionalBoundary:
    region_id: str
    entrance: Entrance
    inside_reference: tuple
    outside_reference: tuple

    @classmethod
    def from_mapping(cls, value, regions, stores):
        data = object_fields(value, ("region_id", "start", "end", "inward", "inside_reference", "outside_reference"),
                             ("tolerance",), name="entrance boundary")
        region_id = label(data["region_id"], "entrance region identifier")
        region = regions.get(region_id)
        if region is None or region.kind != "entrance":
            raise ValueError("Boundary must reference a configured entrance region")
        gate = Entrance.from_mapping(data)
        if not contains_segment(region.polygon, gate.start, gate.end):
            raise ValueError("The entire boundary must lie within its entrance region")
        inside, outside = point(data["inside_reference"]), point(data["outside_reference"])
        if gate.distance(inside) <= gate.tolerance or gate.distance(outside) >= -gate.tolerance:
            raise ValueError("Inward direction disagrees with the inside and outside reference points")
        if not any(contains(store.polygon, inside) for store in stores) or any(
            contains(store.polygon, outside) for store in stores
        ):
            raise ValueError("Reference points must be inside and outside the configured store region")
        return cls(region_id, gate, inside, outside)


@dataclass(frozen=True)
class SceneConfiguration:
    camera_id: str
    source_dimensions: tuple
    regions: tuple[Region, ...]
    boundaries: tuple[DirectionalBoundary, ...]
    source_kind: str
    provider: str
    review_status: str
    reviewer: str | None
    notes: str | None
    _calibrated_geometry: CameraGeometry

    @classmethod
    def from_mapping(cls, value):
        data = object_fields(
            value, ("schema_version", "camera_id", "source_dimensions", "regions", "provenance", "review"),
            ("entrance_boundaries", "analytics", "notes"), name="scene",
        )
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("Unsupported scene schema version")

        size = object_fields(data["source_dimensions"], ("width", "height"), name="source dimensions")
        camera_id = label(data["camera_id"], "camera identifier")
        source_dimensions = dimensions(size["width"], size["height"])
        provenance = object_fields(data["provenance"], ("kind", "provider"), name="provenance")
        source_kind = choice(provenance["kind"], ("manual", "model", "fixture"), "provenance kind")
        provider = label(provenance["provider"], "provider")
        review = object_fields(data["review"], ("status",), ("reviewer",), name="review")
        status = choice(review["status"], ("proposed", "reviewed", "approved"), "review status")
        reviewer = review.get("reviewer")
        if status != "proposed":
            reviewer = label(reviewer, "reviewer")
        elif reviewer is not None:
            raise ValueError("A proposed scene must not claim a reviewer")
        notes = data.get("notes")
        if notes is not None and (not isinstance(notes, str) or not notes.strip() or len(notes) > 800):
            raise ValueError("Scene notes must be a short description")

        region_values, boundary_values = data["regions"], data.get("entrance_boundaries", [])
        if not isinstance(region_values, list) or not isinstance(boundary_values, list):
            raise ValueError("Scene regions and entrance boundaries must be lists")
        regions = tuple(Region.from_mapping(item) for item in region_values)
        by_id = {region.region_id: region for region in regions}
        if len(by_id) != len(regions):
            raise ValueError("Duplicate region identifier")
        stores = tuple(region for region in regions if region.kind == "store")
        boundaries = tuple(DirectionalBoundary.from_mapping(item, by_id, stores) for item in boundary_values)
        if len({boundary.region_id for boundary in boundaries}) != len(boundaries):
            raise ValueError("At most one boundary is supported per entrance region")

        options = object_fields(data.get("analytics", {}), (), ANALYTICS_OPTIONS, name="analytics")
        geometry = CameraGeometry.from_mapping(options)
        # The current counter and checkout metrics each support only one such region.
        entrance_count = sum(region.kind == "entrance" for region in regions)
        checkout = [region.region_id for region in regions if region.kind == "checkout"]
        geometry = replace(
            geometry,
            entrance=boundaries[0].entrance if len(boundaries) == entrance_count == 1 else None,
            store_region=stores[0].polygon if len(stores) == 1 else (),
            zones={region.region_id: region.polygon for region in regions if region.kind in DWELL_TYPES},
            browse_zones=tuple(region.region_id for region in regions if region.kind == "browsing"),
            checkout_zone=checkout[0] if len(checkout) == 1 else None,
            entrance_coverage=geometry.entrance_coverage and len(stores) == 1,
            visit_coverage=geometry.visit_coverage and len(stores) == 1,
        )
        return cls(camera_id, source_dimensions, regions, boundaries, source_kind, provider,
                   status, reviewer, notes, geometry)

    def check_source(self, camera_id, width, height):
        if camera_id != self.camera_id:
            raise ValueError("Scene camera identifier does not match the requested camera")
        if dimensions(width, height) != self.source_dimensions:
            raise ValueError("Scene dimensions do not match the decoded source")

    def analytics_geometry(self, camera_id, width, height):
        self.check_source(camera_id, width, height)
        # Confidence and structural validity cannot substitute for human calibration.
        return self._calibrated_geometry if self.review_status == "approved" else CameraGeometry()

    def metadata(self):
        return {"schema_version": 1, "review_status": self.review_status,
                "provenance": {"kind": self.source_kind, "provider": self.provider},
                "source_dimensions": dict(zip(("width", "height"), self.source_dimensions))}
