from dataclasses import dataclass
from math import isfinite
from uuid import uuid4

from config import CROWD_THRESHOLD, DWELL_SECONDS, QUEUE_THRESHOLD
from geometry import CameraGeometry, contains


@dataclass
class ZoneInterval:
    name: str
    started: float
    last_inside: float
    observed_start: bool
    visit_id: str | None


@dataclass
class Track:
    last_frame: int
    last_time: float
    visit_id: str | None = None
    missing: bool = False
    side_before_gap: int = 0
    side: int = 0
    side_candidate: int = 0
    side_samples: int = 0
    sign_point: tuple | None = None
    gate_crossed: bool = False
    inside: bool = False
    zone_initialized: bool = False
    zone_candidate: str | None = None
    zone_samples: int = 0
    zone_start: tuple | None = None
    zone: ZoneInterval | None = None


class PersonCounter:
    def __init__(self, frame_h, frame_w, store, geometry=None):
        self.frame_h = frame_h
        self.frame_w = frame_w
        self.store = store
        self.geometry = geometry or CameraGeometry()
        self.tracks = {}
        self.total_entries = self.total_exits = 0
        self.visible = self.peak_visible = None
        self.tracked_visible = self.peak_tracked_visible = None
        self.last_frame = self.last_time = None
        self.store_count = self.geometry.initial_occupancy
        self.peak_store = self.store_count
        self.store_valid = self.geometry.analytics_config()["capabilities"]["store_occupancy"]
        self._last_crowd_alert = self._last_queue_alert = float("-inf")

    def emit(self, event, frame, time, **fields):
        self.store.emit(event, frame_no=frame, video_timestamp=time, **fields)

    def end_visit(self, track_id, track, outcome, frame, time):
        if track.visit_id is not None:
            self.emit(outcome, frame, time, track_id=track_id, visit_id=track.visit_id)
            track.visit_id = None

    def _crossing(self, tid, track, point, frame, time):
        gate = self.geometry.entrance
        if gate is None:
            return
        distance = gate.distance(point)
        if distance:
            if track.sign_point is not None and distance * gate.distance(track.sign_point) < 0:
                track.gate_crossed = gate.intersects(track.sign_point, point)
            track.sign_point = point

        side = 1 if distance > gate.tolerance else -1 if distance < -gate.tolerance else 0
        if side == 0:
            track.side_candidate = track.side_samples = 0
            return
        if track.side == side:
            track.gate_crossed = False
            track.side_candidate = track.side_samples = 0
            return
        if track.side_candidate != side:
            track.side_candidate, track.side_samples = side, 0
        track.side_samples += 1
        if track.side_samples < self.geometry.stable_frames:
            return

        previous, track.side = track.side, side
        track.side_candidate = track.side_samples = 0
        crossed, track.gate_crossed = track.gate_crossed, False
        if previous == 0:
            if track.side_before_gap and side != track.side_before_gap:
                self.store_valid = False
                self.end_visit(tid, track, "visit_uncertain", frame, time)
            track.side_before_gap = 0
            return
        if not crossed:
            self.store_valid = False
            if track.visit_id is not None and side < 0:
                self.end_visit(tid, track, "visit_uncertain", frame, time)
            return

        if side > 0:
            if track.visit_id is not None:
                self.store_valid = False
                return
            track.visit_id = uuid4().hex
            self.total_entries += 1
            self.emit("person_entered", frame, time, track_id=tid, visit_id=track.visit_id)
        else:
            self.total_exits += 1
            self.emit("person_exited", frame, time, track_id=tid, visit_id=track.visit_id)
            track.visit_id = None
        if self.store_count is not None:
            self.store_count += side

    def _close_zone(self, tid, track, reason):
        interval = track.zone
        if interval is None:
            return
        if reason == "transition":
            outcome = "complete" if interval.observed_start else "left_censored"
        elif reason == "clip_end":
            outcome = "right_censored" if interval.observed_start else "both_censored"
        else:
            outcome = "incomplete"
        self.store.update_dwell(tid, interval.name, interval.started, interval.last_inside,
                                outcome=outcome, end_reason=reason)
        track.zone = None
        return interval, outcome

    def _observe_zone(self, tid, track, name, frame, time):
        zone = track.zone
        if track.zone_initialized and name == (zone.name if zone else None):
            if zone is not None:
                zone.last_inside = time
            track.zone_samples = 0
            return
        if track.zone_samples == 0 or name != track.zone_candidate:
            track.zone_candidate, track.zone_samples = name, 0
            track.zone_start = (frame, time, track.visit_id)
        track.zone_samples += 1
        if track.zone_samples < self.geometry.stable_frames:
            return

        ended = self._close_zone(tid, track, "transition")
        if ended is not None:
            interval, outcome = ended
            dwell = interval.last_inside - interval.started
            self.emit("zone_exited", frame, time, track_id=tid, visit_id=interval.visit_id,
                      zone=interval.name, dwell_seconds=dwell, outcome=outcome)
            if outcome == "complete" and dwell >= DWELL_SECONDS:
                self.emit("anomaly_loiter", frame, time, track_id=tid, visit_id=interval.visit_id,
                          zone=interval.name, dwell_seconds=dwell)

        if name is not None:
            start_frame, start_time, visit = track.zone_start
            observed_start = track.zone_initialized
            track.zone = ZoneInterval(name, start_time, time, observed_start, visit)
            self.store.update_dwell(tid, name, start_time, start_observed=observed_start)
            self.emit("zone_entered" if observed_start else "zone_observed", start_frame, start_time,
                      track_id=tid, visit_id=visit, zone=name)
        track.zone_initialized = True
        track.zone_samples = 0

    def _observation_lost(self, tid, track, frame, time, reason):
        if track.missing:
            return
        track.missing = True
        track.side_before_gap = track.side or track.side_before_gap
        track.side = track.side_candidate = track.side_samples = 0
        track.sign_point = None
        track.gate_crossed = False
        if track.inside or track.visit_id is not None or track.side_before_gap > 0:
            self.store_valid = False
        self._close_zone(tid, track, "observation_gap")
        track.zone_initialized = False
        track.zone_samples = 0
        self.emit("track_observation_lost", frame, time, track_id=tid, visit_id=track.visit_id,
                  reason=reason, last_seen_frame=track.last_frame, last_seen_video_timestamp=track.last_time)

    def _footpoint(self, box):
        x1, _, x2, y2 = box
        return (x1 + x2) / (2 * self.frame_w), y2 / self.frame_h

    def update(self, tracks, frame_no, video_timestamp, *, observed_boxes=None):
        time = video_timestamp
        if (not isfinite(time) or time < 0 or
                (self.last_time is not None and (time <= self.last_time or frame_no <= self.last_frame))):
            raise ValueError("Tracking samples must advance in original frame and media time")
        seen = {tid: (x1, y1, x2, y2) for tid, x1, y1, x2, y2 in tracks}
        gap = self.geometry.max_gap_seconds
        if self.last_time is not None and time - self.last_time > gap:
            self.store_valid = False
        for tid, track in list(self.tracks.items()):
            expired = time - track.last_time > gap
            if expired or tid not in seen:
                reason = "media_gap" if tid in seen else "not_observed"
                self._observation_lost(tid, track, frame_no, time, reason)
            if expired:
                self.end_visit(tid, track, "visit_uncertain", track.last_frame, track.last_time)
                del self.tracks[tid]

        annotated = []
        region = self.geometry.store_region
        for tid, (x1, y1, x2, y2) in seen.items():
            point = self._footpoint((x1, y1, x2, y2))
            inside = bool(region and contains(region, point))
            gate = self.geometry.entrance
            track = self.tracks.get(tid)
            if track is None:
                track = self.tracks[tid] = Track(frame_no, time)
                if self.last_time is not None and (inside or (gate and gate.distance(point) > gate.tolerance)):
                    self.store_valid = False
            elif track.missing:
                if gate and track.side_before_gap and gate.distance(point) * track.side_before_gap < -gate.tolerance:
                    self.store_valid = False
                self.emit("track_observation_resumed", frame_no, time, track_id=tid, visit_id=track.visit_id)
                track.missing = False
            track.last_frame, track.last_time, track.inside = frame_no, time, inside

            self._crossing(tid, track, point, frame_no, time)
            zone = self.geometry.zone_at(point)
            if self.geometry.zones:
                self._observe_zone(tid, track, zone, frame_no, time)
            annotated.append((tid, x1, y1, x2, y2, zone or "unmapped"))

        observations = [self._footpoint(box) for box in (seen.values() if observed_boxes is None else observed_boxes)]
        inside_count = sum(contains(region, point) for point in observations) if region else 0
        checkout = self.geometry.checkout_zone
        queue_count = sum(self.geometry.zone_at(point) == checkout for point in observations) if checkout else 0
        if region:
            self.visible = inside_count
            self.peak_visible = max(self.peak_visible or 0, inside_count)
            self.tracked_visible = sum(self.tracks[tid].inside for tid in seen)
            self.peak_tracked_visible = max(self.peak_tracked_visible or 0, self.tracked_visible)
            if self.last_time is None and self.store_count is not None and inside_count > self.store_count:
                self.store_valid = False
        if self.store_count is not None:
            self.peak_store = max(self.peak_store, self.store_count)
            if self.store_count < 0:
                self.store_valid = False
        if inside_count >= CROWD_THRESHOLD and time - self._last_crowd_alert > 10:
            self.emit("anomaly_crowd", frame_no, time, count=inside_count)
            self._last_crowd_alert = time
        if queue_count >= QUEUE_THRESHOLD and time - self._last_queue_alert > 15:
            self.emit("anomaly_queue", frame_no, time, count=queue_count, zone=self.geometry.checkout_zone)
            self._last_queue_alert = time

        self.last_frame, self.last_time = frame_no, time
        return annotated

    def finish(self):
        if self.last_time is None:
            return
        for tid, track in self.tracks.items():
            self._close_zone(tid, track, "clip_end")
            self.end_visit(tid, track, "visit_uncertain" if track.missing else "visit_incomplete",
                           track.last_frame, track.last_time)
        if self.visible is not None and self.store_count is not None and self.visible > self.store_count:
            self.store_valid = False
        self.emit("occupancy_summary", self.last_frame, self.last_time, visible=self.visible,
                  peak_visible=self.peak_visible, tracked_visible=self.tracked_visible,
                  peak_tracked_visible=self.peak_tracked_visible,
                  estimated=self.store_count if self.store_valid else None,
                  peak_estimated=self.peak_store if self.store_valid else None)
