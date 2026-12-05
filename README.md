# Store Intelligence System

AI-powered retail analytics platform built for the **Purplle Tech Challenge 2026**.

The system processes retail CCTV footage and generates footfall, dwell-time, zone-traffic, conversion-funnel, and anomaly analytics. The current implementation processes a video source frame by frame; the analytics dashboard refreshes from the API.

## Features

### Computer vision pipeline
- YOLOv8 person detection
- ByteTrack multi-object tracking
- Configurable entry/exit counting line
- Zone mapping and dwell-time tracking
- Crowd, queue, and loitering anomaly events

### Analytics API
- Footfall and occupancy metrics
- Four-stage conversion funnel
- Zone traffic and dwell-time summaries
- Anomaly summaries and filtered event retrieval
- FastAPI OpenAPI/Swagger documentation

### React dashboard
- React + Vite single-page application
- Live KPI monitoring with API connection state
- Conversion-funnel and zone-activity visualizations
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
│   └── zone_mapper.py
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
| `/funnel` | Entry, browsing, billing, and conversion stages |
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
- Successful analytics responses retain their existing fields and add `run_id`, `camera_id`, and `run_status`. With no completed run, the API returns the existing empty response shape, null IDs, and `run_status: "no_completed_run"`. Zero values in that response describe the empty state.
- An explicit unknown run returns HTTP 404 with `detail.run_status: "not_found"`. An explicit running or failed run returns HTTP 409 with its status and any recorded failure. A forced process termination can leave a run marked running. The default selection excludes it.
- Anomaly rows include run and media time fields. Anomaly summaries count across types within the selected run, while the returned event list respects the optional type filter and limit.
- The React dashboard retries a mixed-run refresh with one explicit run ID so its panels stay on the same run.

On first use of a pre-run database, initialization moves the original `events` and `zone_dwell` tables to `legacy_events` and `legacy_zone_dwell` inside the same SQLite file. They remain available for inspection with their original values. New analytics read the run-scoped tables. The migration does not assign identities to ambiguous history or import `events.jsonl`.

## Tests

The API creates the shared SQLite schema on startup, so a fresh deployment can return valid empty analytics instead of failing when the pipeline has not run yet. In local development, both services resolve the same default `pipeline/events.db` file. In Docker, set `EVENTS_DB=/data/events.db` for both services and mount the same volume.\n
The counter tests use fake bounding-box tracks and mock event/database side effects. The funnel tests run the actual SQL against a temporary in-memory SQLite database. Neither test suite needs CCTV footage or pretrained model weights.

```bash
python -m pip install -r api/requirements.txt
python -m pip install -r api/requirements-dev.txt pipeline/requirements-dev.txt
python -m pytest -q pipeline/tests api/tests
```

GitHub Actions runs these checks on pushes and pull requests.

## Funnel semantics and validation status

The current funnel counts **distinct tracker IDs within the selected run** at each stage and caps later stages so they cannot exceed the preceding stage. Repeated visits under the same tracker ID still merge, and the existing formulas do not require an ordered, same-visit sequence.

A repeatable benchmark script is available:

```bash
# From the repository root; provide a representative video file.
python pipeline/benchmark.py --source "video/input.mp4" --max-frames 300 --warmup 10

# Optionally measure the running API endpoints as well.
python pipeline/benchmark.py --source "video/input.mp4" --max-frames 300 \\
  --api-base http://127.0.0.1:8000 --api-requests 20
```

The inference FPS measures YOLO + ByteTrack model time only; it excludes video decoding, event persistence, overlays, and video encoding. Run it on the target machine and record the hardware and input video alongside the result. POS transaction-alignment figures still require the corresponding POS export. No benchmark or conversion-accuracy number is assumed in this repository.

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
- Conversion is a behavioral proxy based on reaching the cash-counter zone and exiting; it is not a verified POS transaction.
- Counting-line position and zone boundaries must be tuned for a different camera angle.

See [DESIGN.md](DESIGN.md) and [CHOICES.md](CHOICES.md) for architectural decisions and trade-offs.

## Author

**Shubham Kumar** · [GitHub](https://github.com/shubhamm1210) · [LinkedIn](https://www.linkedin.com/in/shubhamkumar1210/)
