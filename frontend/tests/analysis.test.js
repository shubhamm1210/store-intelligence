import assert from "node:assert/strict";
import test from "node:test";
import {frameIndex, imageStats, summarise, toCSV} from "../src/analysis.js";

const sample = {fps:5, frames:[
  {detections:1,tracks:[[17,1,2,3,4]]},
  {detections:0,tracks:[]},
  {detections:3,tracks:[[17,1,2,3,4],[9,2,3,4,5]]}
]};

test("seeking respects media time, including at the end", () => {
  assert.deepEqual([-1,0,0.19,0.2,0.4,0.6].map(t=>frameIndex(t,sample)), [0,0,0,1,2,2]);
});

test("count repeated observations separately from the number of track IDs", () => {
  const result = summarise(sample);
  assert.equal(result.detected,4);
  assert.equal(result.matched,3);
  assert.equal(result.tracks.length,2);
  assert.equal(result.tracks[0].gaps,1);
  assert.equal(result.matchRate,75);
  assert.equal(result.presence,67);
  assert.equal(result.peakIndex,2);
  assert.equal(result.average,"1.3");
});

test("CSV records actual sample times, missed matches and active IDs", () => {
  assert.equal(toCSV(sample).split("\r\n").at(-1),"0.40,3,2,1,17 9");
});

test("zero observations and an unavailable detector are distinct", () => {
  const empty = summarise({fps:5,frames:[{detections:0,tracks:[]}]});
  assert.equal(empty.matchRate,null);
  assert.equal(empty.average,"0.0");
  assert.equal(empty.peak,0);
  const fallback = {local:true,fps:2,frames:[{detections:null,brightness:12,motion:null}]};
  assert.equal(summarise(fallback).peak,null);
  assert.equal(summarise(fallback).presence,null);
  assert.equal(toCSV(fallback).split("\r\n")[1],"0.00,,,12");
});

test("infrequent detections remain visible in a quiet camera average", () => {
  const frames = Array.from({length:730}, (_,i)=>({detections:i<28?1:0,tracks:[]}));
  assert.equal(summarise({fps:5,frames}).average, "0.038");
});

test("the first frame has no motion baseline and pixel changes use a threshold", () => {
  const first = imageStats([0,0,0,255,255,255,255,255]);
  assert.equal(first.motion,null);
  assert.equal(first.brightness,50);
  const next = imageStats([24,24,24,255,220,220,220,255],first.gray);
  assert.equal(next.motion,50);
});

import {trackFrames} from "../src/localAnalysis.js";

test("cloud request sends only sampled frames and omits credentials", async t => {
  const data = {fps:3, size:[640,360], frames:[{detections:2, tracks:[[1,0,0,1,1]]}]};
  const post = t.mock.method(globalThis, "fetch", async () => Response.json(data));
  const result = await trackFrames("https://example.org", ["jpeg"], new AbortController().signal);
  const [url, options] = post.mock.calls[0].arguments;
  assert.equal(url, "https://example.org/analyse");
  assert.equal(options.credentials, "omit");
  assert.deepEqual(JSON.parse(options.body), ["jpeg"]);
  assert.equal(summarise(result).matchRate, 50);
});

test("busy or incomplete tracking results never display zero observations", async t => {
  const signal = new AbortController().signal;
  const post = t.mock.method(globalThis, "fetch", async () => new Response(null, {status:429}));
  await assert.rejects(trackFrames("https://example.org", ["jpeg"], signal), /busy/);
  post.mock.mockImplementation(async () => Response.json({fps:3,frames:[]}));
  await assert.rejects(trackFrames("https://example.org", ["jpeg"], signal), /On this device/);
});

test("cancelling before upload prevents sending frames", async t => {
  const post = t.mock.method(globalThis, "fetch", async () => {});
  await assert.rejects(trackFrames("https://example.org", ["jpeg"], AbortSignal.abort()), /abort/i);
  assert.equal(post.mock.callCount(), 0);
});
