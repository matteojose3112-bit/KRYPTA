import { useCallback, useEffect, useState } from "react";

async function dashboardFetch(path) {
  const token = sessionStorage.getItem("krypta_token");
  const workspace = sessionStorage.getItem("krypta_workspace");
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspace) headers["X-Workspace-ID"] = workspace;
  let response = await fetch(path, { headers, credentials: "include" });
  if (response.status === 401) {
    const refreshed = await fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" }).catch(() => null);
    if (refreshed?.ok) {
      const session = await refreshed.json();
      if (session.access_token) sessionStorage.setItem("krypta_token", session.access_token);
      const retryHeaders = { ...headers, Authorization: `Bearer ${session.access_token}` };
      response = await fetch(path, { headers: retryHeaders, credentials: "include" });
    }
  }
  if (!response.ok) {
    let detail = "Unable to load dashboard data.";
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch {}
    throw new Error(detail);
  }
  return response.json();
}

function moneyRows(values) {
  if (!values?.length) return "—";
  return values.map(item => new Intl.NumberFormat(undefined, {
    style: "currency", currency: item.currency, maximumFractionDigits: 0
  }).format(Number(item.amount))).join(" · ");
}

function formatTime(value) {
  if (!value) return "Date unavailable";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Date unavailable";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" }).format(date);
}

export default function DashboardPage({ workspaceId, onNavigate }) {
  const [period, setPeriod] = useState("30d");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const result = await dashboardFetch(`/api/v1/dashboard/summary?period=${period}`);
      setData(result);
    } catch (err) {
      setError(err.message || "Unable to load dashboard data.");
    } finally {
      setLoading(false);
    }
  }, [period, workspaceId]);

  useEffect(() => { load(); }, [load]);

  const metrics = data ? [
    { label: "Open pipeline value", value: moneyRows(data.open_pipeline_by_currency), note: "Open opportunities only" },
    { label: "Open opportunities", value: data.open_deals_count.toLocaleString(), note: `${data.new_deals} created in selected period` },
    { label: "New leads", value: data.new_leads.toLocaleString(), note: `${data.leads_total} total in this workspace` },
    { label: "Win rate", value: data.win_rate === null ? "—" : `${data.win_rate}%`, note: data.win_rate === null ? "No won or lost deals yet" : `${data.won_deals_count} won · ${data.lost_deals_count} lost` },
  ] : [];

  return <section className="dashboard-page">
    <section className="welcome">
      <div>
        <p className="eyebrow">{new Intl.DateTimeFormat(undefined, { weekday: "long", month: "long", day: "numeric", year: "numeric" }).format(new Date()).toUpperCase()} <i /></p>
        <h1>Your business,<br/> in focus.</h1>
        <p className="muted">A live view of the work moving your workspace forward.</p>
      </div>
      <div className="dashboard-actions">
        <button className="filter" onClick={load} disabled={loading}>↻ Refresh</button>
        <button className="primary" onClick={() => onNavigate("Leads")}><span>＋</span> Add new lead</button>
      </div>
    </section>

    <div className="dashboard-toolbar">
      <div><p className="eyebrow">WORKSPACE PERFORMANCE</p><span className="muted">Metrics update from saved CRM records.</span></div>
      <label className="period-control">Date range
        <select aria-label="Dashboard date range" value={period} onChange={event => setPeriod(event.target.value)}>
          <option value="7d">Last 7 days</option>
          <option value="30d">Last 30 days</option>
          <option value="90d">Last 90 days</option>
          <option value="all">All time</option>
        </select>
      </label>
    </div>

    {error && <div className="leads-error dashboard-error" role="alert">{error}<button onClick={load}>Try again</button></div>}

    <section className="metrics dashboard-metrics" aria-live="polite">
      {metrics.map(metric => <article className="metric" key={metric.label}>
        <div className="metric-label">{metric.label}</div>
        {loading && !data ? <div className="metric-skeleton" /> : <strong>{metric.value}</strong>}
        <small>{loading && !data ? "Loading…" : metric.note}</small>
      </article>)}
    </section>

    <section className="middle dashboard-middle">
      <article className="panel pipeline">
        <div className="panel-head">
          <div><p className="eyebrow">REVENUE EXECUTION</p><h2>Pipeline by stage</h2></div>
          <button className="filter" onClick={() => onNavigate("Sales pipeline")}>Open pipeline →</button>
        </div>
        {loading && !data ? <div className="dashboard-state">Loading pipeline performance…</div> :
          !data?.deal_stages?.some(stage => stage.deal_count > 0) ?
            <div className="dashboard-state"><b>No opportunities yet</b><span>Create a deal to see its value and stage distribution here.</span><button className="text-link" onClick={() => onNavigate("Sales pipeline")}>Create an opportunity →</button></div> :
            <div className="stage-performance">{data.deal_stages.map(stage => <div className="stage-performance-row" key={stage.id}>
              <div className="stage-performance-heading"><strong>{stage.name}</strong><span>{stage.deal_count} {stage.deal_count === 1 ? "deal" : "deals"}</span></div>
              <div className="stage-track"><i style={{ width: `${Math.max(0, Math.min(100, data.deal_stages.reduce((total, item) => total + item.deal_count, 0) ? (stage.deal_count / data.deal_stages.reduce((total, item) => total + item.deal_count, 0)) * 100 : 0))}%` }} /></div>
              <small>{moneyRows(stage.value_by_currency)}</small>
            </div>)}</div>}
        <div className="dashboard-footnote">Pipeline value excludes deals in won or lost stages. Amounts remain separated by currency.</div>
      </article>

      <article className="panel activity">
        <div className="panel-head"><div><p className="eyebrow">WORKSPACE PULSE</p><h2>Recent activity</h2></div><button className="filter" onClick={load} disabled={loading}>↻</button></div>
        {loading && !data ? <div className="dashboard-state">Loading activity…</div> :
          data?.recent_activity?.length ? <div className="activity-list">{data.recent_activity.map(item => <div className="activity-row" key={item.id}>
            <b className="initials violet">{(item.actor_name || "K").split(" ").map(part => part[0]).slice(0, 2).join("").toUpperCase()}</b>
            <span><p><strong>{item.actor_name}</strong> {item.summary}</p><small>{formatTime(item.created_at)}</small></span>
          </div>)}</div> :
          <div className="dashboard-state"><b>No activity in this range</b><span>New lead and deal changes will appear here.</span></div>}
        <button className="text-link" onClick={() => onNavigate("Leads")}>Manage leads →</button>
      </article>
    </section>

    <section className="dashboard-lower-grid">
      <article className="panel dashboard-detail">
        <p className="eyebrow">LEAD QUALITY</p><h2>Lead status</h2>
        {loading && !data ? <div className="dashboard-state">Loading lead status…</div> : <div className="status-breakdown">
          {Object.entries(data?.lead_status_counts || {}).map(([status, count]) => <div key={status}><span>{status.replace("_", " ")}</span><strong>{count}</strong></div>)}
        </div>}
      </article>
      <article className="panel dashboard-detail">
        <p className="eyebrow">CLOSED BUSINESS</p><h2>Won revenue</h2>
        {loading && !data ? <div className="dashboard-state">Loading closed revenue…</div> : <>
          <strong className="dashboard-revenue">{moneyRows(data?.won_revenue_by_currency)}</strong>
          <p className="muted">{data?.won_deals_count || 0} won opportunities · {data?.lost_deals_count || 0} lost</p>
        </>}
      </article>
    </section>

    <footer><span>© 2026 KRYPTA</span><span>BUILD SMARTER. OPERATE BETTER.</span><span>LIVE WORKSPACE DATA</span></footer>
  </section>;
}
