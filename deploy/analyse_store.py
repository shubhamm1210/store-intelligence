"""Sample the exact muted web copies. Keep derived data next to those copies."""
import hashlib
import json
import os
import sys
from pathlib import Path

import cv2
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from person_tracking import PersonTracker


def analyse(video, weights):
    capture = cv2.VideoCapture(str(video))
    if not capture.isOpened() or capture.get(cv2.CAP_PROP_FPS) != 15:
        raise ValueError(f"Expected the 15 fps web copy of {video.name}")
    tracker = PersonTracker(YOLO(weights), confidence=0.25, iou=0.5, device="cpu")
    frames = []
    total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
    for index in range(total):
        if not capture.grab():
            raise ValueError(f"Missing frame {index}")
        if index % 3:
            continue
        ok, image = capture.retrieve()
        if not ok or image.shape[:2] != (540, 960):
            raise ValueError(f"Invalid image at {index}")
        result = tracker.observe(image)
        frames.append(dict(detections=len(result.detections),
                           tracks=[[tid, *map(round, box)] for tid, *box in result.tracks]))
    capture.release()
    data = dict(clip=video.stem, fps=5, size=[960, 540], frames=frames, duration=total/15,
                sha256=hashlib.sha256(video.read_bytes()).hexdigest(),
                weights=hashlib.sha256(weights.read_bytes()).hexdigest())
    video.with_suffix(".json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    print(video.name, len(frames), "samples", sum(f["detections"] for f in frames), "observations", flush=True)


if __name__ == "__main__":
    model = Path(os.environ["MODEL_NAME"])
    if not model.is_file():
        raise FileNotFoundError(model)
    for cam in range(1, 6):
        analyse(ROOT / ".scene-inspection/store-samples" / f"cam-{cam}.mp4", model)
