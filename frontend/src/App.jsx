import { lazy, Suspense, useEffect, useState } from "react";
import { ArrowUpRight, ChartNoAxesCombined, Film, ScanLine, Moon, Sun } from "lucide-react";
import CameraLibrary from "./CameraLibrary";
import "./site.css";
import "./lab.css";

const Report = lazy(() => import("./Report"));
const Footage = lazy(() => import("./Footage"));
const hosted = import.meta.env.VITE_PUBLIC_SAMPLES === "true";
const storeVideos = import.meta.env.VITE_STORE_VIDEOS === "true";
const pages = [
  ...(storeVideos ? [["videos", Film, "Store videos"]] : []),
  ["footage", ScanLine, "Tracking lab"],
  ["store", ChartNoAxesCombined, "Store simulation"]
];

export default function App() {
  const [hash, setHash] = useState(location.hash);
  const [camera, setCamera] = useState(2);
  const [dark, setDark] = useState(() => document.documentElement.dataset.theme === "dark");
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
    document.querySelector('meta[name="theme-color"]').content = dark ? "#101522" : "#f7f9fc";
    try { localStorage.setItem("store-theme", dark ? "dark" : "light"); } catch {}
  }, [dark]);
  useEffect(() => {
    const update = () => {
      setHash(location.hash);
      window.scrollTo({ top: 0, behavior: "instant" });
    };
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const page = !hosted ? "store" : (pages.find(([key]) => hash.split("/")[0] === "#"+key) ?? pages[0])[0];
  const docs = (import.meta.env.VITE_API_URL || (import.meta.env.DEV ? "http://localhost:8000" : "/api")) + "/docs";

  return <>
    <header className="site-header">
      <div className="shell mast">
        <a href="#" className="wordmark">
          <img src="/mark.svg" width="37" height="37" alt=""/>Store Intelligence
        </a>
        {hosted && <nav aria-label="Main">
          {pages.map(([key, Icon, title]) =>
            <a key={key} href={storeVideos && key==="footage" ? "#footage/cam-"+camera : "#"+key} aria-current={page===key ? "page" : undefined}>
              <Icon size={17} strokeWidth={1.8}/>{title}
            </a>)}
        </nav>}
        <div className="utilities">
          <button className="theme-switch" aria-label="Dark mode" aria-pressed={dark}
            title={dark ? "Switch to light mode" : "Switch to dark mode"} onClick={() => setDark(!dark)}>
            {dark ? <Sun size={18}/> : <Moon size={18}/>}
          </button>
          <a className="doclink" href={docs} target="_blank" rel="noreferrer">API docs <ArrowUpRight size={15}/></a>
        </div>
      </div>
    </header>
    <div className="shell">
      <main>
        <Suspense fallback={<p role="status">Loading…</p>}>
          {page==="store" ? <Report/> : page==="footage" ? <Footage source={hash.split("/")[1]} storeVideos={storeVideos} onCamera={setCamera}/> : <CameraLibrary camera={camera} setCamera={setCamera}/>}
        </Suspense>
      </main>
      <footer><span>Store Intelligence</span><span>Shubham Kumar</span></footer>
    </div>
  </>;
}
