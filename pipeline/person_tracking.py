"""Keep detector outputs separate from ByteTrack's matched subset."""

from dataclasses import dataclass


@dataclass(frozen=True)
class FrameObservations:
    detections: tuple
    tracks: tuple

    @property
    def unmatched_detections(self):
        return len(self.detections) - len(self.tracks)


class PersonTracker:
    def __init__(self, model, *, confidence, iou, device):
        self.model = model
        self.confidence = confidence
        self.iou = iou
        self.device = device
        self.detections = None
        # On a fresh model Ultralytics adds its tracking callback on the first
        # track() call. Capture the raw boxes before that callback selects rows.
        self.model.add_callback("on_predict_postprocess_end", self._capture_detections)

    def _capture_detections(self, predictor):
        boxes = predictor.results[0].boxes
        if boxes.id is not None:
            raise RuntimeError("Detection capture ran after the tracking callback")
        self.detections = tuple(tuple(box.tolist()) for box in boxes.xyxy)

    def observe(self, frame):
        self.detections = None
        result, = self.model.track(
            frame, persist=True, tracker="bytetrack.yaml", classes=[0],
            conf=self.confidence, iou=self.iou, device=self.device, verbose=False,
        )
        if self.detections is None:
            raise RuntimeError("Raw detector outputs were not captured")
        boxes = result.boxes
        tracks = () if boxes.id is None else tuple(
            (int(tid), *box.tolist()) for tid, box in zip(boxes.id, boxes.xyxy, strict=True)
        )
        if len(tracks) > len(self.detections):
            raise RuntimeError("Tracking output is not a subset of the current detections")
        return FrameObservations(self.detections, tracks)
