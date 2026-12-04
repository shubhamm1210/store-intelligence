import os
from pathlib import Path

VIDEO_SOURCE = os.getenv("VIDEO_SOURCE", "input.mp4")
OUTPUT_VIDEO = os.getenv("OUTPUT_VIDEO", "output.mp4")
EVENTS_DB = os.getenv("EVENTS_DB", str(Path(__file__).resolve().parent / "events.db"))

MODEL_NAME = os.getenv("MODEL_NAME", "yolov8n.pt")
CONFIDENCE = float(os.getenv("YOLO_CONFIDENCE", "0.4"))
IOU = float(os.getenv("YOLO_IOU", "0.5"))
DEVICE = os.getenv("YOLO_DEVICE", "cpu")

# Normalized line position and direction are configurable per camera view.
COUNTING_LINE_Y_RATIO = float(os.getenv("COUNTING_LINE_Y_RATIO", "0.55"))
ENTRY_DIRECTION = os.getenv("ENTRY_DIRECTION", "top_to_bottom").lower()
if not 0.0 < COUNTING_LINE_Y_RATIO < 1.0:
    raise ValueError("COUNTING_LINE_Y_RATIO must be between 0 and 1")
if ENTRY_DIRECTION not in {"top_to_bottom", "bottom_to_top"}:
    raise ValueError("ENTRY_DIRECTION must be 'top_to_bottom' or 'bottom_to_top'")

# Normalized (x1, y1, x2, y2) store zones.
ZONES = {
    "entrance": (0.0, 0.0, 0.15, 1.0),
    "skin_care": (0.0, 0.0, 0.55, 0.45),
    "makeup": (0.55, 0.0, 1.0, 0.45),
    "foh": (0.2, 0.35, 0.75, 0.65),
    "cash_counter": (0.75, 0.3, 1.0, 0.75),
    "bottom_shelf": (0.0, 0.65, 1.0, 1.0),
}

CROWD_THRESHOLD = 8
DWELL_SECONDS = 30
QUEUE_THRESHOLD = 3
