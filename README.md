# Store Intelligence

[**Open the live site**](https://storeiq-retail-analytics.vercel.app/) · [Tracking Lab](https://storeiq-retail-analytics.vercel.app/#footage/cam-3) · [Try your own video](https://storeiq-retail-analytics.vercel.app/#footage/local) · [API docs](https://storeiq-retail-analytics.vercel.app/api/docs)

A person walking past a glass storefront can appear on camera for several seconds without entering the shop. I built Store Intelligence to explore a deceptively simple question. **When should a camera observation count as a store visit?**

The pipeline uses YOLOv8n to detect people and ByteTrack to follow them across frames. FastAPI reads the resulting events from SQLite. A React dashboard lets you inspect individual tracks and see how the counting rules affect a report.

## A quick tour

1. **[Watch the entrance](https://storeiq-retail-analytics.vercel.app/#footage/cam-3).** Scrub the timeline or select a track ID to jump to its first observation. Switch to CAM 2 to compare a busier view.
2. **[Analyse a clip](https://storeiq-retail-analytics.vercel.app/#footage/local).** By default, EfficientDet Lite0 counts visible people in your browser for up to 30 seconds. Choose **Cloud tracking** for YOLOv8n detections and ByteTrack trails. With your confirmation, the browser sends up to 36 JPEG frames from the first 12 seconds to [FastAPI on Render](https://storeiq-vision.onrender.com/health). Both modes export CSV. [How the tracker works](cloud/README.md)
3. **[Explore a store report](https://storeiq-retail-analytics.vercel.app/#store).** Switch between morning and afternoon to see how zone dwell and checkout engagement are calculated. These visits are simulated. The five camera recordings in Tracking Lab use real, precomputed detections.

## What changed when I tuned the detector

I ran three confidence thresholds on the same first 120 frames of each of two cameras. On the consultation floor, raising the threshold from 0.10 to 0.25 removed 192 detections while the number of matched observations stayed at 565. Raising it again to 0.40 lost 69 matched observations.

| Detector threshold | CAM 2 detections | CAM 2 matched | CAM 3 detections | CAM 3 matched |
| ---: | ---: | ---: | ---: | ---: |
| 0.10 | 787 | 565 | 286 | 190 |
| 0.25 | 595 | 565 | 208 | 190 |
| 0.40 | 503 | 496 | 85 | 80 |

I chose 0.25 for the [hosted tracking runs](deploy/analyse_store.py). A person can appear in many frames. These [benchmark counts](frontend/src/benchmark.json) measure detector and tracker behaviour. Measuring accuracy would require hand-labelled footage.

## How visits are counted

- **Entry and exit** require crossing a finite, calibrated boundary in the appropriate direction. Losing a track behind a display does not create an exit.
- **Dwell time** uses video timestamps. Only intervals with an observed start and end contribute to the average.
- **Run isolation** keeps reused tracker IDs separate across cameras and processing runs. A tracker ID cannot establish identity across cameras.
- **Checkout engagement** describes an observed visit sequence. Confirming a purchase would require transaction data.

The five camera configurations are proposals. Measurements that need approved geometry stay unavailable until a reviewer confirms it. The store recordings are hosted separately and excluded from Git.

## Run the demo locally

The checkout includes two [licensed example clips](frontend/public/samples/CREDITS.md) with precomputed tracks and a temporary SQLite simulation. You can run this version without downloading model weights or configuring Vercel.

Use Python 3.11 and Node.js 20 or later. Run these commands from the repository root in Windows PowerShell.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r api/requirements.txt
npm --prefix frontend ci
$stage = & .\deploy\package.ps1
.\.venv\Scripts\python.exe deploy/preview.py $stage
```

Open [the local demo](http://127.0.0.1:8000/) or [its API reference](http://127.0.0.1:8000/api/docs). For a camera of your own, follow the [processing guide](pipeline/README.md) and [dashboard setup](frontend/README.md).

## Tests

```powershell
.\.venv\Scripts\python.exe -m pip install -r api/requirements-dev.txt -r pipeline/requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q pipeline/tests api/tests
node --test frontend/tests/analysis.test.js
npm --prefix frontend run build
```

[CI runs](https://github.com/shubhamm1210/store-intelligence/actions/workflows/store-intelligence-ci.yml) · [Architecture](DESIGN.md) · [Engineering decisions](CHOICES.md) · [Deployment](deploy/README.md)

Built by [Shubham Kumar](https://github.com/shubhamm1210) for the Purplle Tech Challenge 2026.
