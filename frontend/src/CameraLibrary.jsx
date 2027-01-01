import { useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, Clapperboard, Film, Play, ScanLine } from "lucide-react";
import observations from "./benchmark.json";

export const cameras = [
  { name: "Sales floor", time: "2:20", text: "Shoppers move between displays and consultation areas. We used this view to inspect the layout and possible browsing zones." },
  { name: "Consultation area", time: "2:06", text: "This view may overlap camera 1. We used the first 120 frames to compare how often detections received a track ID." },
  { name: "Store entrance", time: "2:28", text: "The glass storefront includes the passage outside. We tested tracking here because walking past the store can look like entering it." },
  { name: "Backroom", time: "2:26", text: "This looks like a staff or storage area. We used it to check the camera layout and excluded it from customer counts." },
  { name: "Counter & passage", time: "2:19", text: "This view helped identify a possible checkout area. A person waiting by the counter does not establish that a purchase took place." }
];

function Benchmark({ camera }) {
  const [threshold, setThreshold] = useState(0.25);
  const rows = observations.filter(row => row.source === "CAM "+camera+".mp4");
  if (!rows.length) return null;
  const row = rows.find(item => item.threshold === threshold);
  return <section className="benchmark">
    <div className="bench-heading">
      <div>
        <h2>Tracking benchmark</h2>
        <p>First {row.frames} source frames · YOLOv8n with ByteTrack</p>
      </div>
      <div className="threshold">
        <span>Confidence</span>
        {rows.map(({ threshold: value }) => <button key={value} aria-pressed={threshold===value}
          onClick={() => setThreshold(value)}>{value.toFixed(2)}</button>)}
      </div>
    </div>
    <dl aria-live="polite">
      {[["Detections", row.detections], ["Track observations", row.track_observations],
        ["Unmatched", row.unmatched_detections], ["Tracking gaps", row.losses], ["Resumptions", row.resumptions]]
        .map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}
    </dl>
    <p>These counts span about four seconds. The same person can appear in many frames. The totals cannot be used as visitor counts.</p>
  </section>;
}

export default function CameraLibrary({camera, setCamera}) {
  const [error, setError] = useState(false);
  const selected = cameras[camera-1];
  function select(id) {
    setError(false);
    setCamera(id);
  }
  return <div className="library">
    <div className="library-title">
      <div>
        <h1>Store footage</h1>
        <p>Explore the five camera views used to study movement through the store.</p>
      </div>
      <div className="reel-info"><Film size={17}/> 5 cameras <i/> 11 min 39 sec</div>
    </div>
    <div className="cinema">
      <div className="screen">
        <div className="screen-frame">
          <video key={camera} src={"/store/cam-"+camera+".mp4"} controls muted playsInline
            poster={"/store/cam-"+camera+".jpg"} preload="metadata" aria-label={selected.name}
            onError={() => setError(true)} />
          <div className="screen-id"><span/> CAM 0{camera}</div>
        </div>
        {error && <p role="alert">Playback failed. <a href={"/store/cam-"+camera+".mp4"}>Open the video directly</a></p>}
        <div className="now">
          <div><h2>{selected.name}</h2><p>CAM {camera}.mp4 <span>·</span> {selected.time} <span>·</span> Silent copy</p></div>
          <div className="switcher">
            <button aria-label="Previous camera" onClick={() => select(camera===1 ? 5 : camera-1)}><ChevronLeft size={19}/></button>
            <button aria-label="Next camera" onClick={() => select(camera===5 ? 1 : camera+1)}><ChevronRight size={19}/></button>
          </div>
        </div>
        <p className="camera-note">{selected.text}</p>
        <a className="primary-btn inspect-link" href={"#footage/cam-"+camera}>
          <ScanLine size={17}/> Analyse CAM 0{camera} <ArrowRight size={16}/>
        </a>
      </div>
      <aside className="queue">
        <h2><Clapperboard size={19}/> Sample videos used</h2>
        <div className="queue-list">
          {cameras.map(({name,time}, i) => <button key={name} aria-pressed={i+1===camera} onClick={() => select(i+1)}>
            <span className="thumb"><img alt="" src={"/store/cam-"+(i+1)+".jpg"}/><small>{time}</small></span>
            <span className="queue-name"><small>CAM 0{i+1}</small>{name}</span>
            {i+1===camera && <Play className="current-play" size={14} fill="currentColor"/>}
          </button>)}
        </div>
      </aside>
    </div>
    <Benchmark camera={camera}/>
    <section className="more">
      <div><ScanLine size={23}/><div><h2>Try your own footage</h2>
        <p>Measure person detections in the first 30 seconds. Your video stays on this device.</p></div></div>
      <a href="#footage/local">Choose a video <ArrowRight size={17}/></a>
    </section>
  </div>;
}
