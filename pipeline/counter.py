from functools import partial
from zone_mapper import get_zone
from config import (
    COUNTING_LINE_Y_RATIO, ENTRY_DIRECTION, DWELL_SECONDS,
    CROWD_THRESHOLD, QUEUE_THRESHOLD,
)


class PersonCounter:
    def __init__(self, frame_h: int, frame_w: int, store):
        self.store = store
        self.line_y = int(frame_h * COUNTING_LINE_Y_RATIO)
        self.frame_h = frame_h
        self.frame_w = frame_w
        self.prev_cy: dict[int, float] = {}
        self.active: set[int] = set()
        self.exited: set[int] = set()
        self.total_entries = 0
        self.total_exits = 0
        self.zone_entry_time: dict[int, dict[str, float]] = {}
        self.current_zone: dict[int, str] = {}
        self._last_crowd_alert = float("-inf")
        self._last_queue_alert = float("-inf")

    def update(self, tracks: list, frame_no: int, video_timestamp: float):
        now = video_timestamp
        emit = partial(self.store.emit, frame_no=frame_no, video_timestamp=now)
        seen_ids = set()
        annotated = []
        cash_counter_count = 0

        for tid, x1, y1, x2, y2 in tracks:
            seen_ids.add(tid)
            center_x = (x1 + x2) / 2
            center_y = (y1 + y2) / 2
            foot_y = y2
            zone = get_zone(center_x, center_y, self.frame_w, self.frame_h)
            if zone == "cash_counter":
                cash_counter_count += 1

            previous_foot_y = self.prev_cy.get(tid)
            if previous_foot_y is not None:
                if ENTRY_DIRECTION == "top_to_bottom":
                    crossed_entry = previous_foot_y < self.line_y <= foot_y
                    crossed_exit = previous_foot_y > self.line_y >= foot_y
                else:
                    crossed_entry = previous_foot_y > self.line_y >= foot_y
                    crossed_exit = previous_foot_y < self.line_y <= foot_y

                if crossed_entry and tid in self.exited:
                    self.active.add(tid)
                    self.exited.discard(tid)
                    self.total_entries += 1
                    emit("person_entered", track_id=tid, zone=zone,
                         re_entry=True)
                elif crossed_entry and tid not in self.active:
                    self.active.add(tid)
                    self.total_entries += 1
                    emit("person_entered", track_id=tid, zone=zone)
                elif crossed_exit and tid in self.active:
                    self.active.discard(tid)
                    self.exited.add(tid)
                    self.total_exits += 1
                    emit("person_exited", track_id=tid, zone=zone)

            self.prev_cy[tid] = foot_y

            previous_zone = self.current_zone.get(tid)
            if previous_zone != zone:
                if previous_zone and tid in self.zone_entry_time:
                    entered_at = self.zone_entry_time[tid].pop(previous_zone, None)
                    if entered_at is not None:
                        dwell = now - entered_at
                        self.store.update_dwell(tid, previous_zone, entered_at, now)
                        emit("zone_exited", track_id=tid, zone=previous_zone,
                             dwell_seconds=round(dwell, 1))
                        if dwell >= DWELL_SECONDS:
                            emit("anomaly_loiter", track_id=tid, zone=previous_zone,
                                 dwell_seconds=round(dwell, 1))
                self.current_zone[tid] = zone
                self.zone_entry_time.setdefault(tid, {})[zone] = now
                self.store.update_dwell(tid, zone, now)
                emit("zone_entered", track_id=tid, zone=zone)

            annotated.append((tid, x1, y1, x2, y2, zone))

        vanished = set(self.prev_cy.keys()) - seen_ids
        for tid in vanished:
            if tid in self.active:
                self.active.discard(tid)
                self.exited.add(tid)
                self.total_exits += 1
                emit("person_exited", track_id=tid,
                     zone=self.current_zone.get(tid, "unknown"),
                     reason="track_lost")
            del self.prev_cy[tid]
            self.current_zone.pop(tid, None)
            self.zone_entry_time.pop(tid, None)

        if len(tracks) >= CROWD_THRESHOLD and now - self._last_crowd_alert > 10:
            emit("anomaly_crowd", count=len(tracks))
            self._last_crowd_alert = now
        if cash_counter_count >= QUEUE_THRESHOLD and now - self._last_queue_alert > 15:
            emit("anomaly_queue", count=cash_counter_count,
                 zone="cash_counter")
            self._last_queue_alert = now
        return annotated

    @property
    def currently_inside(self) -> int:
        return len(self.active)
