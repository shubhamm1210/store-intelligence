export function summarise(sample) {
  const { frames, fps } = sample;
  const tracks = new Map();
  let detected = 0, matched = 0, peak = -1, peakIndex = 0, occupied = 0;
  frames.forEach((frame, i) => {
    if (frame.detections != null) {
      detected += frame.detections;
      if (frame.detections > peak) {
        peak = frame.detections;
        peakIndex = i;
      }
      if (frame.detections > 0) occupied++;
    }
    for (const [id] of frame.tracks ?? []) {
      if (!tracks.has(id)) tracks.set(id, { id, start: i, count: 0, gaps: 0, last: i });
      const row = tracks.get(id);
      if (i > row.last + 1) row.gaps++;
      row.count++;
      row.last = i;
      matched++;
    }
  });
  return {
    peak: peak < 0 ? null : peak, peakIndex, detected, matched,
    average: peak < 0 ? null : detected && detected / frames.length < 0.1
      ? (detected / frames.length).toPrecision(2) : (detected / frames.length).toFixed(1),
    presence: peak < 0 ? null : Math.round(100 * occupied / frames.length),
    matchRate: !sample.local && detected ? Math.round(100 * matched / detected) : null,
    tracks: [...tracks.values()].sort((a,b) => b.count - a.count),
    duration: sample.duration ?? frames.length / fps
  };
}

export function toCSV(sample) {
  const header = sample.local ? "seconds,detections,changed_pixels_pct,brightness_pct" :
    "seconds,detections,matched,unmatched,track_ids";
  return [header, ...sample.frames.map((f,i) => {
    const time = (i / sample.fps).toFixed(2);
    return (sample.local ? [time, f.detections, f.motion, f.brightness] :
      [time, f.detections, f.tracks.length, f.detections - f.tracks.length,
        f.tracks.map(t => t[0]).join(" ")]).join(",");
  })].join("\r\n");
}

export function frameIndex(t, sample) {
  return Math.max(0, Math.min(sample.frames.length-1, Math.floor(t * sample.fps + 0.0001)));
}

export function imageStats(rgba, previous) {
  const gray = new Uint8Array(rgba.length / 4);
  let total = 0, changed = 0;
  for (let i = 0; i < gray.length; i++) {
    gray[i] = (rgba[i*4]*77 + rgba[i*4+1]*150 + rgba[i*4+2]*29) >> 8;
    total += gray[i];
    if (previous && Math.abs(gray[i] - previous[i]) > 24) changed++;
  }
  return { gray, brightness: Math.round(100*total/(gray.length*255)),
    motion: previous ? +(100*changed/gray.length).toFixed(1) : null };
}
