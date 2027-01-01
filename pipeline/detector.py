#!/usr/bin/env python3
# detector.py — main pipeline entry point
#
# Usage:
#   python detector.py                          # uses config.py defaults
#   python detector.py --source input.mp4
#   python detector.py --source 0              # webcam
#   python detector.py --source input.mp4 --no-video  # skip writing output

import argparse
import json
from pathlib import Path
import cv2
import time
from contextlib import ExitStack
from itertools import count
from ultralytics import YOLO

import config
from event_store import RunStore
from media_clock import MediaClock
from person_tracking import PersonTracker
from counter import PersonCounter
from scene import SceneConfiguration, parse_camera_settings, reject_duplicate_fields


# ── Colour palette for track IDs ────────────────────────────────────────────
PALETTE = [
    (255, 56,  56 ), (255, 157, 151), (255, 112, 31 ), (255, 178, 29 ),
    (207, 210, 49 ), (72,  249, 10 ), (146, 204, 23 ), (61,  219, 134),
    (26,  147, 52 ), (0,   212, 187), (44,  153, 168), (0,   194, 255),
    (52,  69,  147), (100, 115, 255), (0,   24,  236), (132, 56,  255),
    (82,  0,   133), (203, 56,  255), (255, 149, 200), (255, 55,  199),
]

ZONE_COLOURS = {
    "entrance":     (0,   255, 0  ),
    "skin_care":    (255, 180, 0  ),
    "makeup":       (255, 0,   180),
    "foh":          (0,   200, 255),
    "cash_counter": (0,   0,   255),
    "bottom_shelf": (180, 0,   255),
    "floor":        (200, 200, 200),
}


def track_colour(tid: int):
    return PALETTE[tid % len(PALETTE)]


def draw_overlay(frame, tracks_annotated, counter, fps_actual, observations, confidence):
    h, w = frame.shape[:2]
    geometry = counter.geometry
    def pixel(point):
        return int(point[0] * w), int(point[1] * h)

    if geometry.entrance is not None:
        cv2.line(frame, pixel(geometry.entrance.start), pixel(geometry.entrance.end), (0, 255, 255), 2)
    for name, vertices in geometry.zones.items():
        color = ZONE_COLOURS.get(name, (200, 200, 200))
        for first, second in zip(vertices, vertices[1:] + vertices[:1]):
            cv2.line(frame, pixel(first), pixel(second), color, 1)

    # Thin gray outlines show detector candidates. Colors and IDs show tracks.
    for x1, y1, x2, y2 in observations.detections:
        cv2.rectangle(frame, (int(x1), int(y1)), (int(x2), int(y2)), (185, 185, 185), 1)
    for (tid, x1, y1, x2, y2, zone) in tracks_annotated:
        x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
        col = track_colour(tid)
        cv2.rectangle(frame, (x1, y1), (x2, y2), col, 2)
        label = f"#{tid} [{zone}]"
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
        cv2.rectangle(frame, (x1, y1 - th - 6), (x1 + tw + 4, y1), col, -1)
        cv2.putText(frame, label, (x1 + 2, y1 - 4),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)

    # HUD — stats panel
    stats = [
        f"Entries : {counter.total_entries if geometry.entrance else 'N/A'}",
        f"Exits   : {counter.total_exits if geometry.entrance else 'N/A'}",
        f"Detections: {len(observations.detections)} | Tracks: {len(observations.tracks)} | Confidence: {confidence:.2f}",
        f"Region detections: {counter.visible if counter.visible is not None else 'N/A'}",
        f"FPS     : {fps_actual:.1f}",
    ]
    panel_x, panel_y = 10, 10
    for i, line in enumerate(stats):
        y = panel_y + 22 * (i + 1)
        cv2.putText(frame, line, (panel_x, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
        cv2.putText(frame, line, (panel_x, y),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1)

    return frame


def run(source, write_video: bool = True, max_frames: int | None = None, *,
        camera_id: str | None = None, frame_step: int = 1, camera_config=None,
        confidence=None, on_observation=None, event_db=None, output_video=None):
    store = RunStore(source, camera_id, path=event_db)
    confidence = config.CONFIDENCE if confidence is None else confidence
    processed = 0
    stage = "configuration"
    try:
        if frame_step < 1 or (max_frames is not None and max_frames < 1):
            raise ValueError("Frame step and maximum frames must be positive")
        if not 0 < confidence <= 1:
            raise ValueError("Detector confidence must be greater than zero and at most one")
        data = json.loads(Path(camera_config).read_text(encoding="utf-8-sig"),
                          object_pairs_hook=reject_duplicate_fields) if camera_config else {}
        settings = parse_camera_settings(data)
        with ExitStack() as resources:
            stage = "opening video"
            cap = cv2.VideoCapture(source)
            resources.callback(cap.release)
            if not cap.isOpened():
                raise RuntimeError("Cannot open video source")

            clock = MediaClock(cap.get(cv2.CAP_PROP_FPS))
            counter = writer = tracker = None
            previous_processing_time = time.perf_counter()

            for frame_no in count():
                if max_frames is not None and processed >= max_frames:
                    break
                stage = "reading video"
                ok, frame = cap.read()
                if not ok:
                    if processed == 0:
                        raise RuntimeError("Video contains no readable frames")
                    break
                if frame_no % frame_step:
                    continue

                if counter is None:
                    height, width = frame.shape[:2]
                    store.set_source_properties(clock.fps, width, height)
                    stage = "validating camera configuration"
                    if isinstance(settings, SceneConfiguration):
                        geometry = settings.analytics_geometry(store.camera_id, width, height)
                        store.set_analytics_config(geometry, scene=settings.metadata())
                    else:
                        geometry = settings
                        store.set_analytics_config(geometry)
                    counter = PersonCounter(frame_h=height, frame_w=width, store=store, geometry=geometry)
                    if write_video:
                        stage = "opening annotated output"
                        if clock.fps is None:
                            raise ValueError("Annotated output requires a valid source FPS")
                        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
                        writer = cv2.VideoWriter(str(output_video or config.OUTPUT_VIDEO), fourcc, clock.fps / frame_step,
                                                 (width, height))
                        resources.callback(writer.release)
                        if not writer.isOpened():
                            raise RuntimeError("Cannot open annotated output")
                    stage = "loading model"
                    tracker = PersonTracker(YOLO(config.MODEL_NAME), confidence=confidence,
                                            iou=config.IOU, device=config.DEVICE)
                elif isinstance(settings, SceneConfiguration) and frame.shape[:2] != (height, width):
                    stage = "validating camera configuration"
                    raise ValueError("Decoded source dimensions changed during the run")

                stage = "resolving media timestamp"
                video_timestamp = clock.timestamp(frame_no, cap.get(cv2.CAP_PROP_POS_MSEC))
                stage = "tracking"
                observations = tracker.observe(frame)
                if on_observation is not None:
                    on_observation(frame_no, video_timestamp, observations)

                stage = "storing analytics"
                annotated = counter.update(observations.tracks, frame_no, video_timestamp,
                                           observed_boxes=observations.detections)
                now = time.perf_counter()
                if writer is not None:
                    stage = "writing annotated output"
                    fps_actual = 1.0 / max(now - previous_processing_time, 1e-6)
                    writer.write(draw_overlay(frame, annotated, counter, fps_actual, observations, confidence))
                previous_processing_time = now
                processed += 1

            stage = "finalizing analytics"
            counter.finish()
            stage = "closing video resources"
    except BaseException as exc:
        # Library exceptions may include absolute paths, URLs, or credentials.
        failure = f"{stage}: {type(exc).__name__}"
        store.finish(failure=failure, frames_processed=processed)
        if isinstance(exc, KeyboardInterrupt):
            raise
        raise RuntimeError(f"Run {store.run_id} failed ({failure})") from None
    store.finish(total_entries=counter.total_entries if geometry.entrance else None,
                 total_exits=counter.total_exits if geometry.entrance else None,
                 frames_processed=processed, detector_confidence=confidence, frame_step=frame_step)
    return store.run_id


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Store Intelligence detection pipeline")
    parser.add_argument("--source", default=config.VIDEO_SOURCE, help="Video file or camera index")
    parser.add_argument("--camera-config", default=config.CAMERA_CONFIG,
                        help="JSON file with manually calibrated camera geometry")
    parser.add_argument("--camera-id", default=config.CAMERA_ID, help="Stable camera label")
    parser.add_argument("--no-video", action="store_true", help="Skip writing output video")
    parser.add_argument("--max-frames", type=int, help="Maximum number of frames to process")
    parser.add_argument("--frame-step", type=int, default=1, help="Process every Nth source frame")
    parser.add_argument("--confidence", type=float, help="Person detection threshold before ByteTrack")
    args = parser.parse_args()

    src = int(args.source) if str(args.source).isdigit() else args.source
    run(src, write_video=not args.no_video, max_frames=args.max_frames,
        camera_id=args.camera_id, frame_step=args.frame_step, camera_config=args.camera_config,
        confidence=args.confidence)
