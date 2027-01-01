"""Compare person detector thresholds on identical local video prefixes."""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from time import perf_counter

import cv2

import config
from detector import run
from store_db import connect


def benchmark(source, threshold, frames, directory):
    prefix = f"{source.stem.lower().replace(' ', '-')}-conf-{threshold:.2f}"
    output = directory / f"{prefix}.mp4"
    database = directory / f"{prefix}.db"
    counts = Counter()
    times = defaultdict(list)
    sampled_frames = []

    def observe(frame, timestamp, observations):
        sampled_frames.append(frame)
        counts["detections"] += len(observations.detections)
        counts["track_observations"] += len(observations.tracks)
        counts["unmatched_detections"] += observations.unmatched_detections
        for tid, *_ in observations.tracks:
            times[tid].append(timestamp)

    started = perf_counter()
    run_id = run(str(source), max_frames=frames, confidence=threshold, on_observation=observe,
                 event_db=database, output_video=output)
    elapsed = perf_counter() - started
    if sampled_frames != list(range(frames)):
        raise RuntimeError("Source did not provide the entire comparison segment")

    with connect(database) as conn:
        fps = conn.execute("SELECT source_fps FROM processing_runs WHERE run_id = ?", (run_id,)).fetchone()[0]
        events = dict(conn.execute("SELECT event_type, COUNT(*) FROM events GROUP BY event_type"))
    video = cv2.VideoCapture(str(output))
    try:
        if not video.isOpened() or int(video.get(cv2.CAP_PROP_FRAME_COUNT)) != frames:
            raise RuntimeError("Annotated comparison clip is incomplete")
    finally:
        video.release()

    durations = {tid: {"span_seconds": round(times[tid][-1] - times[tid][0], 4),
                       "observed_frames": len(times[tid])}
                 for tid in sorted(times)}
    spans = [row["span_seconds"] for row in durations.values()]
    result = {
        "source": source.name, "threshold": threshold, "run_id": run_id, "frames": frames,
        "source_fps": fps, "first_frame": sampled_frames[0], "last_frame": sampled_frames[-1],
        "seconds": round(elapsed, 3), "processing_fps": round(frames / elapsed, 2),
        "detections": counts["detections"], "track_observations": counts["track_observations"],
        "unmatched_detections": counts["unmatched_detections"], "tracker_ids": len(times),
        "losses": events.get("track_observation_lost", 0),
        "resumptions": events.get("track_observation_resumed", 0),
        "median_track_span_seconds": round(median(spans), 3) if spans else None,
        "track_durations": durations, "annotated_clip": output.name,
    }
    print("BENCHMARK", json.dumps({key: item for key, item in result.items() if key != "track_durations"}))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, action="append", required=True, help="One local video per flag")
    parser.add_argument("--frames", type=int, default=120)
    parser.add_argument("--output-dir", type=Path, required=True, help="A new, preferably ignored directory")
    args = parser.parse_args()
    model = Path(config.MODEL_NAME)
    if not model.is_file():
        parser.error("Set MODEL_NAME to an existing local weights file")
    if args.frames < 1 or not all(path.is_file() for path in args.source):
        parser.error("Provide local videos and a positive frame count")
    if len({path.stem.lower().replace(" ", "-") for path in args.source}) != len(args.source):
        parser.error("Comparison videos must have distinct filename stems")

    args.output_dir.mkdir(parents=True, exist_ok=False)
    results = [benchmark(source, threshold, args.frames, args.output_dir)
               for source in args.source for threshold in (0.10, 0.25, 0.40)]
    report = {
        "device": config.DEVICE, "weights_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
        "iou": config.IOU, "tracker": "bytetrack.yaml", "frame_step": 1, "results": results,
    }
    (args.output_dir / "benchmark.json").write_text(json.dumps(report, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
