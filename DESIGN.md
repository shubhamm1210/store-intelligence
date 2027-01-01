# How a frame becomes a measurement

## Local processing

The detector reads a frame and its media timestamp. YOLOv8n returns person boxes. ByteTrack associates a subset with track IDs. The counter uses those matched tracks to evaluate the scene geometry.

Each run belongs to a camera. A track ID has meaning inside its run only. The event store records media timestamps, visit IDs and intervals in SQLite. Its constraints prevent appending observations after a run closes.

The API selects the latest completed run unless the caller supplies a run ID. The dashboard pins all four panels to that selection. A missing measurement carries an availability reason. A measured zero remains zero.

| Component | Entry point |
| --- | --- |
| Detection and tracking | [detector](pipeline/detector.py), [tracker](pipeline/person_tracking.py) |
| Scene review | [validator](pipeline/scene.py), [calibration tool](pipeline/calibrate_scene.py) |
| Visit logic | [counter](pipeline/counter.py) |
| Persistence | [schema](store_db.py), [writer](pipeline/event_store.py) |
| HTTP queries | [FastAPI](api/main.py), [routes](api/routes) |
| Browser | [React](frontend/src/App.jsx) |

## Public deployment

Vercel serves the React build and static videos. The camera library and tracking lab share five muted web copies, which are included only when requested at packaging time. CAM 2 and CAM 3 also have a short confidence benchmark. The player maps playback time to precomputed observations stored with the selected camera. A separate build without store footage uses FastAPI to serve the two licensed examples.

Personal video files stay in the browser as temporary object URLs. The local analyser samples the decoded images twice a second, then releases the object URL when the visitor removes the file or leaves the tool. Pixel change can reflect lighting and camera movement. A missing detector leaves person counts unavailable.

The store simulation uses a separate temporary database per function instance. A cold start reconstructs the same two scenarios. No private event store, camera credentials or raw CCTV recordings are deployed.

The old Streamlit folders are historical implementations. Neither participates in the React build.

## Boundaries

A public clip with camera motion is useful for studying detection failures. Counting entrances requires an approved fixed view and a directed gate. Overlapping cameras cannot be combined into unique visits. Staff classification, purchase verification and cross-camera identity are outside the current system.
