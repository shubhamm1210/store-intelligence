# Public site

The public service has a camera library, a tracking lab with two licensed video excerpts and a separate store simulation. The tracking lab fetches precomputed observations for the active clip. YOLO runs offline.

## Store video library

The default package omits the store recordings. To reproduce the hosted library with permission to publish CAM 1–5, set FFMPEG to a native FFmpeg executable and run `.\deploy\prepare-store.ps1` from the root. It creates full-length 960 × 540 silent copies and poster frames under the ignored `.scene-inspection/store-samples` directory. The copies retain visible faces. The script reuses existing files. Review them before deployment.

With the pipeline dependencies installed, set MODEL_NAME to a local YOLOv8n weight file and run `python deploy/analyse_store.py`. This writes a JSON file alongside each web copy with detections and track coordinates at 5 Hz. Each file identifies its MP4 by SHA-256.

Use `$stage = & .\deploy\package.ps1 -IncludeStoreVideos` in place of the first line below. Only the five named MP4s, posters and matching JSON files are copied from this directory.

The store package includes the pinned MediaPipe Tasks Vision runtime and Google's EfficientDet Lite0 int8 model. The build script checks the model hash. Only visitors who select their own video need to load the detector. The model runs locally at a confidence threshold of 0.40 and a maximum of 50 detections per sample. The detector, model and WebAssembly binaries are served from the site's own origin.

## Rebuild the public samples

Download the originals linked in the [credits](../frontend/public/samples/CREDITS.md) to `.scene-inspection/public-samples/gallery.webm` and `.scene-inspection/public-samples/crossing.webm` respectively. Install the pipeline dependencies. Set MODEL_NAME to the local YOLOv8n weights and FFMPEG to the FFmpeg executable, or use FFmpeg from PATH.

Run `python deploy/prepare_samples.py` to replace the distributed excerpts, posters and JSON. Encoding and model versions can affect results. The packaging script verifies each clip against its recorded SHA-256 before building.

## Update the hosted demo

From Windows PowerShell in the repository root with frontend dependencies installed and Vercel signed in, package only the approved web files. Never deploy the repository root.

```powershell
$stage = & .\deploy\package.ps1
Push-Location $stage
try {
    npx.cmd --yes vercel@69.11.1 link --yes --project storeiq-retail-analytics --scope shubham-kumars-projects-edee0935
    if ($LASTEXITCODE) { throw "Project link failed" }
    npx.cmd --yes vercel@69.11.1 deploy --prod --yes
} finally { Pop-Location }
```

Vercel serves versioned React assets and routes /api requests to FastAPI. Each instance recreates its own disposable SQLite demo database. The dashboard batches the four panels into one request for a single completed run. Simulation and public clip responses opt into shared caching. The public deployment has no persistent writes or camera ingestion. A private live installation needs authenticated access and durable data storage shared with its processing workers.
