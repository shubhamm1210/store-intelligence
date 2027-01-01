# Tracking a personal clip

The browser decodes the video, samples three frames per second and reduces the longest edge to 640 pixels. Only cloud mode sends images, after confirmation. The app keeps the images in memory for inference and writes no files or database rows. A request already sent may finish after cancellation.

The server runs YOLOv8n with OpenCV on CPU. Each batch gets a new Supervision ByteTrack instance. The player draws matched boxes on the original local video. At three samples per second, fast motion can break tracks. A detection may never match, and a person may receive multiple IDs. Neither count measures unique visitors or purchases.

## Deployment

Use [render.yaml](../render.yaml) for the Python build and single-worker start commands. The build verifies the Ultralytics weights before exporting a 416-pixel ONNX graph. Supervision is installed without its desktop OpenCV dependency because the runtime uses headless OpenCV. Deploy backend changes manually. Check GET /health before publishing the client.

Set VITE_ANALYSIS_API_URL to the Render HTTPS origin when running deploy/package.ps1 with -IncludeStoreVideos. Omit it for device-only builds. WEB_ORIGIN on Render must match the public frontend origin. The origin check limits browser access but does not authenticate clients.

POST /analyse accepts a JSON array of 1 to 36 base64 JPEGs with identical dimensions, up to 5 MB total. The server allows one job at a time and ten starts per minute across all users. A busy worker returns 429. The free service can sleep when idle. The browser offers local analysis independently.

To check a configured environment, run the following from cloud with people.onnx present and the runtime packages installed.

    python check.py ../frontend/public/samples/gallery.mp4

This runs locally. It checks rejected inputs, fresh tracking state and matched counts against the public gallery clip.
