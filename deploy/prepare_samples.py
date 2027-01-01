"""Prepare only the two licensed public clips listed in frontend/public/samples/CREDITS.md."""
import hashlib
import json
import os
import sys
import subprocess
from pathlib import Path

import cv2
from ultralytics import YOLO

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipeline"))
from person_tracking import PersonTracker

FPS = 10
SIZE = (960, 540)


def prepare(slug, start, model):
    source = ROOT / ".scene-inspection/public-samples" / f"{slug}.webm"
    clip = ROOT / "frontend/public/samples" / f"{slug}.mp4"
    subprocess.run([
        os.getenv("FFMPEG", "ffmpeg"), "-nostdin", "-loglevel", "error", "-y",
        "-ss", str(start), "-i", str(source), "-t", "12", "-an", "-map_metadata", "-1",
        "-vf", "fps=10,scale=960:540", "-c:v", "libx264", "-threads", "4",
        "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(clip)
    ], check=True)
    tracker = PersonTracker(YOLO(model), confidence=0.25, iou=0.5, device="cpu")
    capture = cv2.VideoCapture(str(clip))
    frames = []
    while True:
        ok, frame = capture.read()
        if not ok:
            break
        if not frames:
            cv2.imwrite(str(clip.with_suffix(".jpg")), frame)
        result = tracker.observe(frame)
        frames.append({"detections": len(result.detections),
                       "tracks": [[tid, *map(round, box)] for tid, *box in result.tracks]})
    capture.release()
    if len(frames) != 12 * FPS:
        raise ValueError("Incomplete sample")
    data = dict(clip=slug, start=start, fps=FPS, size=SIZE, frames=frames,
                sha256=hashlib.sha256(clip.read_bytes()).hexdigest(),
                weights=hashlib.sha256(model.read_bytes()).hexdigest())
    (ROOT / "deploy/observations" / f"{slug}.json").write_text(json.dumps(data, separators=(",", ":")))
    print(slug, len(frames), max(len(f["tracks"]) for f in frames), clip.stat().st_size, flush=True)


if __name__ == "__main__":
    weights = Path(os.environ["MODEL_NAME"])
    if not weights.is_file():
        raise FileNotFoundError(weights)
    prepare("gallery", 6, weights)
    prepare("crossing", 39, weights)
