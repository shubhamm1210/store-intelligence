import base64
import json
import sys

import cv2
from fastapi.testclient import TestClient
from app import app, ORIGIN


def check(path):
    capture = cv2.VideoCapture(path)
    frames = []
    for i in range(36):
        capture.set(cv2.CAP_PROP_POS_MSEC, i * 1000 / 3)
        ok, frame = capture.read()
        if not ok:
            break
        frame = cv2.resize(frame, (640, 360))
        frames.append(base64.b64encode(cv2.imencode(".jpg", frame,
                      [cv2.IMWRITE_JPEG_QUALITY, 80])[1]).decode())
    capture.release()
    assert len(frames) == 36
    client = TestClient(app, headers={"Origin": ORIGIN})
    assert client.post("/analyse", json=["invalid"]).status_code == 422
    assert client.post("/analyse", json=frames + frames).status_code == 422
    assert client.post("/analyse", json=[], headers={"Origin": "https://example.com"}).status_code == 403
    results = [client.post("/analyse", json=frames).json() for _ in range(2)]
    assert results[0] == results[1]
    rows = results[0]["frames"]
    assert len(rows) == 36 and all(len(r["tracks"]) <= r["detections"] for r in rows)
    print(len(rows), sum(r["detections"] for r in rows), sum(len(r["tracks"]) for r in rows))
    assert any(r["tracks"] for r in rows)
    return json.dumps(frames)


if __name__ == "__main__":
    check(sys.argv[1])
