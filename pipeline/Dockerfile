FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    libgl1 libglib2.0-0 curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pipeline/requirements.txt ./

# This project runs on CPU (Intel Iris Xe laptop); install CPU-only PyTorch
# first so Ultralytics does not pull the much larger NVIDIA CUDA stack.
RUN pip install --no-cache-dir --timeout 120 --retries 5 \
    --index-url https://download.pytorch.org/whl/cpu \
    torch torchvision

RUN pip install --no-cache-dir --timeout 120 --retries 5 -r requirements.txt

COPY store_db.py ./
COPY pipeline/*.py ./pipeline/
WORKDIR /app/pipeline

# Keep model weights in the image rather than the Git repository.
RUN python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"

CMD ["python", "detector.py"]
