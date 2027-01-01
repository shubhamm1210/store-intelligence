# Local processing guide

Use the repository root for the commands below. Keep original video and calibration frames local.

## Processing runs and media time

Each detector invocation starts a new run, including when reprocessing the same source. Pass `--camera-id` or set `CAMERA_ID` to supply a stable camera label. The fallback is the sanitized filename stem or device label. Use explicit labels for streams or cameras that share a filename. Local paths are reduced to sanitized basenames and stream URLs are recorded as `stream`. Stored failures report a processing stage and exception type.

```powershell
# From the repository root, process a small sample without writing an annotated MP4.
& .\.venv\Scripts\python.exe pipeline/detector.py --source "video/CAM 2.mp4" --camera-id "cam-2" --frame-step 3 --max-frames 100 --no-video
```

`--frame-step` samples every Nth source frame. `--max-frames` counts processed frames. Events retain their original zero-based frame index, video-relative `video_timestamp` in seconds, and UTC processing `timestamp`. Dwell and footage anomaly cooldowns use video time. The detector prefers increasing media timestamps and falls back to the original frame index divided by valid source FPS. If that fallback would move backwards after a valid media timestamp, it advances from the previous time at the source cadence. A run fails if its media clock cannot advance. Annotated output requires valid FPS.

A run belongs to one camera. Tracker IDs can repeat across runs and cameras. A confirmed inward crossing creates a visit ID. Observations outside a confirmed visit can have a null `visit_id`.

### Selecting an analytics run

- `GET /runs?limit=50&offset=0` lists runs newest-started first, including source properties, UTC start and finish, and `running`, `completed`, or `failed` status.
- `/metrics`, `/funnel`, `/zones/heatmap`, and `/anomalies` default to the most recently finished successful run. Add `?run_id=<id>` to select another completed run.
- Analytics responses include `run_id`, `camera_id`, `run_status`, and capability information. With no completed run, IDs and measurements are null and `run_status` is `"no_completed_run"`.
- An explicit unknown run returns HTTP 404 with `detail.run_status: "not_found"`. An explicit running or failed run returns HTTP 409 with its status and any recorded failure. A forced process termination can leave a run marked running. The default selection excludes it.
- Anomaly rows include run and media time fields. Anomaly summaries count across types within the selected run, while the returned event list respects the optional type filter and limit.
- The React dashboard calls `/dashboard`. The API selects a completed run once and pins all four panels to that run ID.

On first use of a pre-run database, initialization moves the original `events` and `zone_dwell` tables to `legacy_events` and `legacy_zone_dwell` inside the same SQLite file. They remain available for inspection with their original values. New analytics read the run-scoped tables. The migration does not assign identities to ambiguous history or import `events.jsonl`.

## Tests

The API creates the shared SQLite schema on startup, so a fresh deployment can return valid empty analytics instead of failing when the pipeline has not run yet. In local development, both services resolve the same default `pipeline/events.db` file. In Docker, set `EVENTS_DB=/data/events.db` for both services and mount the same volume.
The counter tests use fake bounding-box tracks and mock event/database side effects. The funnel tests run the actual SQL against temporary SQLite databases. Neither test suite needs CCTV footage or pretrained model weights.

```bash
python -m pip install -r api/requirements.txt
python -m pip install -r api/requirements-dev.txt -r pipeline/requirements-dev.txt
python -m pytest -q pipeline/tests api/tests
```

GitHub Actions runs these checks on pushes and pull requests.

## Camera configuration and measurement definitions

Supply `--camera-config path/to/camera.json` or set `CAMERA_CONFIG` to the matching camera geometry. Without manual calibration, tracking still runs and geometry-dependent analytics are unavailable. The old full-frame line and global zone rectangles are retired. The coordinates below illustrate the legacy manual format and must be calibrated for the actual camera.

```json
{
  "entrance": {"start": [0.35, 0.50], "end": [0.65, 0.50], "inward": "positive", "tolerance": 0.015},
  "store_region": [[0.1, 0.5], [0.9, 0.5], [0.9, 1], [0.1, 1]],
  "zones": {
    "browse": [[0.1, 0.6], [0.45, 0.6], [0.45, 0.9], [0.1, 0.9]],
    "checkout": [[0.55, 0.6], [0.9, 0.6], [0.9, 0.9], [0.55, 0.9]]
  },
  "browse_zones": ["browse"],
  "checkout_zone": "checkout",
  "stable_frames": 2,
  "max_gap_seconds": 0.75,
  "entrance_coverage": false,
  "initial_occupancy": null,
  "visit_coverage": false
}
```

Coordinates are normalized image points with the origin at the upper left. The positive side is defined by the cross product of the start-to-end gate vector and the start-to-footpoint vector. Reversing the gate order reverses that side. Use simple, non-overlapping zone polygons. When polygons overlap, the first configured zone takes precedence.

- **Crossings and visits.** A crossing requires stable observations on both sides and a sampled path through the finite segment. A person first observed inside can have a confirmed exit without a matching visit. Re-entry creates a new visit ID. Loss resets crossing evidence. A visit that resumes across a short gap is excluded from the continuously observed checkout cohort.
- **Occupancy.** Visible occupancy is the number of observed tracks in the store region on the final processed frame, with a separate sampled peak. Estimated store occupancy requires a known initial count and asserted coverage of all entrances and exits. Unexplained observations, coverage gaps, or an invalid balance can invalidate the estimate.
- **Zone dwell.** Zone transitions use footpoints and consecutive observations. Intervals end at the last justified inside sample. Complete intervals contribute to dwell averages and `dwell_samples`. Censored or incomplete intervals are counted separately.
- **Checkout engagement.** Assert `visit_coverage` only when one camera observes the entrance, browsing zones, and checkout. The denominator is visits with confirmed inward and outward crossings and continuous observation. The numerator requires browsing after entry and checkout after browsing and before exit, within the same visit. An empty or unsupported denominator yields an unavailable rate. No purchase or sales figures are inferred.

The API distinguishes supported measurements, unsupported metrics, insufficient observations, and incomplete runs. Earlier runs can lack the capability metadata needed for these measurements. The React dashboard shows the selected camera and run, renders unavailable measurements as N/A, and preserves measured zeroes.

### Versioned scene configuration

The detector accepts scene schema version 1 through the same `--camera-config` entry point. Pass a matching `--camera-id`. This example illustrates the format only. It is a proposal without verified geometry.

```json
{
  "schema_version": 1,
  "camera_id": "example-camera",
  "source_dimensions": {"width": 1920, "height": 1080},
  "provenance": {"kind": "manual", "provider": "local-review"},
  "review": {"status": "proposed"},
  "regions": [
    {"id": "sales-floor", "type": "store", "polygon": [[0, 0.5], [1, 0.5], [1, 1], [0, 1]]},
    {"id": "doorway", "type": "entrance", "polygon": [[0.3, 0.4], [0.7, 0.4], [0.7, 0.6], [0.3, 0.6]]},
    {"id": "fixture-area", "type": "unknown", "polygon": [[0.1, 0.6], [0.4, 0.6], [0.4, 0.9], [0.1, 0.9]],
     "confidence": null, "uncertainty": "Needs human inspection"}
  ],
  "entrance_boundaries": [
    {"region_id": "doorway", "start": [0.35, 0.5], "end": [0.65, 0.5], "inward": "positive",
     "inside_reference": [0.5, 0.7], "outside_reference": [0.5, 0.3]}
  ],
  "analytics": {"entrance_coverage": false, "visit_coverage": false}
}
```

- Regions may coexist on one camera. Types are `store`, `entrance`, `browsing`, `checkout`, `waiting`, `passage`, and `unknown`. Region IDs must be unique. Confidence in the range 0–1 and a short uncertainty note are optional. Unknown regions remain descriptive. Configured dwell regions use the listed order for overlapping polygons, as in the manual format.
- Each finite boundary references an entrance region and lies entirely within it. Its reference points must lie beyond the tolerance on opposite sides, and the inside reference must lie in a store polygon while the outside reference lies outside all store polygons. Polygons must have nonzero area and be simple. The configured dimensions must exactly match the decoded source.
- Provenance kinds are `manual`, `model`, and `fixture`. A `reviewed` or `approved` scene requires a reviewer label. Only `approved` enables geometry-dependent capabilities in the versioned format. `/runs` and analytics responses include the scene version, review status, provenance, and source dimensions. The compatible unversioned format remains manual and has no versioned review record.
- The existing counter supports one entrance and the analytics support one checkout region at a time. Additional regions and boundaries can be represented, with affected single-region capabilities unavailable when the configuration is ambiguous. Store-visible occupancy requires one store polygon. Coverage assertions remain operator-supplied.
- `SceneProvider.propose(SceneRequest)` accepts local representative frame paths and source metadata and returns a schema-versioned mapping. `propose_scene` validates the result and accepts only the `proposed` state. Provider execution failures and invalid responses raise distinct errors. Legacy manual input and versioned files load directly in the detector. No provider is wired to inference or an external service.

Structural validation can establish consistency between supplied polygons, boundaries, reference points, and source metadata. A human reviewer still needs to verify what the geometry represents in the footage and whether the camera covers the relevant activity.

### Calibrate the CAM 3 reference locally

The files under `camera-scenes/` record preliminary human observations for all five views. They contain no drawn geometry and are all `proposed`. CAM 3 is the entry/exit validation reference. Run this from the repository root with the existing Windows virtual environment:

```powershell
& .\.venv\Scripts\python.exe pipeline/calibrate_scene.py `
  --frame '.scene-inspection/phase-3a/cam-3-f02218.jpg' `
  --proposal 'camera-scenes/cam-3.json' `
  --output '.scene-inspection/phase-3b/cam-3-reviewed.json'
```

1. Inspect the frame and nearby footage locally. Use **New polygon**, click ordered vertices, enter an ID, select the type, and click **Save polygon**. For CAM 3, draw the verified `store` and `entrance` polygons before adding a gate. Select a saved polygon and click **Edit** to drag vertices. Right-click removes the last draft vertex. Escape cancels unsaved drawing.
2. Select the entrance, click **Draw/edit gate**, and mark **start**, **end**, **inside reference**, then **outside reference**. Set the inward side, then click **Save gate**. For a horizontal gate drawn left to right, positive points down. Reverse the start and end or choose the opposite side if needed. The reference points must be on opposite sides and the gate must lie within the entrance polygon.
3. Leave coverage flags off and initial occupancy blank unless verified. **Validate** checks the structure. **Preview** shows the exact schema v1 JSON. **Export** saves to a new file. After reviewing the footage, **Approve** records your reviewer label in the editor. Export again using a new filename to save that approval. Any saved geometry or coverage edit resets approval.
4. For a labeled short reference validation, pass the exported config and use an isolated database. Record manual crossing labels before evaluating accuracy. The two-clip comparison supports trying `--confidence 0.25` with the existing ByteTrack settings for this validation. The wider application default remains unchanged.

```powershell
$env:EVENTS_DB = Join-Path $env:TEMP ('store-intelligence-cam3-' + [guid]::NewGuid() + '.db')
$env:MODEL_NAME = 'C:\path\to\existing\yolov8n.pt'
& .\.venv\Scripts\python.exe pipeline/detector.py --source 'video/CAM 3.mp4' --camera-id cam-3 `
  --camera-config '.scene-inspection/phase-3b/cam-3-approved.json' --confidence 0.25 --max-frames 120 --no-video
```

Calibrate CAM 1 and CAM 2 independently for browsing. They may observe the same people. Run-local tracker IDs cannot establish identity across cameras, and camera counts cannot be summed into unique customer counts. CAM 4 remains inactive for customer analytics. The detector cannot reliably distinguish staff from customers. For CAM 5, enable checkout-zone activity only after confirming its region. Checkout activity does not establish a purchase, and store-wide conversion remains unavailable.

### Tracking observations and threshold comparison

Detector observations are captured after person filtering and before ByteTrack assigns IDs. Matched track observations are counted separately. New runs expose detected and tracked occupancy inside the configured store region, with separate peaks. Older snapshots preserve the legacy occupancy field and leave the two split measurements unavailable. Track disappearance and a media-time gap are recorded with different loss reasons.

The installed ByteTrack buffer is 30 tracker updates. At 29.97 fps it corresponds to about 1.0 second with `--frame-step 1` and about 2.0 seconds with `--frame-step 2`. The application independently discards continuity after its configured media-time gap, 0.75 seconds by default, even when ByteTrack still returns the same ID. Frame skipping does not shorten that gap. A track-span statistic measures elapsed time between its first and last observation and can include gaps.

To repeat the short comparison, set `MODEL_NAME` to an existing local weights file, `YOLO_DEVICE=cpu`, and `YOLO_AUTOINSTALL=false`. Use a new ignored output directory:

```powershell
& .\.venv\Scripts\python.exe pipeline/tracking_benchmark.py `
  --source 'video/CAM 2.mp4' --source 'video/CAM 3.mp4' --frames 120 `
  --output-dir '.scene-inspection/phase-3b/tracking-repeat'
```

The report includes unmatched detection counts and per-ID span and observed-frame counts. Annotated clips show detector candidates in gray and matched tracks in color. Processing FPS covers the full run, including model startup, decoding, tracking, event writes, drawing, and encoding. Counts and spans are diagnostic observations. They do not establish identity-switch accuracy or counting accuracy.

## Benchmark

A repeatable benchmark script is available:

```bash
# From the repository root; provide a representative video file.
python pipeline/benchmark.py --source "video/input.mp4" --max-frames 300 --warmup 10

# Optionally measure the running API endpoints as well.
python pipeline/benchmark.py --source "video/input.mp4" --max-frames 300 \\
  --api-base http://127.0.0.1:8000 --api-requests 20
```

The inference FPS measures YOLO + ByteTrack model time and excludes video decoding, event persistence, overlays, and video encoding. Run it on the target machine and record the hardware and input video alongside the result. Counting accuracy requires manually verified ground truth.
