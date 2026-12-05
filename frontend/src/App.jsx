import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity, AlertTriangle, Clock3,
  RefreshCw, ShoppingBag, Users, Wifi, WifiOff, Zap
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis
} from "recharts";

const API_BASE = (import.meta.env.VITE_API_URL || "http://localhost:8000").replace(/\/$/, "");
const REFRESH_MS = 15000;
const ZONE_COLORS = ["#8b9cff", "#48c6a8", "#f4b860", "#d58cff", "#ff7c8a", "#59b9e8", "#8b9cff"];
const ANOMALY_META = {
  anomaly_crowd: { label: "Crowd detected", tone: "danger" },
  anomaly_loiter: { label: "Loitering", tone: "warning" },
  anomaly_queue: { label: "Checkout crowding", tone: "purple" }
};

async function getJson(path, runId) {
  const runQuery = runId ? `${path.includes("?") ? "&" : "?"}run_id=${encodeURIComponent(runId)}` : "";
  const response = await fetch(`${API_BASE}${path}${runQuery}`, { headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`API request failed (${response.status})`);
  return response.json();
}

function fetchAnalytics(runId) {
  return Promise.all([
    getJson("/metrics", runId), getJson("/funnel", runId),
    getJson("/zones/heatmap", runId), getJson("/anomalies?limit=30", runId)
  ]);
}

async function loadAnalytics() {
  let results = await fetchAnalytics();
  const runId = results.find((result) => result.run_id)?.run_id;
  if (runId && results.some((result) => result.run_id !== runId)) {
    // A run can complete between parallel requests. Repeat with a single selection.
    results = await fetchAnalytics(runId);
  }
  const [metrics, funnel, heatmap, anomalies] = results;
  return { metrics, funnel, heatmap, anomalies };
}

function display(value, suffix = "") {
  return value == null ? "N/A" : `${value}${suffix}`;
}

function MetricCard({ icon: Icon, label, value, note, accent }) {
  return (
    <article className="metric-card">
      <div className="metric-top">
        <span className={`metric-icon ${accent}`}><Icon size={18} /></span>
        <span className="metric-label">{label}</span>
      </div>
      <div className="metric-value">{value}</div>
      <div className="metric-note">{note}</div>
    </article>
  );
}

function Panel({ title, eyebrow, action, children, className = "", id }) {
  return (
    <section id={id} className={`panel ${className}`}>
      <div className="panel-heading">
        <div><p className="eyebrow">{eyebrow}</p><h2>{title}</h2></div>
        {action}
      </div>
      {children}
    </section>
  );
}

function App() {
  const [data, setData] = useState({ metrics: null, funnel: null, heatmap: null, anomalies: null });
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const refresh = useCallback(async (manual = false) => {
    if (manual) setRefreshing(true);
    try {
      setData(await loadAnalytics());
      setStatus("connected");
      setError("");
      setLastUpdated(new Date());
    } catch (err) {
      setStatus("offline");
      setError(err.message || "Unable to reach the analytics API.");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(() => refresh(), REFRESH_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const zones = data.heatmap?.zones || [];
  const stages = data.funnel?.stages || [];
  const anomalyEvents = data.anomalies?.events || [];
  const anomalySummary = data.anomalies?.summary || [];
  const zoneChart = useMemo(() => zones.map((zone) => ({
    name: (zone.zone || "").replaceAll("_", " "),
    entries: zone.zone_entries
  })), [zones]);

  const metrics = data.metrics || {};
  const metricStatus = metrics.availability || {};
  const updatedText = lastUpdated
    ? lastUpdated.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" })
    : "Waiting for data";

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark"><Activity size={22} /></div>
          <div><strong>Store<span>IQ</span></strong><small>RETAIL INTELLIGENCE</small></div>
        </div>
        <div className="side-caption">WORKSPACE</div>
        <a className="nav-item active" href="#overview"><Activity size={17} /> Overview</a>
        <a className="nav-item" href="#customer-flow"><Users size={17} /> Customer flow</a>
        <a className="nav-item" href="#store-zones"><ShoppingBag size={17} /> Store zones</a>
        <a className="nav-item" href="#anomaly-alerts"><AlertTriangle size={17} /> Anomaly alerts</a>
        <div className="sidebar-bottom">
          <div className="system-card">
            <span className="system-dot" />
            <div><strong>Vision pipeline</strong><small>YOLOv8 · ByteTrack</small></div>
          </div>
          <p className="sidebar-foot">STORE INTELLIGENCE <span>v2.0</span></p>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> Overview</div>
          <div className="top-actions">
            <div className={`connection-pill ${status}`}>
              {status === "connected" ? <Wifi size={14} /> : status === "offline" ? <WifiOff size={14} /> : <span className="spinner small" />}
              {status === "connected" ? "API connected" : status === "offline" ? "API unavailable" : "Connecting"}
            </div>
            <button className="refresh-button" onClick={() => refresh(true)} disabled={refreshing}>
              <RefreshCw size={15} className={refreshing ? "spin" : ""} /> Refresh
            </button>
          </div>
        </header>

        <div className="page-wrap" id="overview">
          <section className="welcome-row">
            <div>
              <p className="eyebrow">RETAIL PERFORMANCE</p>
              <h1>Store overview<span>.</span></h1>
              <p className="page-subtitle">{metrics.run_id ? `Camera ${metrics.camera_id} · Run ${metrics.run_id}` : "No completed processing run selected."}</p>
            </div>
            <div className="updated"><Clock3 size={14} /> Updated {updatedText}</div>
          </section>

          {status === "offline" && (
            <div className="error-banner"><WifiOff size={17} /><div><strong>Analytics API is unreachable</strong><p>{error}. Check the backend URL and service status.</p></div></div>
          )}

          <section className="metrics-grid">
            <MetricCard icon={Users} label="Confirmed entries" value={display(metrics.total_entries)} note={metricStatus.entrance_crossings?.reason || `Confirmed exits: ${display(metrics.total_exits)}`} accent="blue" />
            <MetricCard icon={Zap} label="Checkout engagement" value={display(metrics.checkout_engagement_rate_pct, "%")} note={metricStatus.checkout_engagement?.reason || `${display(metrics.checkout_engaged_visits)} of ${display(metrics.eligible_visits)} eligible visits`} accent="green" />
            <MetricCard icon={Clock3} label="Average zone dwell" value={display(metrics.avg_dwell_seconds, "s")} note={metricStatus.zone_dwell?.reason || `${display(metrics.dwell_samples)} complete intervals`} accent="amber" />
            <MetricCard icon={Activity} label="Visible people" value={display(metrics.visible_occupancy)} note={metricStatus.visible_occupancy?.reason || `Peak visible: ${display(metrics.peak_visible_occupancy)}`} accent="violet" />
          </section>
          <p className="page-subtitle">Estimated store occupancy: {display(metrics.estimated_store_occupancy)}{metricStatus.store_occupancy?.reason ? ` · ${metricStatus.store_occupancy.reason}` : ` · Peak: ${display(metrics.peak_estimated_store_occupancy)}`}</p>

          <section className="content-grid">
            <Panel id="customer-flow" title="Observed visit progression" eyebrow="VISITOR JOURNEY" className="funnel-panel">
              {stages.some((stage) => stage.count != null) ? <div className="funnel-list">
                {stages.map((stage, index) => {
                  const max = Math.max(stages[0]?.count || 0, 1);
                  const width = Math.max(((stage.count ?? 0) / max) * 100, stage.count ? 4 : 0);
                  return <div className="funnel-stage" key={stage.stage}>
                    <div className="funnel-stage-top"><span>{String(index + 1).padStart(2, "0")} <b>{stage.stage.replaceAll("_", " ")}</b></span><strong>{display(stage.count)}</strong></div>
                    <div className="bar-track"><div className={`bar-fill bar-${index}`} style={{ width: `${width}%` }} /></div>
                  </div>;
                })}
                <div className="funnel-total"><span>{data.funnel?.availability?.checkout_engagement?.reason || "Checkout engagement"}</span><strong>{display(data.funnel?.checkout_engagement_rate_pct, "%")}</strong></div>
              </div> : <EmptyState text={data.funnel?.availability?.ordered_visit_progression?.reason || "Visit progression is unavailable."} />}
            </Panel>

            <Panel id="store-zones" title="Zone activity" eyebrow="IN-STORE ENGAGEMENT" className="zones-panel">
              {zoneChart.length ? <div className="chart-wrap">
                <ResponsiveContainer width="100%" height={250}>
                  <BarChart data={zoneChart} margin={{ top: 8, right: 4, left: -22, bottom: 35 }}>
                    <CartesianGrid stroke="#202a3b" vertical={false} />
                    <XAxis dataKey="name" tick={{ fill: "#8290a6", fontSize: 10 }} angle={-22} textAnchor="end" interval={0} axisLine={false} tickLine={false} />
                    <YAxis allowDecimals={false} tick={{ fill: "#8290a6", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ background: "#111a29", border: "1px solid #29364a", borderRadius: 10, color: "#eef3ff" }} cursor={{ fill: "#ffffff08" }} />
                    <Bar dataKey="entries" name="Observed zone entries" radius={[5, 5, 0, 0]}>
                      {zoneChart.map((entry, index) => <Cell key={entry.name} fill={ZONE_COLORS[index % ZONE_COLORS.length]} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div> : <EmptyState text={data.heatmap?.availability?.zone_dwell?.reason || "Zone activity is unavailable."} />}
              <div className="zone-legend">
                {zones.slice(0, 4).map((zone, i) => <div key={zone.zone}><i style={{ background: ZONE_COLORS[i % ZONE_COLORS.length] }} /><span>{zone.zone?.replaceAll("_", " ")}</span><b>{display(zone.avg_dwell_seconds, "s")} avg</b></div>)}
              </div>
            </Panel>
          </section>

          <section className="content-grid lower-grid">
            <Panel id="anomaly-alerts" title="Anomaly monitoring" eyebrow="SYSTEM DETECTIONS">
              <div className="anomaly-summary">
                {["anomaly_crowd", "anomaly_loiter", "anomaly_queue"].map((type) => {
                  const found = anomalySummary.find((item) => item.event_type === type);
                  const meta = ANOMALY_META[type];
                  const measurement = data.anomalies?.availability?.[type];
                  return <div className={`anomaly-count ${meta.tone}`} key={type} title={measurement?.reason}><span>{meta.label}</span><strong>{display(measurement?.status === "available" ? (found?.count ?? 0) : null)}</strong></div>;
                })}
              </div>
              {anomalyEvents.length ? <div className="event-list">
                {anomalyEvents.slice(0, 7).map((event, index) => {
                  const meta = ANOMALY_META[event.event_type] || { label: event.event_type, tone: "neutral" };
                  return <div className="event-row" key={event.id || `${event.timestamp}-${index}`}>
                    <span className={`event-indicator ${meta.tone}`} />
                    <div className="event-copy"><strong>{meta.label}</strong><small>{event.zone?.replaceAll("_", " ") || event.metadata || "Store activity event"}</small></div>
                    <time>{event.timestamp ? new Date(event.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }) : "—"}</time>
                  </div>;
                })}
              </div> : <EmptyState text="No recorded anomaly events in the selected run." />}
            </Panel>

            <Panel id="zone-breakdown" title="Zone breakdown" eyebrow="DWELL-TIME ANALYSIS">
              {zones.length ? <div className="zone-table">
                <div className="zone-table-head"><span>ZONE</span><span>ENTRIES</span><span>AVG DWELL</span></div>
                {zones.map((zone) => <div className="zone-table-row" key={zone.zone}><strong>{zone.zone?.replaceAll("_", " ")}</strong><span>{display(zone.zone_entries)}</span><span>{display(zone.avg_dwell_seconds, "s")} · {zone.dwell_samples} complete</span></div>)}
              </div> : <EmptyState text="No zone records to display." />}
            </Panel>
          </section>

          <footer className="footer"><span><span className="live-dot" /> Auto-refresh every 15 seconds</span><span>Powered by YOLOv8 · ByteTrack · FastAPI</span></footer>
        </div>
      </main>
    </div>
  );
}

function EmptyState({ text }) {
  return <div className="empty-state"><Activity size={20} /><p>{text}</p></div>;
}

export default App;
