"""Manual geometry in normalized image coordinates."""

from dataclasses import dataclass, field
from math import hypot, isfinite

EPSILON = 1e-10


def point(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("A geometry point must contain two coordinates")
    x, y = value
    if not all(type(v) in (int, float) and 0 <= v <= 1 for v in (x, y)):
        raise ValueError("Geometry points must lie in the normalized image")
    return x, y


def cross(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def on_segment(a, b, p):
    return abs(cross(a, b, p)) <= EPSILON and all(
        min(start, end) - EPSILON <= value <= max(start, end) + EPSILON
        for start, end, value in zip(a, b, p)
    )


def edges(vertices):
    return zip(vertices, vertices[1:] + vertices[:1])


def segments_intersect(a, b, c, d):
    def opposite(first, second):
        return (first < -EPSILON and second > EPSILON) or (second < -EPSILON and first > EPSILON)

    return (
        (opposite(cross(a, b, c), cross(a, b, d)) and opposite(cross(c, d, a), cross(c, d, b)))
        or any((on_segment(a, b, c), on_segment(a, b, d), on_segment(c, d, a), on_segment(c, d, b)))
    )


def polygon(value):
    if not isinstance(value, (list, tuple)):
        raise ValueError("A polygon must be a list of points")
    vertices = tuple(map(point, value))
    size = len(vertices)
    if size < 3 or len(set(vertices)) != size:
        raise ValueError("A polygon needs at least three distinct vertices")
    polygon_edges = tuple(edges(vertices))
    for i, (a, b) in enumerate(polygon_edges):
        c = vertices[(i + 2) % size]
        if on_segment(a, b, c) or on_segment(b, c, a):
            raise ValueError("A polygon must not backtrack along an edge")
        for j in range(i + 2, size):
            if (i, j) != (0, size - 1) and segments_intersect(a, b, *polygon_edges[j]):
                raise ValueError("A polygon must not self-intersect")
    area = sum(x * ny - nx * y for (x, y), (nx, ny) in polygon_edges)
    if abs(area) <= EPSILON:
        raise ValueError("A polygon must have nonzero area")
    return vertices


def contains(vertices, p):
    inside = False
    x, y = p
    for (ax, ay), (bx, by) in edges(vertices):
        if on_segment((ax, ay), (bx, by), p):
            return True
        if (ay > y) != (by > y) and x < ax + (y - ay) * (bx - ax) / (by - ay):
            inside = not inside
    return inside


def contains_segment(vertices, a, b):
    """Check the whole segment, including chords that leave a concave polygon."""
    if not contains(vertices, a) or not contains(vertices, b):
        return False
    dx, dy = b[0] - a[0], b[1] - a[1]
    length_squared = dx * dx + dy * dy
    cuts = {0.0, 1.0}
    for c, d in edges(vertices):
        if not segments_intersect(a, b, c, d):
            continue
        ex, ey = d[0] - c[0], d[1] - c[1]
        denominator = dx * ey - dy * ex
        if abs(denominator) > EPSILON:
            offsets = [((c[0] - a[0]) * ey - (c[1] - a[1]) * ex) / denominator]
        else:
            offsets = [((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / length_squared for p in (c, d)]
        cuts.update(t for t in offsets if 0 < t < 1)
    ordered = sorted(cuts)
    return all(contains(vertices, (a[0] + dx * t, a[1] + dy * t))
               for t in ((left + right) / 2 for left, right in zip(ordered, ordered[1:])))


@dataclass(frozen=True)
class Entrance:
    start: tuple
    end: tuple
    inward: int
    tolerance: float

    @classmethod
    def from_mapping(cls, gate):
        start, end = point(gate.get("start")), point(gate.get("end"))
        inward = gate.get("inward")
        tolerance = gate.get("tolerance", 0.015)
        if (hypot(end[0] - start[0], end[1] - start[1]) <= EPSILON
                or inward not in ("positive", "negative")
                or type(tolerance) not in (int, float) or not 0 < tolerance < 1):
            raise ValueError("Invalid finite entrance or inward direction")
        return cls(start, end, 1 if inward == "positive" else -1, tolerance)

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
        entrance = Entrance.from_mapping(gate) if gate is not None else None

        zones = {name: polygon(vertices) for name, vertices in data.get("zones", {}).items()}
        browse_zones = tuple(data.get("browse_zones", []))
        checkout = data.get("checkout_zone")
        if checkout in browse_zones or any(name not in zones for name in browse_zones) or (checkout is not None and checkout not in zones):
            raise ValueError("Browse and checkout must reference distinct configured zones")

        stable_frames = data.get("stable_frames", 2)
        max_gap = data.get("max_gap_seconds", 0.75)
        initial = data.get("initial_occupancy")
        if (type(stable_frames) is not int or stable_frames < 2
                or type(max_gap) not in (int, float) or not isfinite(max_gap) or max_gap <= 0):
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
