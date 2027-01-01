"""Single-worker, in-memory inference for the Tracking lab."""
import asyncio
import base64
import io
import json
import os
from collections import deque
from time import monotonic

import cv2
import numpy as np
import supervision as sv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from PIL import Image
from starlette.concurrency import run_in_threadpool

ORIGIN = os.getenv("WEB_ORIGIN", "https://storeiq-retail-analytics.vercel.app")
MAX_BYTES = 5_000_000
FPS = 3
cv2.setNumThreads(1)
net = cv2.dnn.readNetFromONNX("people.onnx")
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=[ORIGIN], allow_methods=["POST", "GET"],
                   allow_headers=["Content-Type"])
busy = asyncio.Lock()
starts = deque()


def detect(image):
    width, height = image.size
    scale = 416 / max(width, height)
    w, h = round(width * scale), round(height * scale)
    x, y = (416 - w) // 2, (416 - h) // 2
    canvas = np.full((416, 416, 3), 114, dtype=np.uint8)
    canvas[y:y+h, x:x+w] = np.asarray(image.resize((w, h)))
    net.setInput(cv2.dnn.blobFromImage(canvas, 1 / 255))
    output = net.forward()[0].T
    people = output[(output[:, 4] >= .11) & (output[:, 4:].argmax(axis=1) == 0)]
    boxes = people[:, :4].copy()
    boxes[:, :2] -= boxes[:, 2:] / 2
    indices = cv2.dnn.NMSBoxes(boxes.tolist(), people[:, 4].tolist(), .10, .5)
    if not len(indices):
        return sv.Detections.empty()
    indices = np.asarray(indices).flatten()[:80]
    boxes = boxes[indices]
    boxes[:, 2:] += boxes[:, :2]
    boxes = np.clip((boxes - [x, y, x, y]) / scale, 0, [width, height, width, height])
    return sv.Detections(xyxy=boxes, confidence=people[indices, 4],
                         class_id=np.zeros(len(indices), dtype=int))


def analyse(body):
    tracker = sv.ByteTrack(frame_rate=FPS)
    frames = []
    size = None
    try:
        samples = json.loads(body)
        if not isinstance(samples, list) or not 1 <= len(samples) <= 36:
            raise ValueError()
        for encoded in samples:
            if not isinstance(encoded, str) or len(encoded) > 400_000:
                raise ValueError()
            with Image.open(io.BytesIO(base64.b64decode(encoded, validate=True)), formats=["JPEG"]) as image:
                if (image.mode != "RGB" or min(image.size) < 16 or max(image.size) > 640
                        or (size and image.size != size)):
                    raise ValueError()
                size = image.size
                image.load()
                raw = detect(image)
            matches = tracker.update_with_detections(raw)
            tracks = [[int(i), *box.round(1).tolist()]
                      for i, box in zip(matches.tracker_id, matches.xyxy)]
            frames.append({"detections": len(raw), "tracks": tracks})
    except (ValueError, TypeError, OSError, RecursionError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Invalid JPEG sample batch.") from exc
    return {"size": size, "fps": FPS, "frames": frames}


@app.get("/health")
def health():
    return {"status": "ok", "model": "YOLOv8n", "tracker": "ByteTrack"}


@app.post("/analyse")
async def process(request: Request, response: Response):
    if request.headers.get("origin") != ORIGIN:
        raise HTTPException(403)
    if request.headers.get("content-type") != "application/json":
        raise HTTPException(415)
    if int(request.headers.get("content-length", "0")) > MAX_BYTES:
        raise HTTPException(413)
    if busy.locked():
        raise HTTPException(429)
    async with busy:
        now = monotonic()
        while starts and starts[0] < now - 60:
            starts.popleft()
        if len(starts) >= 10:
            raise HTTPException(429)
        starts.append(now)
        body = bytearray()
        try:
            async with asyncio.timeout(25):
                async for chunk in request.stream():
                    if len(body) + len(chunk) > MAX_BYTES:
                        raise HTTPException(413)
                    body.extend(chunk)
        except TimeoutError:
            raise HTTPException(408)
        response.headers["Cache-Control"] = "no-store"
        return await run_in_threadpool(analyse, body)
