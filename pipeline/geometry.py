"""Manual geometry in normalized image coordinates."""

from dataclasses import dataclass, field
from math import hypot, isfinite


def point(value):
    x, y = value
    if not all(isinstance(v, (int, float)) and 0 <= v <= 1 for v in (x, y)):
        raise ValueError("Geometry points must lie in the normalized image")
    return x, y


def polygon(value):
    vertices = tuple(map(point, value))
    area = sum(x * ny - nx * y for (x, y), (nx, ny) in zip(vertices, vertices[1:] + vertices[:1]))
    if len(vertices) < 3 or len(set(vertices)) != len(vertices) or not area:
        raise ValueError("A polygon needs at least three distinct vertices and nonzero area")
    return vertices


def contains(vertices, p):
    inside = False
    x, y = p
    for (ax, ay), (bx, by) in zip(vertices, vertices[1:] + vertices[:1]):
        cross = (bx - ax) * (y - ay) - (by - ay) * (x - ax)
        if abs(cross) < 1e-10 and min(ax, bx) <= x <= max(ax, bx) and min(ay, by) <= y <= max(ay, by):
            return True
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            inside = not inside
    return inside


@dataclass(frozen=True)
class Entrance:
    start: tuple
    end: tuple
    inward: int
    tolerance: float

    def distance(self, p):
        dx, dy = self.end[0] - self.start[0], self.end[1] - self.start[1]
        return self.inward * (dx * (p[1] - self.start[1]) - dy * (p[0] - self.start[0])) / hypot(dx, dy)

    def intersects(self, first, second):
        d1, d2 = self.distance(first), self.distance(second)
        fraction = d1 / (d1 - d2)
        crossing = tuple(a + fraction * (b - a) for a, b in zip(first, second))
        dx, dy = self.end[0] - self.start[0], self.end[1] - self.start[1]
        along = ((crossing[0] - self.start[0]) * dx + (crossing[1] - self.start[1]) * dy) / (dx * dx + dy * dy)
        return 0 <= along <= 1


@dataclass(frozen=True)
class CameraGeometry:
    entrance: Entrance | None = None
    store_region: tuple = ()
    zones: dict = field(default_factory=dict)
    browse_zones: tuple = ()
    checkout_zone: str | None = None
    visit_coverage: bool = False
    entrance_coverage: bool = False
    initial_occupancy: int | None = None
    stable_frames: int = 2
    max_gap_seconds: float = 0.75

    @classmethod
    def from_mapping(cls, data):
        gate = data.get("entrance")
        entrance = None
        if gate is not None:
            start, end = point(gate["start"]), point(gate["end"])
            direction = {"positive": 1, "negative": -1}.get(gate["inward"])
            tolerance = gate.get("tolerance", 0.015)
            if start == end or direction is None or not 0 < tolerance < 1:
                raise ValueError("Invalid finite entrance or inward direction")
            entrance = Entrance(start, end, direction, tolerance)

        zones = {name: polygon(vertices) for name, vertices in data.get("zones", {}).items()}
        browse_zones = tuple(data.get("browse_zones", []))
        checkout = data.get("checkout_zone")
        if checkout in browse_zones or any(name not in zones for name in browse_zones) or (checkout is not None and checkout not in zones):
            raise ValueError("Browse and checkout must reference distinct configured zones")

        stable_frames = data.get("stable_frames", 2)
        max_gap = data.get("max_gap_seconds", 0.75)
        initial = data.get("initial_occupancy")
        if type(stable_frames) is not int or stable_frames < 2 or not isfinite(max_gap) or max_gap <= 0:
            raise ValueError("Stable observations must be at least two and the maximum gap positive")
        if initial is not None and (type(initial) is not int or initial < 0):
            raise ValueError("Initial occupancy must be a nonnegative integer")
        for flag in ("visit_coverage", "entrance_coverage"):
            if flag in data and type(data[flag]) is not bool:
                raise ValueError(f"{flag} must be a boolean")

        return cls(entrance, polygon(data["store_region"]) if "store_region" in data else (),
                   zones, browse_zones, checkout, data.get("visit_coverage", False),
                   data.get("entrance_coverage", False), initial, stable_frames, max_gap)

    def analytics_config(self):
        progression = bool(self.entrance and self.browse_zones and self.checkout_zone and self.visit_coverage)
        return {
            "capabilities": {
                "entrance_crossings": self.entrance is not None,
                "zone_dwell": bool(self.zones),
                "checkout_zone_observation": self.checkout_zone is not None,
                "visible_occupancy": bool(self.store_region),
                "store_occupancy": bool(self.entrance and self.entrance_coverage and self.initial_occupancy is not None),
                "checkout_engagement": progression,
                "ordered_visit_progression": progression,
            },
            "zones": list(self.zones),
            "browse_zones": self.browse_zones,
            "checkout_zone": self.checkout_zone,
            "initial_occupancy": self.initial_occupancy,
        }

    def zone_at(self, p):
        return next((name for name, vertices in self.zones.items() if contains(vertices, p)), None)
