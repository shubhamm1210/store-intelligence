import { useEffect, useMemo, useRef, useState } from "react";
import { Activity, ArrowDownToLine, ChevronLeft, ChevronRight, Crosshair, Eye, Maximize, Pause, Play, RotateCcw, Route, Scan, Users } from "lucide-react";
import { summarise, frameIndex, toCSV } from "./analysis";

const colours = ["#6affdc","#ffd96d","#add2ff","#efa6ff","#aaf587"];
const format = t => Math.floor(t/60)+":"+String(Math.floor(t%60)).padStart(2,"0");
const pct = n => n == null ? "—" : n+"%";

function exportData(sample) {
  const href = URL.createObjectURL(new Blob([toCSV(sample)],{type:"text/csv"}));
  const link = document.createElement("a");
  link.href = href;
  link.download = (sample.clip || "personal-video")+"-observations.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(href), 3000);
}

function Plot({sample, index, seek, total}) {
  const [mode, setMode] = useState(sample.local ? "motion" : "tracks");
  const { frames } = sample;
  const series = useMemo(() => {
    const values = frames.map(f => mode==="tracks" ? f.tracks.length : (f[mode] ?? 0));
    const high = Math.max(1,...values);
    const points = values.map((n,i) => [i*440/Math.max(1,values.length-1),105-n*96/high]);
    return {points, path: points.join(" "), high};
  },[frames,mode]);
  const [x,y] = series.points[index];
  return <div className="plot">
    <div className="spread"><h3>Activity timeline</h3>
      <select aria-label="Timeline metric" value={mode} onChange={e => setMode(e.target.value)}>
        {!sample.local && <option value="tracks">Matched tracks</option>}
        {(!sample.local || sample.hasPeopleModel) && <option value="detections">Detections</option>}
        {sample.local && <><option value="motion">Motion %</option><option value="brightness">Brightness %</option></>}
      </select>
    </div>
    <div className="plot-area">
      <svg viewBox="0 0 440 110" preserveAspectRatio="none" aria-hidden="true">
        <defs><linearGradient id="fade" x2="0" y2="1"><stop stopColor="currentColor" stopOpacity=".32"/><stop offset="1" stopColor="currentColor" stopOpacity=".02"/></linearGradient></defs>
        {[10,42,74,105].map(n => <path key={n} d={"M0 "+n+" H440"} stroke="var(--line)" strokeDasharray="4 4"/>)}
        <polygon points={"0,105 "+series.path+" 440,105"} fill="url(#fade)"/>
        <polyline points={series.path} stroke="currentColor" fill="none" strokeLinejoin="round" strokeWidth="1.7"/>
        <path d={"M"+x+" 0 V108"} stroke="var(--ink)" strokeDasharray="4 3"/>
        <circle cx={x} cy={y} r="5" fill="currentColor" stroke="var(--surface)" strokeWidth="2"/>
      </svg>
      <input type="range" aria-label="Seek timeline" min={0} max={frames.length-1} value={index} onChange={e=>seek(+e.target.value)}/>
    </div>
    <div className="ticks">{[0,.25,.5,.75,1].map(n=><span key={n}>{format(total*n)}</span>)}</div>
  </div>;
}

function Overlay({sample, index, trails}) {
  const [width,height] = sample.size;
  const frame = sample.frames[index];
  const boxes = sample.local ? frame.boxes.map((box,i)=>[i,...box]) : frame.tracks;
  return <svg className="boxes" viewBox={"0 0 "+width+" "+height} aria-hidden="true">
    {boxes.map(([id,x,y,r,b]) => {
      const color = colours[id % colours.length];
      const tail = [];
      if (trails && !sample.local) {
        for (let j=index;j>=Math.max(0,index-2*sample.fps);j--) {
          const match = sample.frames[j].tracks.find(track=>track[0]===id);
          if (!match) break;
          tail.push([(match[1]+match[3])/2,match[4]]);
        }
      }
      return <g key={id}>
        {tail.length>1 && <polyline points={tail.join(" ")} fill="none" stroke={color} strokeWidth="3" strokeLinecap="round"/>}
        <rect x={x} y={y} width={r-x} height={b-y} fill={color} fillOpacity=".05" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke"/>
        {!sample.local && <g transform={"translate("+x+","+Math.max(0,y-22)+")"}>
          <rect width={15+String(id).length*10} height="22" rx="3" fill={color}/>
          <text x="4" y="16" fontSize="15" fontWeight="650" fill="#102139">#{id}</text>
        </g>}
      </g>;
    })}
  </svg>;
}

function Distribution({sample,poster,stats,seek}) {
  const [w,h] = sample.size;
  const density = useMemo(()=>{
    const bins = Array(18*10).fill(0);
    for (const frame of sample.frames) {
      for (const box of (sample.local ? frame.boxes : frame.tracks)) {
        const [x,,right,bottom] = box.slice(-4);
        const col = Math.min(17,Math.max(0,Math.floor(9*(x+right)/w)));
        const row = Math.min(9,Math.max(0,Math.floor(10*bottom/h)));
        bins[row*18+col]++;
      }
    }
    return bins;
  },[sample,w,h]);
  const max = Math.max(1,...density);
  const top = stats.tracks.slice(0,5);
  return <div className="underlab">
    <section>
      <div className="spread"><h2>Position density</h2><span className="heat-key">Low <i/> High</span></div>
      <div className="density" style={{backgroundImage:poster ? "url("+poster+")" : "none"}}>
        {density.map((n,i)=><span key={i} title={n+" observations"} style={{background:n ? "hsla("+(185-179*Math.sqrt(n/max))+",90%,56%,"+(.27+.65*Math.sqrt(n/max))+")" : "transparent"}}/>)}
      </div>
      <p>Bottom centres of {sample.local ? "detected" : "tracked"} boxes across the clip. Repeated positions accumulate in the same cell.</p>
    </section>
    <section>
      {sample.local ? <>
        <h2>About this analysis</h2>
        <p>EfficientDet Lite0 looks for people twice a second at a 0.40 confidence threshold. It can miss small or partially hidden people.</p>
        <p>Motion measures the percentage of pixels whose brightness changed by more than 24 levels out of 255 since the last sample. Camera movement and lighting changes also affect this value.</p>
        <p>Counts describe each sampled image. There is no identity tracking, entry counting or purchase inference for personal files.</p>
      </> : <>
        <div className="spread"><h2>Longest observed tracks</h2><small>{stats.tracks.length} IDs</small></div>
        {top.map(track=><button className="track-row" key={track.id} onClick={()=>seek(track.start)}>
          <span>#{track.id}</span>
          <span className="track-bar"><i style={{width:(100*track.count/top[0].count)+"%"}}/></span>
          <span>{track.count} samples</span><span><Play size={12}/>{format(track.start/sample.fps)}</span>
        </button>)}
        <p>{top.length ? "Select a row to jump to the first observation. A person can receive several IDs." : "No tracks were matched in this recording."}</p>
      </>}
    </section>
  </div>;
}

export default function Player({sample, title, src, poster}) {
  const video = useRef(null);
  const player = useRef(null);
  const [index,setIndex] = useState(0);
  const [playing,setPlaying] = useState(false);
  const [boxes,setBoxes] = useState(true);
  const [trails,setTrails] = useState(true);
  const [error,setError] = useState("");
  const stats = useMemo(()=>summarise(sample),[sample]);
  const {frames, fps, local} = sample;
  const last = frames.length-1;
  const frame = frames[index];
  const counts = local ? [
    ["Person detections", frame.detections, Users], ["Pixel change",pct(frame.motion),Activity],
    ["Brightness",pct(frame.brightness),Eye]
  ] : [
    ["Person detections",frame.detections,Users], ["Matched tracks",frame.tracks.length,Crosshair],
    ["Unmatched",frame.detections-frame.tracks.length,Scan]
  ];

  useEffect(()=>{
    if (!playing) return;
    const el = video.current;
    let handle;
    function sync() {
      setIndex(frameIndex(el.currentTime,sample));
      if (el.currentTime >= stats.duration) {
        el.pause();
        return;
      }
      handle = requestAnimationFrame(sync);
    }
    sync();
    return ()=>cancelAnimationFrame(handle);
  },[sample,playing,stats.duration]);

  function seek(i,stop=true) {
    if (stop) video.current.pause();
    const value = Math.max(0,Math.min(last,i));
    video.current.currentTime = value / fps;
    setIndex(value);
  }
  function toggle() {
    if (playing) return video.current.pause();
    if (index===last) seek(0);
    video.current.play().catch(()=>setError("Playback unavailable. Try a different browser or video format."));
  }

  return <>
    <div className="lab-stage">
      <div className="player" ref={player}>
        <div className="film">
          <video ref={video} src={src} poster={poster} aria-label={title} muted playsInline
            preload="auto" onClick={toggle} onPlay={()=>setPlaying(true)} onPause={()=>setPlaying(false)}
            onSeeked={e=>setIndex(frameIndex(e.currentTarget.currentTime,sample))}
            onError={()=>setError("The video could not be played.")} onEnded={()=>setIndex(last)}/>
          {boxes && <Overlay sample={sample} index={index} trails={trails}/>}
          <div className="player-title">{title}</div>
        </div>
        <div className="transport">
          <button onClick={()=>seek(index-1)} aria-label="Previous sample"><ChevronLeft size={18}/></button>
          <button className="toggle-play" aria-label={playing?"Pause":"Play"} onClick={toggle}>
            {playing ? <Pause size={16}/> : index===last ? <RotateCcw size={16}/> : <Play size={16} fill="currentColor"/>}
          </button>
          <button onClick={()=>seek(index+1)} aria-label="Next sample"><ChevronRight size={18}/></button>
          <time>{format(index/fps)}</time>
          <input aria-label="Playback position" type="range" max={last} value={index} onChange={e=>seek(+e.target.value,false)}/>
          <time>{format(Math.round(stats.duration))}</time>
          <select aria-label="Playback speed" defaultValue="1" onChange={e=>video.current.playbackRate=+e.target.value}>
            {[0.5,1,1.5,2].map(s=><option key={s} value={s}>{s}×</option>)}
          </select>
          <button aria-label="Toggle fullscreen" onClick={()=>document.fullscreenElement ? document.exitFullscreen() : player.current.requestFullscreen?.()}><Maximize size={16}/></button>
        </div>
      </div>
      <section className="live-stat">
        <div className="spread"><h2>Frame analysis</h2><small>{index+1} / {frames.length}</small></div>
        {counts.map(([name,value,Icon])=><div className="stat-line" key={name}><Icon size={17}/>{name}<strong>{value ?? "—"}</strong></div>)}
        <Plot sample={sample} index={index} seek={seek} total={stats.duration}/>
      </section>
    </div>
    {error && <p role="alert">{error}</p>}
    {local && !sample.hasPeopleModel && <p role="alert">The person detector could not start on this device. Motion and brightness are available.</p>}
    <div className="lab-tools">
      <button onClick={()=>setBoxes(!boxes)} aria-pressed={boxes}><Scan size={16}/>Boxes</button>
      {!local && <button onClick={()=>setTrails(!trails)} disabled={!boxes} aria-pressed={trails && boxes}><Route size={16}/>Trails</button>}
      <span>{fps} samples/s · {local ? "On device" : "YOLOv8n + ByteTrack"}</span>
      <button className="export" onClick={()=>exportData(sample)}><ArrowDownToLine size={16}/>Export CSV</button>
    </div>
    <section className="clip-summary">
      <div><h2>{sample.limited ? (local ? "First 30 seconds" : "First 12 seconds") : "Clip summary"}</h2>
        <p>Detections can repeat across samples. These figures do not count unique visitors.</p></div>
      <dl>
        <div><dt>Average detected</dt><dd>{stats.average ?? "—"}</dd></div>
        <div><dt>Peak detected</dt><dd><button disabled={stats.peak==null} onClick={()=>seek(stats.peakIndex)}>{stats.peak ?? "—"} {stats.peak>0 && <small>at {format(stats.peakIndex/fps)} ↗</small>}</button></dd></div>
        <div><dt>Samples with people</dt><dd>{pct(stats.presence)}</dd></div>
        <div><dt>{local ? "Samples" : "Detections matched"}</dt><dd>{local ? frames.length : pct(stats.matchRate)}</dd></div>
      </dl>
    </section>
    {(!local || sample.hasPeopleModel) && <Distribution sample={sample} poster={poster} stats={stats} seek={seek}/>}
  </>;
}
