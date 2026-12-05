import os

CAMERA_ID = os.getenv("CAMERA_ID")
CAMERA_CONFIG = os.getenv("CAMERA_CONFIG")
VIDEO_SOURCE = os.getenv("VIDEO_SOURCE", "input.mp4")
OUTPUT_VIDEO = os.getenv("OUTPUT_VIDEO", "output.mp4")

MODEL_NAME = os.getenv("MODEL_NAME", "yolov8n.pt")
CONFIDENCE = float(os.getenv("YOLO_CONFIDENCE", "0.4"))
IOU = float(os.getenv("YOLO_IOU", "0.5"))
DEVICE = os.getenv("YOLO_DEVICE", "cpu")

CROWD_THRESHOLD = 8
DWELL_SECONDS = 30
QUEUE_THRESHOLD = 3
