import { imageStats } from "./analysis.js";

function wait(video, event, signal) {
  return new Promise((resolve, reject) => {
    const timeout = setTimeout(fail, 15000);
    function cleanup() {
      clearTimeout(timeout);
      video.removeEventListener(event, done);
      video.removeEventListener("error", fail);
      signal.removeEventListener("abort", fail);
    }
    function done() { cleanup(); resolve(); }
    function fail() {
      cleanup();
      reject(new Error("Could not decode this video. Try an H.264 MP4 or WebM file."));
    }
    video.addEventListener(event, done);
    video.addEventListener("error", fail);
    signal.addEventListener("abort", fail);
  });
}

async function openDetector() {
  const modulePath = "/vision/vision_bundle.mjs";
  const { FilesetResolver, ObjectDetector } = await import(/* @vite-ignore */ modulePath);
  const wasm = await FilesetResolver.forVisionTasks("/vision", false);
  return ObjectDetector.createFromOptions(wasm, {
    baseOptions: { modelAssetPath: "/vision/people.tflite", delegate: "CPU" },
    runningMode: "IMAGE", categoryAllowlist: ["person"], scoreThreshold: 0.4, maxResults: 50
  });
}

export async function analyseLocal(url, signal, update) {
  const video = document.createElement("video");
  video.muted = true;
  video.playsInline = true;
  video.preload = "auto";
  let detector;
  try {
    const ready = wait(video, "loadeddata", signal);
    video.src = url;
    await ready;
    if (!Number.isFinite(video.duration) || !video.duration || !video.videoWidth)
      throw new Error("This file has no readable duration. Please use a saved MP4.");
    const duration = Math.min(30, video.duration);
    const fps = 2;
    const total = Math.ceil(duration * fps);
    const canvas = document.createElement("canvas");
    const scale = Math.min(1, 640 / Math.max(video.videoWidth, video.videoHeight));
    canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
    canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    const frames = [];
    let previous;
    update(0, "Loading the on-device detector…");
    try { detector = await openDetector(); } catch { detector = null; }
    for (let i = 0; i < total; i++) {
      signal.throwIfAborted();
      if (i) {
        const moved = wait(video, "seeked", signal);
        video.currentTime = i / fps;
        await moved;
      }
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const { gray, motion, brightness } = imageStats(pixels.data, previous);
      previous = gray;
      let boxes = [];
      if (detector) {
        try {
          boxes = detector.detect(canvas).detections.map(({boundingBox: b}) =>
            [b.originX, b.originY, b.originX + b.width, b.originY + b.height]);
        } catch {
          detector.close();
          detector = null;
        }
      }
      frames.push({ boxes, detections: detector ? boxes.length : null, motion, brightness });
      update(Math.round(100*(i+1)/total), "Analysing sample " + (i+1) + " of " + total);
    }
    if (!detector) frames.forEach(f => { f.boxes = []; f.detections = null; });
    return { local: true, frames, fps, size: [canvas.width,canvas.height], duration,
      limited: video.duration > duration, hasPeopleModel: !!detector };
  } finally {
    detector?.close();
    video.removeAttribute("src");
    video.load();
  }
}
