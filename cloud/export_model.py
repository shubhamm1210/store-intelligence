"""Build the small CPU inference graph once, outside the running web process."""
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen
import sys

EXPECTED = "f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36"
URL = "https://github.com/ultralytics/assets/releases/download/v8.4.0/yolov8n.pt"
weights = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("yolov8n.pt")
if not weights.exists():
    with urlopen(URL, timeout=60) as response:
        weights.write_bytes(response.read())
if sha256(weights.read_bytes()).hexdigest() != EXPECTED:
    raise ValueError("Unexpected model checksum")

from ultralytics import YOLO
import torch

torch.set_num_threads(1)
model = YOLO(weights).model.eval().fuse()
model.model[-1].export = True
model.model[-1].format = "onnx"
example = torch.zeros(1, 3, 416, 416)
with torch.no_grad():
    model(example)
    torch.onnx.export(model, example, "people.onnx", opset_version=17, dynamo=False)
