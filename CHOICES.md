# Engineering choices

## Why keep detection and tracking separate?

A new detection may take several frames to receive a track ID. Showing both counts lets a reviewer see what the tracker discarded. Dense scenes can still have many missed detections. Without manual labels these counts cannot establish accuracy.

## Why process clips offline?

The public player needs predictable seeking on a phone. Processing 120 frames once lets every visitor inspect the same result. The trade-off is a rebuild whenever the model, clip or threshold changes. The build compares the clip hash with its observation file.

## Why keep SQLite?

For local use the detector and API run on one machine. A single file makes it easy to isolate a test run. A deployment with multiple independent writers would need shared durable storage. The public simulation is disposable by design.

## Why use a directed entrance?

A track can vanish behind a display. Closing a visit whenever tracking stops would inflate exits. A finite segment and an inward reference give the counter a physical boundary. Missing observations can still make a visit uncertain.

## What does checkout mean?

The funnel asks whether a completed visit included browsing followed by checkout activity. To claim a purchase we would need independent transaction evidence.

## Why React?

The footage view synchronizes video playback, a timeline and overlay controls in the browser. The store charts load only when the visitor requests the report. FastAPI serves the same retail queries for the local dashboard and the public simulation.
