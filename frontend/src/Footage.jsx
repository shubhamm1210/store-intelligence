import { useEffect, useRef, useState } from "react";
import { Film as FilmIcon, FileVideo, LockKeyhole, Upload, X } from "lucide-react";
import { cameras } from "./CameraLibrary";
import Player from "./Player";

const other = [
  { id: "gallery", name: "Thier-Galerie", time: "0:12", author: "HendrixHammer",
    file: "Thier-Galerie_Dortmund_-_Rolltreppen_2017.webm" },
  { id: "crossing", name: "Shibuya Crossing", time: "0:12", author: "Basile Morin",
    file: "Shibuya_Crossing,_Tokyo,_Japan_(video).webm" }
];
const store = cameras.map((cam, i) => ({...cam, id: "cam-"+(i+1), number:i+1}));

function Sample({ clip }) {
  const [sample, setSample] = useState(null);
  const [error, setError] = useState(false);
  const src = (clip.number ? "/store/" : "/samples/") + clip.id;
  const url = clip.number ? src+".json" : "/api/samples/"+clip.id;
  useEffect(() => {
    const controller = new AbortController();
    fetch(url, {signal: controller.signal}).then(async r => {
      if (!r.ok) throw new Error();
      const body = await r.json();
      if (body.clip !== clip.id || !body.frames?.length) throw new Error();
      setSample(body);
    }).catch(() => { if (!controller.signal.aborted) setError(true); });
    return () => controller.abort();
  }, [url,clip.id]);
  if (error) return <p role="alert">Could not load this camera. Choose another view or reload the page.</p>;
  if (!sample) return <p className="loading" role="status">Loading {clip.name}…</p>;
  return <>
    <Player sample={sample} title={clip.name} src={src+".mp4"} poster={src+".jpg"}/>
    <details className="method">
      <summary>How these measurements were made</summary>
      <p>YOLOv8n sampled this recording at {sample.fps} frames per second with a confidence threshold of 0.25. ByteTrack links boxes across samples. The overlay shows the most recent sampled positions and can lag movement.</p>
      <p>{clip.text} Track IDs belong to this recording. Losing sight of someone can change their ID. These counts cannot establish unique visitors or sales.</p>
      {clip.file && <p><a href={"https://commons.wikimedia.org/wiki/File:"+clip.file}>{clip.name}</a> by {clip.author}, muted and resized under <a href="https://creativecommons.org/licenses/by-sa/4.0/">CC BY-SA 4.0</a>.</p>}
      <a href={url}>Frame data (JSON)</a>
    </details>
  </>;
}

const endpoint = import.meta.env.VITE_ANALYSIS_API_URL;

function Personal() {
  const [cloud, setCloud] = useState(false);
  const [job, setJob] = useState(null);
  const [result, setResult] = useState(null);
  const [progress, setProgress] = useState([0,"Reading video…"]);
  const [error,setError] = useState("");
  const active = useRef(null);
  function clear() {
    active.current?.controller.abort();
    if (active.current) URL.revokeObjectURL(active.current.url);
    active.current = null;
    setResult(null);
    setJob(null);
    setError("");
    setProgress([0,"Reading video…"]);
  }
  useEffect(() => () => {
    active.current?.controller.abort();
    if (active.current) URL.revokeObjectURL(active.current.url);
  }, []);
  async function start(file) {
    if (!file) return;
    clear();
    if (!file.type.startsWith("video/") && !/\.(mp4|webm|mov|m4v)$/i.test(file.name)) {
      setError("Choose a video file such as MP4 or WebM.");
      return;
    }
    if (cloud && !window.confirm("Send up to 36 image frames from this video to Store Intelligence on Render for tracking? Only continue if you have permission to share these images.")) return;
    const url = URL.createObjectURL(file);
    const controller = new AbortController();
    active.current = { controller, url };
    setJob({ name: file.name, url });
    try {
      const { analyseLocal } = await import("./localAnalysis");
      if (controller.signal.aborted) return;
      const data = await analyseLocal(url, controller.signal, (percent, message) => {
        if (!controller.signal.aborted) setProgress([percent, message]);
      }, cloud ? endpoint : "");
      if (!controller.signal.aborted) setResult(data);
    } catch (e) {
      if (!controller.signal.aborted) {
        clear();
        setError(e.message || "This video could not be read.");
      }
    }
  }
  const input = useRef(null);
  return <div className="personal">
    {!job && endpoint && <div className="analysis-mode" role="group" aria-label="Processing location">
      <button aria-pressed={!cloud} onClick={() => {clear(); setCloud(false);}}>On this device</button>
      <button aria-pressed={cloud} onClick={() => {clear(); setCloud(true);}}>Cloud tracking</button>
    </div>}
    <input hidden ref={input} type="file" accept="video/*" onChange={e => {
      start(e.target.files[0]); e.target.value = "";
    }}/>
    {!job ? <div className="drop" onDragOver={e => e.preventDefault()} onDrop={e => {
      e.preventDefault(); start(e.dataTransfer.files[0]);
    }}>
      <FileVideo size={40} strokeWidth={1.4}/>
      <h2>Drop a video here</h2>
      <p>{cloud ? "Send 3 frames per second from the first 12 seconds to Render. Your file and audio stay here." : "Try a clear, steady shot. We sample the first 30 seconds twice per second."}</p>
      <button className="primary-btn" onClick={() => input.current.click()}><Upload size={16}/>Choose video</button>
      <p>MP4 or WebM recommended · {cloud ? "YOLO person detections, track IDs and movement trails" : "Person detections, activity and brightness"}</p>
      {error && <p role="alert">{error}</p>}
    </div> : <>
      <div className="job"><span>{job.name}</span><button onClick={clear}><X size={16}/>{result ? "Remove video" : "Cancel"}</button></div>
      {!result ? <div className="progress" role="status">{progress[1]}<progress value={progress[0]} max="100"/></div> :
        <Player sample={result} title={job.name} src={job.url}/>}
    </>}
    <p className="privacy"><LockKeyhole size={15}/> {cloud ? "Render processes images in memory. The app doesn’t save them. Cancelling won’t recall frames already sent." : "Your video stays on this device. Analysis runs in your browser and clears when you leave this view."}</p>
  </div>;
}

export default function Footage({source, storeVideos, onCamera}) {
  const list = storeVideos ? store : other;
  const clip = list.find(item => item.id === source) ?? list[storeVideos ? 1 : 0];
  const local = storeVideos && source === "local";
  useEffect(() => {
    if (!local && clip.number) onCamera(clip.number);
  }, [clip,local,onCamera]);
  return <div className="lab">
    <div className="lab-head">
      <div><h1>Tracking lab</h1><p>{local ? "Analyse a clip from your device." : "Inspect detections, follow tracks and explore movement over time."}</p></div>
      {storeVideos && <a className="primary-btn" href={local ? "#footage" : "#footage/local"}>
        {local ? <><FilmIcon/>Store cameras</> : <><Upload size={17}/>Analyse my video</>}
      </a>}
    </div>
    {local ? <Personal/> : <>
      <nav className="camera-strip" aria-label="Choose a camera">
        {list.map(c => <a key={c.id} href={"#footage/"+c.id} aria-current={clip.id===c.id ? "true" : undefined}>
          <img src={(c.number?"/store/":"/samples/")+c.id+".jpg"} alt=""/>
          <span><small>{c.number ? "CAM 0"+c.number+" · " : ""}{c.time}</small>{c.name}</span>
        </a>)}
      </nav>
      <Sample key={clip.id} clip={clip}/>
    </>}
  </div>;
}
