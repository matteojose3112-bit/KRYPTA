import { useEffect, useState } from "react";

async function api(path) {
  const token = sessionStorage.getItem("krypta_token");
  const workspace = sessionStorage.getItem("krypta_workspace");
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspace) headers["X-Workspace-ID"] = workspace;
  const response = await fetch(path, { headers, credentials: "include" });
  if (!response.ok) {
    let message = "Unable to load customer history.";
    try { message = (await response.json()).detail || message; } catch {}
    throw new Error(message);
  }
  return response.json();
}

export default function CustomerTimelinePage({ workspaceId }) {
  const [leads, setLeads] = useState([]);
  const [selectedId, setSelectedId] = useState("");
  const [timeline, setTimeline] = useState(null);
  const [search, setSearch] = useState("");
  const [loading, setLoading] = useState(true);
  const [timelineLoading, setTimelineLoading] = useState(false);
  const [error, setError] = useState("");

  async function loadLeads() {
    setLoading(true);
    setError("");
    try {
      const params = new URLSearchParams({ limit: "100" });
      if (search.trim()) params.set("search", search.trim());
      const rows = await api(`/api/v1/leads?${params.toString()}`);
      setLeads(rows);
      if (!rows.some(row => row.id === selectedId)) setSelectedId(rows[0]?.id || "");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loadTimeline(id) {
    if (!id) { setTimeline(null); return; }
    setTimelineLoading(true);
    setError("");
    try {
      setTimeline(await api(`/api/v1/customers/leads/${id}/timeline`));
    } catch (err) {
      setError(err.message);
      setTimeline(null);
    } finally {
      setTimelineLoading(false);
    }
  }

  useEffect(() => { loadLeads(); }, [workspaceId, search]);
  useEffect(() => { loadTimeline(selectedId); }, [workspaceId, selectedId]);

  const active = leads.find(lead => lead.id === selectedId);
  const counts = timeline?.counts || {};
  return <section className="customer-timeline-page">
    <div className="leads-heading">
      <div><p className="eyebrow">CUSTOMER OPERATIONS</p><h1>Customer timeline</h1>
        <p className="muted">A chronological view of linked CRM work and outbound communication.</p></div>
      <button className="filter" onClick={() => { loadLeads(); if (selectedId) loadTimeline(selectedId); }}>Refresh</button>
    </div>
    {error && <div className="form-error" role="alert">{error}</div>}
    <div className="customer-timeline-layout">
      <aside className="panel customer-picker">
        <div className="panel-head"><div><p className="eyebrow">CUSTOMERS</p><h2>Lead records</h2></div><span>{leads.length}</span></div>
        <input aria-label="Search customers" className="ticket-search" value={search}
          onChange={event => setSearch(event.target.value)} placeholder="Search name, email or company"/>
        {loading ? <div className="leads-state">Loading customers…</div> :
          leads.length === 0 ? <div className="leads-state"><b>No customers found</b><span>Create a lead or change the search.</span></div> :
          <div className="customer-picker-list">{leads.map(lead =>
            <button key={lead.id} className={selectedId === lead.id ? "customer-picker-row active" : "customer-picker-row"}
              onClick={() => setSelectedId(lead.id)}>
              <span><strong>{lead.first_name} {lead.last_name}</strong><small>{lead.company || lead.email}</small></span>
              <em>{lead.status}</em>
            </button>)}</div>}
      </aside>
      <article className="panel customer-history">
        {active && <div className="customer-history-heading">
          <div><p className="eyebrow">CUSTOMER RECORD</p><h2>{active.first_name} {active.last_name}</h2>
            <p className="muted">{active.email}{active.company ? ` · ${active.company}` : ""}</p>
            {(timeline?.customer?.company_record || timeline?.customer?.contact) && <p className="muted">Linked company: {timeline.customer.company_record?.name || "—"} · Contact: {timeline.customer.contact?.name || "—"}</p>}</div>
          <span className="connection-pill connected">{active.status}</span>
        </div>}
        {timeline && <div className="customer-history-counts">
          <span><b>{counts.activities || 0}</b> activity events</span><span><b>{counts.deals || 0}</b> deals</span>
          <span><b>{counts.quotes || 0}</b> quotes</span><span><b>{counts.campaigns || 0}</b> campaigns</span><span><b>{counts.tickets || 0}</b> tickets</span>
          <span><b>{counts.emails || 0}</b> emails</span><span><b>{counts.companies || 0}</b> companies</span><span><b>{counts.contacts || 0}</b> contacts</span>
        </div>}
        {timelineLoading ? <div className="leads-state">Loading customer history…</div> :
          !active ? <div className="leads-state"><b>Select a customer</b><span>Choose a lead record to inspect its linked history.</span></div> :
          timeline?.items?.length ? <div className="customer-timeline-events">{timeline.items.map(item =>
            <div className="customer-timeline-event" key={item.type + item.id}>
              <span className={"timeline-event-marker " + item.type}></span>
              <div><div className="timeline-event-heading"><strong>{item.title}</strong><small>{new Date(item.occurred_at).toLocaleString()}</small></div>
                <p>{item.summary}</p><div className="timeline-event-meta"><span>{item.type.replaceAll("_", " ")}</span>
                  {item.status && <em>{item.status}</em>}</div></div>
            </div>)}</div> :
          <div className="leads-state"><b>No history yet</b><span>Linked activities, ticket notes and outbound email metadata will appear here.</span></div>}
        <p className="customer-timeline-note">Email entries show recipient, subject and send status only. Message bodies are not stored in the timeline. Records are linked by lead relationships or exact email address within this workspace.</p>
      </article>
    </div>
  </section>;
}
