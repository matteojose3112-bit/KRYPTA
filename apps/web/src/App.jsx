import { useEffect, useState } from "react";

const groups = [
  { title: "WORKSPACE", items: [["Overview","◫"],["Leads","⌁"],["Sales pipeline","⇢"],["Customers","◎"]] },
  { title: "OPERATIONS", items: [["Inbox & follow-ups","↗"],["Support","◌"],["Quotes","▤"],["Campaigns","◈"]] },
  { title: "INTELLIGENCE", items: [["Analytics","⌁"],["Reports","▥"],["Automations","ϟ"],["Integrations","⛓"]] }
];
const metrics = [["Pipeline value","$284,500","+12.8%","↗"],["Open opportunities","48","+6.2%","◈"],["New leads","126","+18.4%","⌁"],["Win rate","32.6%","+4.1%","◎"]];
const activity = [["JM","Jordan Mitchell","moved a deal to Proposal","12 min ago","violet"],["AS","Avery Stone","added a new lead","38 min ago","blue"],["RK","Riley Kim","sent a follow-up email","1 hr ago","amber"],["TC","Taylor Chen","closed a support request","2 hrs ago","green"]];


function LeadsPage() {
  const [leads, setLeads] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "", company: "", source: "Website", notes: "" });

  async function loadLeads() {
    setLoading(true); setError("");
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (status !== "all") params.set("status", status);
      const response = await fetch(`/api/v1/leads?${params.toString()}`);
      if (!response.ok) throw new Error("Could not load leads. Check that the API is running and the database is migrated.");
      setLeads(await response.json());
    } catch (err) { setError(err.message || "Unable to load leads."); }
    finally { setLoading(false); }
  }
  useEffect(() => { loadLeads(); }, [search, status]);

  async function createLead(event) {
    event.preventDefault(); setSaving(true); setFormError("");
    try {
      const response = await fetch("/api/v1/leads", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(form) });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail?.[0]?.msg || body.detail || "Unable to create lead.");
      setForm({ first_name: "", last_name: "", email: "", company: "", source: "Website", notes: "" });
      setShowForm(false); await loadLeads();
    } catch (err) { setFormError(String(err.message || "Unable to create lead.")); }
    finally { setSaving(false); }
  }
  async function updateStatus(lead, nextStatus) {
    try {
      const response = await fetch(`/api/v1/leads/${lead.id}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status: nextStatus }) });
      if (!response.ok) throw new Error("Could not update this lead.");
      await loadLeads();
    } catch (err) { setError(err.message); }
  }
  async function removeLead(lead) {
    if (!window.confirm(`Delete ${lead.first_name} ${lead.last_name}?`)) return;
    try {
      const response = await fetch(`/api/v1/leads/${lead.id}`, { method: "DELETE" });
      if (!response.ok) throw new Error("Could not delete this lead.");
      await loadLeads();
    } catch (err) { setError(err.message); }
  }

  return <section className="leads-page">
    <div className="leads-heading"><div><p className="eyebrow">CUSTOMER RELATIONSHIP MANAGEMENT</p><h1>Leads</h1><p className="muted">Capture prospects, keep records current, and move opportunities forward.</p></div><button className="primary" onClick={() => { setShowForm(!showForm); setFormError(""); }}>＋ Add lead</button></div>
    {showForm && <form className="lead-form panel" onSubmit={createLead}>
      <div className="panel-head"><div><p className="eyebrow">NEW RECORD</p><h2>Create a lead</h2></div><button type="button" className="filter" onClick={() => setShowForm(false)}>Close ×</button></div>
      <div className="lead-form-grid">
        <label>First name<input required maxLength="80" value={form.first_name} onChange={e=>setForm({...form,first_name:e.target.value})} placeholder="Jordan"/></label>
        <label>Last name<input required maxLength="80" value={form.last_name} onChange={e=>setForm({...form,last_name:e.target.value})} placeholder="Mitchell"/></label>
        <label>Email<input required type="email" maxLength="254" value={form.email} onChange={e=>setForm({...form,email:e.target.value})} placeholder="jordan@company.com"/></label>
        <label>Company<input maxLength="160" value={form.company} onChange={e=>setForm({...form,company:e.target.value})} placeholder="Company name"/></label>
        <label>Lead source<select value={form.source} onChange={e=>setForm({...form,source:e.target.value})}><option>Website</option><option>Referral</option><option>LinkedIn</option><option>Campaign</option><option>Other</option></select></label>
        <label className="lead-notes">Notes<textarea maxLength="5000" value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})} placeholder="Context, needs, or next steps..."/></label>
      </div>
      {formError && <p className="form-error">{formError}</p>}
      <div className="form-actions"><button type="button" className="filter" onClick={()=>setShowForm(false)}>Cancel</button><button className="primary" type="submit" disabled={saving}>{saving?"Saving...":"Create lead"}</button></div>
    </form>}
    <div className="leads-toolbar"><div className="lead-count"><strong>{leads.length}</strong><span>leads in this view</span></div><div className="lead-filters"><input aria-label="Search leads" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search name, email, company..."/><select aria-label="Filter by status" value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All statuses</option><option value="new">New</option><option value="contacted">Contacted</option><option value="qualified">Qualified</option><option value="disqualified">Disqualified</option></select></div></div>
    {error && <div className="leads-error">{error} <button onClick={loadLeads}>Retry</button></div>}
    <div className="panel leads-table-wrap">
      {loading ? <div className="leads-state">Loading leads...</div> : leads.length === 0 ? <div className="leads-state"><b>No leads found</b><span>{search || status !== "all" ? "Try changing your search or filters." : "Create your first lead to start building your pipeline."}</span>{!search && status === "all" && <button className="text-link" onClick={()=>setShowForm(true)}>＋ Create your first lead</button>}</div> :
      <table className="leads-table"><thead><tr><th>CONTACT</th><th>COMPANY</th><th>SOURCE</th><th>STATUS</th><th>ADDED</th><th/></tr></thead><tbody>{leads.map(lead=><tr key={lead.id}><td><strong>{lead.first_name} {lead.last_name}</strong><small>{lead.email}</small></td><td>{lead.company || "—"}</td><td>{lead.source || "—"}</td><td><select className={`status-select status-${lead.status}`} aria-label={`Status for ${lead.first_name}`} value={lead.status} onChange={e=>updateStatus(lead,e.target.value)}><option value="new">New</option><option value="contacted">Contacted</option><option value="qualified">Qualified</option><option value="disqualified">Disqualified</option></select></td><td>{new Date(lead.created_at).toLocaleDateString()}</td><td><button className="delete-lead" aria-label={`Delete ${lead.first_name}`} onClick={()=>removeLead(lead)}>×</button></td></tr>)}</tbody></table>}
    </div>
    <p className="demo-note">Live records from your configured database · Changes are saved through the KRYPTA API</p>
  </section>;
}

export default function App() {
  const [active,setActive] = useState("Overview");
  const [api,setApi] = useState("checking");
  const today = new Intl.DateTimeFormat("en-US",{weekday:"long",month:"long",day:"numeric",year:"numeric"}).format(new Date()).toUpperCase();
  useEffect(() => {
    let mounted = true;
    fetch("/api/v1/health").then(r => r.ok ? r.json() : Promise.reject())
      .then(() => mounted && setApi("connected"))
      .catch(() => mounted && setApi("offline"));
    return () => { mounted = false; };
  }, []);
  return <div className="shell">
    <aside className="sidebar">
      <a className="brand" href="#"><span className="brand-mark">K</span><span className="brand-name">KRYPTA<span>.</span></span></a>
      <div className="workspace"><b>N</b><span><strong>Northstar Studio</strong><small>Workspace</small></span><i>⌄</i></div>
      <nav>{groups.map(group=><section className="nav-group" key={group.title}><h3>{group.title}</h3>{group.items.map(([label,icon])=><button key={label} className={active===label?"nav-link selected":"nav-link"} onClick={()=>setActive(label)}><span>{icon}</span>{label}{label==="Inbox & follow-ups"&&<em>4</em>}</button>)}</section>)}</nav>
      <div className="sidebar-bottom"><div className="brand-note"><b>✦</b><strong>Your command center.</strong><p>One clear view of the work moving your business forward.</p></div><div className="user-row"><b>MJ</b><span><strong>Workspace admin</strong><small>Admin account</small></span><i>···</i></div></div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="crumb">Workspace <span>/</span> <b>{active}</b></div><div className="top-actions"><span className={"api-status "+api}><i/>{api==="connected"?"API connected":api==="checking"?"Checking API":"API offline"}</span><button aria-label="Notifications" className="bell">♧</button><b className="user-avatar">MJ</b></div></header>
      <div className="page">{active === "Leads" ? <LeadsPage /> : <>
        <section className="welcome"><div><p className="eyebrow">{today} <i/></p><h1>Your business,<br/> in focus.</h1><p className="muted">Here's what's happening across your workspace.</p></div><button className="primary" onClick={()=>setActive("Leads")}><span>＋</span> Add new lead</button></section>
        <section className="metrics">{metrics.map(([label,value,change,icon])=><article className="metric" key={label}><div className="metric-label">{label}<i>{icon}</i></div><strong>{value}</strong><small><b>{change}</b> vs. previous period</small></article>)}</section>
        <section className="middle">
          <article className="panel pipeline"><div className="panel-head"><div><p className="eyebrow">REVENUE OVERVIEW</p><h2>Pipeline performance</h2></div><button className="filter">Last 30 days⌄</button></div><div className="chart-total"><strong>$284,500</strong><b>↗ 12.8%</b><small>total pipeline value</small></div><div className="chart-area"><div className="y-labels"><span>$300k</span><span>$200k</span><span>$100k</span><span>$0</span></div><svg viewBox="0 0 680 190" preserveAspectRatio="none" role="img" aria-label="Illustrative pipeline trend"><defs><linearGradient id="fill" x1="0" x2="0" y1="0" y2="1"><stop offset="0%" stopColor="#9a83ff" stopOpacity=".25"/><stop offset="100%" stopColor="#9a83ff" stopOpacity="0"/></linearGradient></defs>{[15,65,115,165].map(y=><line key={y} x1="0" x2="680" y1={y} y2={y} className="gridline"/>)}<path d="M0 142 C35 133 44 145 80 120 S132 110 160 120 S210 82 244 93 S291 105 326 74 S379 88 410 65 S455 74 490 49 S544 66 570 38 S630 52 680 17 L680 180 L0 180Z" fill="url(#fill)"/><path d="M0 142 C35 133 44 145 80 120 S132 110 160 120 S210 82 244 93 S291 105 326 74 S379 88 410 65 S455 74 490 49 S544 66 570 38 S630 52 680 17" className="trend"/><circle cx="680" cy="17" r="5" className="point"/></svg></div><div className="x-labels"><span>Nov 10</span><span>Nov 15</span><span>Nov 20</span><span>Nov 25</span><span>Nov 30</span><span>Dec 8</span></div><p className="demo-note">Illustrative preview data · connect your CRM to see live performance</p></article>
          <article className="panel activity"><div className="panel-head"><div><p className="eyebrow">WORKSPACE PULSE</p><h2>Recent activity</h2></div><button className="filter">···</button></div><div className="activity-list">{activity.map(([initials,name,action,time,color])=><div className="activity-row" key={name}><b className={"initials "+color}>{initials}</b><span><p><strong>{name}</strong> {action}</p><small>{time}</small></span></div>)}</div><button className="text-link" onClick={()=>setActive("Reports")}>View activity log →</button></article>
        </section>
        <section className="bottom"><article className="panel integrations"><div><p className="eyebrow">CONNECTED WORKSPACE</p><h2>Your tools. One system.</h2><p className="muted">Bring customer data and everyday workflows into one operating view.</p></div><div className="connectors"><div><b className="hub">●</b><span><strong>HubSpot</strong><small>CRM connection</small></span><em>Planned</em></div><div><b className="gmail">M</b><span><strong>Gmail</strong><small>Email workflows</small></span><em>Planned</em></div><div><b className="sheets">▦</b><span><strong>Google Sheets</strong><small>Reporting data</small></span><em>Planned</em></div></div></article><article className="panel automation"><b className="bolt">ϟ</b><div><p className="eyebrow">AUTOMATION ENGINE</p><h2>Make busywork disappear.</h2><p className="muted">Build connected workflows that keep your team moving. Automation controls are planned for a future release.</p><button className="text-link" onClick={()=>setActive("Automations")}>Explore automations →</button></div></article></section>
        <footer><span>© 2026 KRYPTA</span><span>BUILD SMARTER. OPERATE BETTER.</span><span>FOUNDATION PREVIEW · DEMO DATA</span></footer>
        </>}
      </div>
    </main>
  </div>;
}