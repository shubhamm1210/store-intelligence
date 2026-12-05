# Store Intelligence System

AI-powered retail analytics platform built for the **Purplle Tech Challenge 2026**.

The system processes retail CCTV footage and reports observed crossings, zone dwell, checkout engagement, and anomalies. The React dashboard refreshes from the API.

## Features

### Computer vision pipeline
- YOLOv8 person detection
- ByteTrack multi-object tracking
- Configurable finite entrance boundary
- Zone mapping and dwell-time tracking
- Crowd, queue, and loitering anomaly events

### Analytics API
- Footfall and occupancy metrics
- Ordered visit progression and checkout engagement
- Zone traffic and dwell-time summaries
- Anomaly summaries and filtered event retrieval
- FastAPI OpenAPI/Swagger documentation

### React dashboard
- React + Vite single-page application
- Live KPI monitoring with API connection state
- Visit progression and zone-activity visualizations
- Anomaly summaries and recent event feed
- Responsive layout with keyboard focus and reduced-motion support

## Architecture

```text
CCTV video
    ↓
YOLOv8 person detection + ByteTrack tracking
    ↓
PersonCounter + zone mapping
    ↓
Structured events
    ↓
SQLite event store
    ↓
FastAPI analytics endpoints
    ↓
React + Vite dashboard
```

## Repository structure

```text
store-intelligence/
├── api/
│   ├── Dockerfile
│   ├── routes/
│   ├── database.py
│   └── main.py
├── dashboard/
│   ├── Dockerfile
│   └── app.py
├── pipeline/
│   ├── Dockerfile
│   ├── config.py
│   ├── counter.py
│   ├── detector.py
│   ├── event_store.py
│   └── geometry.py
├── .github/workflows/
├── CHOICES.md
├── DESIGN.md
└── docker-compose.yml
```

## API endpoints

| Endpoint | Purpose |
|---|---|
| `/health` | Service health check |
| `/metrics` | Store KPIs and analytics |
| `/funnel` | Eligible visits, browsing, and checkout engagement |
| `/zones/heatmap` | Zone traffic and dwell-time analysis |
| `/anomalies` | Crowd, queue, and loitering events |
| `/runs` | Processing runs and their status |
| `/docs` | Interactive Swagger documentation |

## Local setup

### 1. Clone the repository

```bash
git clone https://github.com/shubhamm1210/store-intelligence.git
cd store-intelligence
```

### 2. Create a virtual environment

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate
```

### 3. Install pipeline dependencies

```bash
pip install -r pipeline/requirements.txt
```

The detector loads the model specified by `MODEL_NAME` in `pipeline/config.py`. If the model file is not present, Ultralytics can download the named pretrained weight on first use when network access is available. For offline execution, provide the model file locally.

### 4. Run the video pipeline

```bash
cd pipeline
python detector.py --source "path/to/video.mp4" --max-frames 200
```

Use `--no-video` to skip writing the annotated output.

### 5. Run the API

In a separate terminal:

```bash
cd api
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000/docs` for interactive API documentation.

### 6. Run the React dashboard

In another terminal:

```bash
cd frontend
npm install
# Windows PowerShell
$env:VITE_API_URL="http://localhost:8000"
npm run dev
```

Open `http://localhost:5173`. The API allows this local origin by default. The frontend can also be built with `npm run build`.

## Docker Compose

The repository includes separate Docker build configurations for the pipeline, API, and React frontend. The pipeline and API use a shared named volume for SQLite.

Place your video at `video/input.mp4`, then run:

```bash
docker compose up --build -d api frontend
docker compose run --rm pipeline
```

The API is available at `http://localhost:8000/docs` and the React dashboard at `http://localhost:3000`.

## Processing runs and media time

Each detector invocation starts a new run, including when reprocessing the same source. Pass `--camera-id` or set `CAMERA_ID` to supply a stable camera label. The fallback is the sanitized filename stem or device label. Use explicit labels for streams or cameras that share a filename. Local paths are reduced to sanitized basenames and stream URLs are recorded as `stream`. Stored failures report a processing stage and exception type.

```powershell
# From the repository root, process a small sample without writing an annotated MP4.
& .\.venv\Scripts\python.exe pipeline/detector.py --source "video/CAM 2.mp4" --camera-id "cam-2" --frame-step 3 --max-frames 100 --no-video
```

`--frame-step` samples every Nth source frame. `--max-frames` counts processed frames. Events retain their original zero-based frame index, video-relative `video_timestamp` in seconds, and UTC processing `timestamp`. Dwell and footage anomaly cooldowns use video time. The detector prefers increasing media timestamps and falls back to the original frame index divided by valid source FPS. If that fallback would move backwards after a valid media timestamp, it advances from the previous time at the source cadence. A run fails if its media clock cannot advance. Annotated output requires valid FPS.

A run belongs to one camera, and tracker IDs can repeat across runs and cameras. `visit_id` is nullable and the current detector leaves it unset.

### Selecting an analytics run

- `GET /runs?limit=50&offset=0` lists runs newest-started first, including source properties, UTC start and finish, and `running`, `completed`, or `failed` status.
- `/metrics`, `/funnel`, `/zones/heatmap`, and `/anomalies` default to the most recently finished successful run. Add `?run_id=<id>` to select another completed run.
- Analytics responses include `run_id`, `camera_id`, `run_status`, and capability information. With no completed run, IDs and measurements are null and `run_status` is `"no_completed_run"`.
- An explicit unknown run returns HTTP 404 with `detail.run_status: "not_found"`. An explicit running or failed run returns HTTP 409 with its status and any recorded failure. A forced process termination can leave a run marked running. The default selection excludes it.
- Anomaly rows include run and media time fields. Anomaly summaries count across types within the selected run, while the returned event list respects the optional type filter and limit.
- The React dashboard retries a mixed-run refresh with one explicit run ID so its panels stay on the same run.

On first use of a pre-run database, initialization moves the original `events` and `zone_dwell` tables to `legacy_events` and `legacy_zone_dwell` inside the same SQLite file. They remain available for inspection with their original values. New analytics read the run-scoped tables. The migration does not assign identities to ambiguous history or import `events.jsonl`.

## Tests

The API creates the shared SQLite schema on startup, so a fresh deployment can return valid empty analytics instead of failing when the pipeline has not run yet. In local development, both services resolve the same default `pipeline/events.db` file. In Docker, set `EVENTS_DB=/data/events.db` for both services and mount the same volume.\n
The counter tests use fake bounding-box tracks and mock event/database side effects. The funnel tests run the actual SQL against temporary SQLite databases. Neither test suite needs CCTV footage or pretrained model weights.

```bash
python -m pip install -r api/requirements.txt
python -m pip install -r api/requirements-dev.txt pipeline/requirements-dev.txt
python -m pytest -q pipeline/tests api/tests
```

GitHub Actions runs these checks on pushes and pull requests.

## Camera configuration and measurement definitions

Supply `--camera-config path/to/camera.json` or set `CAMERA_CONFIG` to the matching camera geometry. Without manual calibration, tracking still runs and geometry-dependent analytics are unavailable. The old full-frame line and global zone rectangles are retired. The coordinates below illustrate the compatible Phase 2 manual format and must be calibrated for the actual camera.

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

The API distinguishes supported measurements, unsupported metrics, insufficient observations, and incomplete runs. Phase 1 runs lack the capability metadata needed for these measurements. The React dashboard shows the selected camera and run, renders unavailable measurements as N/A, and preserves measured zeroes.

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
- `SceneProvider.propose(SceneRequest)` accepts local representative frame paths and source metadata and returns a schema-versioned mapping. `propose_scene` validates the result and accepts only the `proposed` state. Provider execution failures and invalid responses raise distinct errors. Legacy manual input and versioned files load directly in the detector. No provider is wired to inference or an external service in this phase.

Structural validation can establish consistency between supplied polygons, boundaries, reference points, and source metadata. A human reviewer still needs to verify what the geometry represents in the footage and whether the camera covers the relevant activity.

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

## Screenshots

### Detection pipeline
![Detection pipeline](https://github.com/user-attachments/assets/fb2171b3-6a2b-4fa9-9879-3f33807bdbab)

### Dashboard
![Dashboard](https://github.com/user-attachments/assets/29b9e538-b6e8-40d7-88e8-c0cd540eb1f1)

### Swagger API documentation
![Swagger API documentation](https://github.com/user-attachments/assets/b8f5b806-483d-410d-9dda-16ae32ffe715)

## Scope and limitations

- The current configuration targets a single fixed camera view.
- Staff are not classified separately.
- Checkout engagement measures observable visit behavior.
- Different camera angles require independent calibration and coverage assumptions.

See [DESIGN.md](DESIGN.md) and [CHOICES.md](CHOICES.md) for architectural decisions and trade-offs.

## Author

**Shubham Kumar** · [GitHub](https://github.com/shubhamm1210) · [LinkedIn](https://www.linkedin.com/in/shubhamkumar1210/)
