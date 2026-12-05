"""Resolve a video-relative time for each processed original source frame."""

from math import isfinite


def valid_fps(value):
    return value if value is not None and isfinite(value) and value > 0 else None


class MediaClock:
    def __init__(self, fps):
        self.fps = valid_fps(fps)
        self.last_frame = -1
        self.last_time = None

    def timestamp(self, frame_no, position_ms):
        if frame_no <= self.last_frame:
            raise ValueError("Original source frame indices must increase")

        seconds = position_ms / 1000 if position_ms is not None else float("nan")
        if (not isfinite(seconds) or seconds < 0
                or (seconds == 0 and frame_no != 0)
                or (self.last_time is not None and seconds <= self.last_time)):
            if self.fps is None:
                raise ValueError("Source has no usable media timestamp or FPS")
            seconds = frame_no / self.fps
            if self.last_time is not None and seconds <= self.last_time:
                # Keep the cadence when valid PTS had already moved ahead of CFR time.
                seconds = self.last_time + (frame_no - self.last_frame) / self.fps

        if not isfinite(seconds) or (self.last_time is not None and seconds <= self.last_time):
            raise ValueError("Could not resolve an increasing media timestamp")
        self.last_frame = frame_no
        self.last_time = seconds
        return seconds
