import { useCallback, useEffect, useState } from "react";

async function analyticsFetch(path) {
  const headers = {};
  const token = sessionStorage.getItem("krypta_token");
  const workspace = sessionStorage.getItem("krypta_workspace");
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspace) headers["X-Workspace-ID"] = workspace;
  let response = await fetch(path, { headers, credentials: "include" });
  if (response.status === 401) {
    const refreshed = await fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" }).catch(() => null);
    if (refreshed?.ok) {
      const session = await refreshed.json();
      if (session.access_token) sessionStorage.setItem("krypta_token", session.access_token);
      response = await fetch(path, { headers: { ...headers, Authorization: `Bearer ${session.access_token}` }, credentials: "include" });
    }
  }
  if (!response.ok) {
    let detail = "Unable to load analytics.";
    try { detail = (await response.json()).detail || detail; } catch {}
    throw new Error(detail);
  }
  return response.json();
}

function number(value) {
  return Number(value || 0).toLocaleString();
}

function periodLabel(period) {
  return ({ "7d": "Last 7 days", "30d": "Last 30 days", "90d": "Last 90 days", "12m": "Last 12 months" })[period];
}

export default function AnalyticsPage({ workspaceId }) {
  const [period, setPeriod] = useState("30d");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try { setData(await analyticsFetch(`/api/v1/dashboard/analytics?period=${period}`)); }
    catch (err) { setError(err.message || "Unable to load analytics."); }
    finally { setLoading(false); }
  }, [period, workspaceId]);

  useEffect(() => { load(); }, [load]);

  const trend = data?.trend || [];
  const maxTrend = Math.max(1, ...trend.map(row => Math.max(row.leads_created, row.deals_created)));
  const totals = data?.totals;
  const funnelTotal = (data?.lead_funnel || []).reduce((sum, row) => sum + row.count, 0);

  return <section className="analytics-page">
    <div className="leads-heading">
      <div><p className="eyebrow">INTELLIGENCE / PERFORMANCE</p><h1>Analytics</h1><p className="muted">Understand acquisition, lead quality, and pipeline movement using saved workspace records.</p></div>
      <button className="filter" onClick={load} disabled={loading}>↻ Refresh</button>
    </div>
    <div className="analytics-toolbar">
      <span className="muted">Reporting window · {periodLabel(period)}</span>
      <select aria-label="Analytics reporting period" value={period} onChange={event => setPeriod(event.target.value)}>
        <option value="7d">Last 7 days</option><option value="30d">Last 30 days</option><option value="90d">Last 90 days</option><option value="12m">Last 12 months</option>
      </select>
    </div>
    {error && <div className="leads-error" role="alert">{error}<button onClick={load}>Try again</button></div>}
    <section className="metrics analytics-metrics" aria-live="polite">
      <article className="metric"><div className="metric-label">Leads created</div><strong>{loading && !data ? "…" : number(totals?.leads_created)}</strong><small>New prospects in this window</small></article>
      <article className="metric"><div className="metric-label">Deals created</div><strong>{loading && !data ? "…" : number(totals?.deals_created)}</strong><small>New opportunities in this window</small></article>
      <article className="metric"><div className="metric-label">Qualified leads</div><strong>{loading && !data ? "…" : number(totals?.qualified_leads)}</strong><small>Current status is qualified</small></article>
      <article className="metric"><div className="metric-label">Lead qualification</div><strong>{loading && !data ? "…" : funnelTotal ? `${(totals.qualified_leads / funnelTotal * 100).toFixed(1)}%` : "—"}</strong><small>Qualified / leads created in window</small></article>
    </section>

    <section className="analytics-grid">
      <article className="panel analytics-trend">
        <div className="panel-head"><div><p className="eyebrow">ACQUISITION TREND</p><h2>Leads and deals created</h2></div></div>
        {loading && !data ? <div className="dashboard-state">Loading trend data…</div> : trend.length ? <div className="analytics-bars">
          {trend.map(row => <div className="analytics-bar-row" key={row.bucket}>
            <span>{new Date(`${row.bucket}T12:00:00`).toLocaleDateString(undefined, { month: "short", day: "numeric" })}</span>
            <div className="analytics-bar-track"><i style={{ width: `${row.leads_created / maxTrend * 100}%` }} /></div>
            <b>{row.leads_created}</b>
            <div className="analytics-bar-track deal"><i style={{ width: `${row.deals_created / maxTrend * 100}%` }} /></div>
            <b>{row.deals_created}</b>
          </div>)}
          <div className="analytics-legend"><span><i/> Leads</span><span><i/> Deals</span></div>
        </div> : <div className="dashboard-state">No records in this reporting window.</div>}
      </article>

      <article className="panel">
        <div className="panel-head"><div><p className="eyebrow">LEAD QUALITY</p><h2>Current lead funnel</h2></div></div>
        {loading && !data ? <div className="dashboard-state">Loading funnel…</div> : <div className="analytics-funnel">
          {(data?.lead_funnel || []).map(row => <div className="analytics-funnel-row" key={row.status}>
            <div><span>{row.status.replace(/^./, value => value.toUpperCase())}</span><b>{number(row.count)}</b></div>
            <div className="analytics-funnel-track"><i style={{ width: `${funnelTotal ? row.count / funnelTotal * 100 : 0}%` }} /></div>
          </div>)}
          {!funnelTotal && <p className="muted">No leads have been created in this period.</p>}
        </div>}
      </article>

      <article className="panel">
        <div className="panel-head"><div><p className="eyebrow">CHANNEL PERFORMANCE</p><h2>Lead sources</h2></div></div>
        {loading && !data ? <div className="dashboard-state">Loading sources…</div> : data?.source_performance?.length ? <div className="analytics-table-wrap">
          <table className="analytics-table"><thead><tr><th>Source</th><th>Leads</th><th>Qualified</th><th>Rate</th></tr></thead><tbody>
            {data.source_performance.map(row => <tr key={row.source}><td>{row.source}</td><td>{number(row.leads)}</td><td>{number(row.qualified)}</td><td>{row.qualification_rate}%</td></tr>)}
          </tbody></table>
        </div> : <div className="dashboard-state">No source data for this period.</div>}
      </article>

      <article className="panel">
        <div className="panel-head"><div><p className="eyebrow">SALES EXECUTION</p><h2>Pipeline by stage</h2></div></div>
        {loading && !data ? <div className="dashboard-state">Loading pipeline…</div> : data?.deal_stages?.some(row => row.deal_count) ? <div className="analytics-stage-list">
          {data.deal_stages.map(row => <div className="analytics-stage-row" key={row.stage_id}><span>{row.stage}</span><b>{number(row.deal_count)}</b><small>{row.is_won ? "Won" : row.is_lost ? "Lost" : "Open"}</small></div>)}
        </div> : <div className="dashboard-state">No opportunities in this reporting window.</div>}
      </article>
    </section>
    <p className="analytics-disclaimer">Definitions: trends count record creation dates. Lead quality and source qualification use each lead’s current status, not historical status at the time of creation. Stage counts reflect each deal’s current stage. This page does not infer historical close dates.</p>
  </section>;
}
