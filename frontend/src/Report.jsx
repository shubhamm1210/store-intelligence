import { useCallback, useRef, useEffect, useMemo, useState } from "react";
import {
  Activity, Clock3,
  RefreshCw, ShoppingBag, Users, Wifi, WifiOff, Zap
} from "lucide-react";
import {
  Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis
} from "recharts";

const API_BASE = (import.meta.env.VITE_API_URL || (import.meta.env.DEV ? "http://localhost:8000" : "/api")).replace(/\/$/, "");
const REFRESH_MS = 15000;
const ZONE_COLORS = ["#278a7b", "#599283", "#8fb2a4", "#c26b40", "#dba876"];
const ANOMALY_META = {
  anomaly_crowd: { label: "Crowd detected", tone: "danger" },
  anomaly_loiter: { label: "Loitering", tone: "warning" },
  anomaly_queue: { label: "Checkout crowding", tone: "purple" }
};

async function getJson(path, runId, signal) {
  const runQuery = runId ? `${path.includes("?") ? "&" : "?"}run_id=${encodeURIComponent(runId)}` : "";
  const response = await fetch(`${API_BASE}${path}${runQuery}`, { signal, headers: { Accept: "application/json" } });
  if (!response.ok) throw new Error(`API request failed (${response.status})`);
  return response.json();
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

function Report() {
  const [data, setData] = useState({ metrics: null, funnel: null, heatmap: null, anomalies: null });
  const [scenario, setScenario] = useState("");
  const [status, setStatus] = useState("loading");
  const [error, setError] = useState("");
  const [lastUpdated, setLastUpdated] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const request = useRef(null);
  const refresh = useCallback(async (manual = false) => {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    if (manual) setRefreshing(true);
    try {
      const result = await getJson("/dashboard", scenario, controller.signal);
      setData(result);
      setStatus("connected");
      setError("");
      setLastUpdated(new Date());
    } catch (err) {
      if (controller.signal.aborted) return;
      setStatus("offline");
      setError(err.message || "Unable to reach the analytics API.");
    } finally {
      if (!controller.signal.aborted) setRefreshing(false);
    }
  }, [scenario]);

  useEffect(() => {
    refresh();
    if (import.meta.env.VITE_PUBLIC_SAMPLES === "true") return () => request.current?.abort();
    const timer = window.setInterval(() => { if (!document.hidden) refresh(); }, REFRESH_MS);
    return () => { window.clearInterval(timer); request.current?.abort(); };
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
    <div className="report">
        <header className="topbar">
          <div className="breadcrumb">{data.simulation ? "Illustrative store · Synthetic events" : "Processing runs"}</div>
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
              <h1>Store overview</h1>
              <p className="page-subtitle">{data.simulation ? "See how a completed visit moves through the store. Checkout activity does not prove a sale." : metrics.run_id ? `Camera ${metrics.camera_id} · Run ${metrics.run_id}` : "No completed processing run selected."}</p>
            </div>
            <div className="updated"><Clock3 size={14} /> Updated {updatedText}</div>
          </section>

          {status === "offline" && (
            <div className="error-banner"><WifiOff size={17} /><div><strong>Analytics API is unreachable</strong><p>{error}. Check the backend URL and service status.</p></div></div>
          )}

          {data.simulation && <div className="demo-row">
            <div><strong>Store simulation</strong><span>Synthetic data only. These visits are unrelated to the sample footage.</span></div>
            <div className="scenarios" aria-label="Demo period">
              {["morning", "afternoon"].map(period => <button key={period}
                aria-pressed={metrics.run_id === period} disabled={refreshing}
                onClick={() => setScenario(period)}>{period}</button>)}
            </div>
          </div>}
          <section className="metrics-grid">
            <MetricCard icon={Users} label="Confirmed entries" value={display(metrics.total_entries)} note={metricStatus.entrance_crossings?.reason || `Confirmed exits: ${display(metrics.total_exits)}`} accent="blue" />
            <MetricCard icon={Zap} label="Checkout engagement" value={display(metrics.checkout_engagement_rate_pct, "%")} note={metricStatus.checkout_engagement?.reason || `${display(metrics.checkout_engaged_visits)} of ${display(metrics.eligible_visits)} eligible visits`} accent="green" />
            <MetricCard icon={Clock3} label="Average zone dwell" value={display(metrics.avg_dwell_seconds, "s")} note={metricStatus.zone_dwell?.reason || `${display(metrics.dwell_samples)} complete intervals`} accent="amber" />
            <MetricCard icon={Activity} label="Visible detections" value={display(metrics.detected_visible_occupancy)} note={metricStatus.detected_visible_occupancy?.reason || `Tracked: ${display(metrics.tracked_visible_occupancy)} · Peak detected: ${display(metrics.peak_detected_visible_occupancy)}`} accent="violet" />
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
                    <CartesianGrid stroke="var(--line)" vertical={false} />
                    <XAxis dataKey="name" tick={{ fill: "var(--muted)", fontSize: 10 }} angle={-22} textAnchor="end" interval={0} axisLine={false} tickLine={false} />
                    <YAxis allowDecimals={false} tick={{ fill: "var(--muted)", fontSize: 11 }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={{ background: "var(--surface)", border: "1px solid var(--line)", borderRadius: 10, color: "var(--ink)" }} cursor={{ fill: "#ffffff08" }} />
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

        </div>

    </div>
  );
}

function EmptyState({ text }) {
  return <div className="empty-state"><Activity size={20} /><p>{text}</p></div>;
}

export default Report;
