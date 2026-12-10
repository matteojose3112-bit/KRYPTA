import { useEffect, useMemo, useState } from "react";
import DashboardPage from "./DashboardPage.jsx";
import SecurityPage from "./SecurityPage.jsx";
import GmailPage from "./GmailPage.jsx";
import AnalyticsPage from "./AnalyticsPage.jsx";
import CustomerOpsPage from "./CustomerOpsPage.jsx";
import QuotesPage from "./QuotesPage.jsx";
import CampaignsPage from "./CampaignsPage.jsx";
import CustomerTimelinePage from "./CustomerTimelinePage.jsx";
import CompaniesPage from "./CompaniesPage.jsx";

const groups = [
  { title: "WORKSPACE", items: [["Overview","◫"],["Leads","⌁"],["Companies & contacts","▦"],["Sales pipeline","⇢"],["Team & access","◎"],["Account security","⛨"]] },
  { title: "OPERATIONS", items: [["Gmail","✉"],["Inbox & follow-ups","↗"],["Support","◌"],["Quotes","▤"],["Campaigns","◈"],["Customer timeline","◷"]] },
  { title: "INTELLIGENCE", items: [["Analytics","⌁"],["Reports","▥"],["Automations","ϟ"],["Integrations","⛓"]] }
];

let refreshInFlight = null;
async function refreshAccessToken() {
  if (!refreshInFlight) {
    refreshInFlight = fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" })
      .then(async response => {
        if (!response.ok) return false;
        const data = await response.json();
        if (data.access_token) sessionStorage.setItem("krypta_token", data.access_token);
        return Boolean(data.access_token);
      })
      .catch(() => false)
      .finally(() => { refreshInFlight = null; });
  }
  return refreshInFlight;
}

async function apiFetch(path, options = {}) {
  const send = () => {
    const token = sessionStorage.getItem("krypta_token");
    const workspace = sessionStorage.getItem("krypta_workspace");
    const headers = { ...(options.headers || {}) };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (workspace) headers["X-Workspace-ID"] = workspace;
    if (options.body && !headers["Content-Type"]) headers["Content-Type"] = "application/json";
    return fetch(path, { ...options, headers, credentials: "include" });
  };
  let response = await send();
  if (response.status === 401 && !path.includes("/auth/refresh") && !path.includes("/auth/login")) {
    if (await refreshAccessToken()) response = await send();
  }
  return response;
}
async function responseError(response, fallback) {
  let body = {};
  try { body = await response.json(); } catch {}
  const detail = body.detail;
  throw new Error(Array.isArray(detail) ? detail.map(x => x.msg).join(", ") : detail || fallback);
}

function AuthPage({ onAuthenticated }) {
  const params = new URLSearchParams(window.location.search);
  const incomingAction = params.get("auth");
  const incomingToken = params.get("token") || "";
  const [mode, setMode] = useState(incomingAction === "reset-password" ? "reset" : "login");
  const [form, setForm] = useState({ email: "", password: "", full_name: "", workspace_name: "", new_password: "" });
  const [recoveryToken, setRecoveryToken] = useState(incomingToken);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    if (incomingAction !== "verify" || !incomingToken) return;
    let active = true;
    fetch("/api/v1/auth/verify-email", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ token: incomingToken }) })
      .then(async response => {
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Verification link is invalid or expired.");
        if (active) { setNotice(data.message); setMode("login"); window.history.replaceState({}, "", window.location.pathname); }
      }).catch(err => { if (active) { setError(err.message); setMode("login"); window.history.replaceState({}, "", window.location.pathname); } });
    return () => { active = false; };
  }, []);

  async function submit(event) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      let path = "/api/v1/auth/login";
      let payload = { email: form.email, password: form.password };
      if (mode === "register") { path = "/api/v1/auth/register"; payload = { email: form.email, password: form.password, full_name: form.full_name, workspace_name: form.workspace_name }; }
      if (mode === "forgot") { path = "/api/v1/auth/forgot-password"; payload = { email: form.email }; }
      if (mode === "reset") { path = "/api/v1/auth/reset-password"; payload = { token: recoveryToken, new_password: form.new_password }; }
      const response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload), credentials: "include" });
      const data = await response.json();
      if (!response.ok) throw new Error(Array.isArray(data.detail) ? data.detail.map(x => x.msg).join(", ") : data.detail || "Unable to continue.");
      if (mode === "login" || mode === "register") {
        if (data.access_token) onAuthenticated(data);
        else { setNotice("Your account has been created. Check your inbox to verify your email before signing in."); setMode("login"); }
      } else {
        setNotice(data.message || "If an account matches that email, instructions will be sent.");
        if (mode === "reset") { setMode("login"); setRecoveryToken(""); window.history.replaceState({}, "", window.location.pathname); }
      }
    } catch (err) { setError(err.message || "Unable to continue."); }
    finally { setBusy(false); }
  }

  async function resendVerification() {
    setBusy(true); setError(""); setNotice("");
    try {
      const response = await fetch("/api/v1/auth/resend-verification", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email: form.email }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Unable to resend verification.");
      setNotice(data.message);
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  const title = mode === "login" ? "Welcome back." : mode === "register" ? "Build your workspace." : mode === "forgot" ? "Reset your password." : "Choose a new password.";
  return <main className="auth-shell">
    <section className="auth-card">
      <a className="brand auth-brand" href="#"><span className="brand-mark">K</span><span className="brand-name">KRYPTA<span>.</span></span></a>
      <p className="eyebrow">BUSINESS OPERATIONS PLATFORM</p>
      <h1>{title}</h1>
      <p className="muted">{mode === "login" ? "Sign in to pick up where your business left off." : mode === "register" ? "Create your account and launch your first secure workspace." : mode === "forgot" ? "We’ll send a secure, time-limited recovery link if the account exists." : "Your new password must be at least 10 characters."}</p>
      <form onSubmit={submit} className="auth-form">
        {mode === "register" && <>
          <label>Full name<input required minLength="2" maxLength="120" value={form.full_name} onChange={e=>setForm({...form,full_name:e.target.value})} placeholder="Your name"/></label>
          <label>Workspace name<input required minLength="2" maxLength="120" value={form.workspace_name} onChange={e=>setForm({...form,workspace_name:e.target.value})} placeholder="Your company or team"/></label>
        </>}
        {(mode !== "reset") && <label>Email address<input required type="email" value={form.email} onChange={e=>setForm({...form,email:e.target.value})} placeholder="you@company.com"/></label>}
        {mode === "login" || mode === "register" ? <label>Password<input required type="password" minLength={mode === "register" ? 10 : 1} maxLength="128" value={form.password} onChange={e=>setForm({...form,password:e.target.value})} placeholder={mode === "register" ? "At least 10 characters" : "Your password"}/></label> : null}
        {mode === "reset" && <label>New password<input required type="password" minLength="10" maxLength="128" value={form.new_password} onChange={e=>setForm({...form,new_password:e.target.value})} placeholder="At least 10 characters"/></label>}
        {error && <p className="form-error" role="alert">{error}</p>}
        {notice && <p className="success-note" role="status">{notice}</p>}
        <button className="primary auth-submit" disabled={busy}>{busy ? "Please wait..." : mode === "login" ? "Sign in" : mode === "register" ? "Create account" : mode === "forgot" ? "Send recovery link" : "Update password"}</button>
      </form>
      {mode === "login" && <div className="auth-secondary-actions"><button onClick={()=>{setMode("forgot");setError("");setNotice("");}}>Forgot password?</button><button onClick={resendVerification} disabled={busy || !form.email}>Resend verification email</button></div>}
      <p className="auth-switch">{mode === "login" ? "New to KRYPTA?" : "Remembered your password?"} <button onClick={()=>{setMode(mode === "login" ? "register" : "login");setError("");setNotice("");}}>{mode === "login" ? "Create an account" : "Back to sign in"}</button></p>
      <small className="auth-foot">Your workspace data is isolated from other organizations.</small>
    </section>
  </main>;
}

function LeadsPage({ workspaceId }) {
  const [leads, setLeads] = useState([]);
  const [members, setMembers] = useState([]);
  const [campaigns, setCampaigns] = useState([]);
  const [companies, setCompanies] = useState([]);
  const [contacts, setContacts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [showForm, setShowForm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState("");
  const [selectedHistory, setSelectedHistory] = useState(null);
  const [history, setHistory] = useState([]);
  const [form, setForm] = useState({ first_name: "", last_name: "", email: "", company: "", company_id: "", contact_id: "", source: "Website", notes: "", assigned_to_user_id: "", campaign_id: "" });

  async function loadLeads() {
    setLoading(true); setError("");
    try {
      const params = new URLSearchParams();
      if (search.trim()) params.set("search", search.trim());
      if (status !== "all") params.set("status", status);
      const response = await apiFetch(`/api/v1/leads?${params.toString()}`);
      if (!response.ok) await responseError(response, "Could not load leads.");
      setLeads(await response.json());
    } catch (err) { setError(err.message || "Unable to load leads."); }
    finally { setLoading(false); }
  }
  async function loadCampaigns() {
    const response = await apiFetch("/api/v1/campaigns");
    if (response.ok) setCampaigns(await response.json());
  }
  async function loadCustomerRecords() {
    const [companyResponse, contactResponse] = await Promise.all([
      apiFetch("/api/v1/companies?limit=250"), apiFetch("/api/v1/contacts?limit=250")
    ]);
    if (companyResponse.ok) setCompanies(await companyResponse.json());
    if (contactResponse.ok) setContacts(await contactResponse.json());
  }
  async function loadMembers() {
    if (!workspaceId) return;
    const response = await apiFetch(`/api/v1/workspaces/${workspaceId}/members`);
    if (response.ok) setMembers(await response.json());
  }
  useEffect(() => { loadLeads(); }, [search, status, workspaceId]);
  useEffect(() => { loadMembers(); loadCampaigns(); loadCustomerRecords(); }, [workspaceId]);

  async function createLead(event) {
    event.preventDefault(); setSaving(true); setFormError("");
    try {
      const payload = { ...form, assigned_to_user_id: form.assigned_to_user_id || null, campaign_id: form.campaign_id || null, company_id: form.company_id || null, contact_id: form.contact_id || null };
      const response = await apiFetch("/api/v1/leads", { method: "POST", body: JSON.stringify(payload) });
      if (!response.ok) await responseError(response, "Unable to create lead.");
      setForm({ first_name: "", last_name: "", email: "", company: "", company_id: "", contact_id: "", source: "Website", notes: "", assigned_to_user_id: "", campaign_id: "" });
      setShowForm(false); await loadLeads();
    } catch (err) { setFormError(err.message || "Unable to create lead."); }
    finally { setSaving(false); }
  }
  async function updateLead(lead, patch) {
    try {
      const response = await apiFetch(`/api/v1/leads/${lead.id}`, { method: "PATCH", body: JSON.stringify(patch) });
      if (!response.ok) await responseError(response, "Could not update this lead.");
      await loadLeads();
    } catch (err) { setError(err.message); }
  }
  async function removeLead(lead) {
    if (!window.confirm(`Delete ${lead.first_name} ${lead.last_name}?`)) return;
    try {
      const response = await apiFetch(`/api/v1/leads/${lead.id}`, { method: "DELETE" });
      if (!response.ok) await responseError(response, "Could not delete this lead.");
      await loadLeads();
    } catch (err) { setError(err.message); }
  }
  async function showActivity(lead) {
    setSelectedHistory(lead); setHistory([]);
    const response = await apiFetch(`/api/v1/activity/leads/${lead.id}`);
    if (response.ok) setHistory(await response.json());
  }

  return <section className="leads-page">
    <div className="leads-heading"><div><p className="eyebrow">CUSTOMER RELATIONSHIP MANAGEMENT</p><h1>Leads</h1><p className="muted">Capture prospects, assign ownership, and keep every interaction traceable.</p></div><button className="primary" onClick={() => { setShowForm(!showForm); setFormError(""); }}>＋ Add lead</button></div>
    {showForm && <form className="lead-form panel" onSubmit={createLead}>
      <div className="panel-head"><div><p className="eyebrow">NEW RECORD</p><h2>Create a lead</h2></div><button type="button" className="filter" onClick={() => setShowForm(false)}>Close ×</button></div>
      <div className="lead-form-grid">
        <label>First name<input required maxLength="80" value={form.first_name} onChange={e=>setForm({...form,first_name:e.target.value})} placeholder="Jordan"/></label>
        <label>Last name<input required maxLength="80" value={form.last_name} onChange={e=>setForm({...form,last_name:e.target.value})} placeholder="Mitchell"/></label>
        <label>Email<input required type="email" maxLength="254" value={form.email} onChange={e=>setForm({...form,email:e.target.value})} placeholder="jordan@company.com"/></label>
        <label>Company<input maxLength="160" value={form.company} onChange={e=>setForm({...form,company:e.target.value})} placeholder="Company name"/></label>
        <label>Company record<select value={form.company_id} onChange={e=>setForm({...form,company_id:e.target.value,contact_id:contacts.some(c=>c.id===form.contact_id&&c.company_id!==e.target.value)?"":form.contact_id})}><option value="">No linked company</option>{companies.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label>Contact record<select value={form.contact_id} onChange={e=>{const contact=contacts.find(c=>c.id===e.target.value);setForm({...form,contact_id:e.target.value,company_id:contact?.company_id||""});}}><option value="">No linked contact</option>{contacts.filter(c=>!form.company_id||c.company_id===form.company_id).map(c=><option key={c.id} value={c.id}>{c.first_name} {c.last_name} · {c.email}</option>)}</select></label>
        <label>Lead source<select value={form.source} onChange={e=>setForm({...form,source:e.target.value})}><option>Website</option><option>Referral</option><option>LinkedIn</option><option>Campaign</option><option>Other</option></select></label>
        <label>Campaign attribution<select value={form.campaign_id} onChange={e=>setForm({...form,campaign_id:e.target.value})}><option value="">Unattributed</option>{campaigns.map(c=><option key={c.id} value={c.id}>{c.name} · {c.source||c.channel}</option>)}</select></label>
        <label>Assign to<select value={form.assigned_to_user_id} onChange={e=>setForm({...form,assigned_to_user_id:e.target.value})}><option value="">Unassigned</option>{members.map(m=><option key={m.user.id} value={m.user.id}>{m.user.full_name}</option>)}</select></label>
        <label className="lead-notes">Notes<textarea maxLength="5000" value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})} placeholder="Context, needs, or next steps..."/></label>
      </div>
      {formError && <p className="form-error">{formError}</p>}
      <div className="form-actions"><button type="button" className="filter" onClick={()=>setShowForm(false)}>Cancel</button><button className="primary" type="submit" disabled={saving}>{saving?"Saving...":"Create lead"}</button></div>
    </form>}
    <div className="leads-toolbar"><div className="lead-count"><strong>{leads.length}</strong><span>leads in this view</span></div><div className="lead-filters"><input aria-label="Search leads" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search name, email, company..."/><select aria-label="Filter by status" value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All statuses</option><option value="new">New</option><option value="contacted">Contacted</option><option value="qualified">Qualified</option><option value="disqualified">Disqualified</option></select></div></div>
    {error && <div className="leads-error">{error} <button onClick={loadLeads}>Retry</button></div>}
    <div className="panel leads-table-wrap">
      {loading ? <div className="leads-state">Loading leads...</div> : leads.length === 0 ? <div className="leads-state"><b>No leads found</b><span>{search || status !== "all" ? "Try changing your search or filters." : "Create your first lead to start building your pipeline."}</span>{!search && status === "all" && <button className="text-link" onClick={()=>setShowForm(true)}>＋ Create your first lead</button>}</div> :
      <table className="leads-table"><thead><tr><th>CONTACT</th><th>COMPANY</th><th>CAMPAIGN</th><th>OWNER</th><th>STATUS</th><th>ADDED</th><th>HISTORY</th><th/></tr></thead><tbody>{leads.map(lead=><tr key={lead.id}><td><strong>{lead.first_name} {lead.last_name}</strong><small>{lead.email}</small></td><td>{companies.find(c=>c.id===lead.company_id)?.name || lead.company || "—"}</td><td><select className="owner-select" aria-label={`Campaign attribution for ${lead.first_name}`} value={lead.campaign_id || ""} onChange={e=>updateLead(lead,{campaign_id:e.target.value || null})}><option value="">Unattributed</option>{campaigns.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></td><td><select className="owner-select" aria-label={`Owner for ${lead.first_name}`} value={lead.assigned_to_user_id || ""} onChange={e=>updateLead(lead,{assigned_to_user_id:e.target.value || null})}><option value="">Unassigned</option>{members.map(m=><option key={m.user.id} value={m.user.id}>{m.user.full_name}</option>)}</select></td><td><select className={`status-select status-${lead.status}`} aria-label={`Status for ${lead.first_name}`} value={lead.status} onChange={e=>updateLead(lead,{status:e.target.value})}><option value="new">New</option><option value="contacted">Contacted</option><option value="qualified">Qualified</option><option value="disqualified">Disqualified</option></select></td><td>{new Date(lead.created_at).toLocaleDateString()}</td><td><button className="filter" onClick={()=>showActivity(lead)}>View</button></td><td><button className="delete-lead" aria-label={`Delete ${lead.first_name}`} onClick={()=>removeLead(lead)}>×</button></td></tr>)}</tbody></table>}
    </div>
    {selectedHistory && <div className="panel history-panel"><div className="panel-head"><div><p className="eyebrow">AUDIT TRAIL</p><h2>{selectedHistory.first_name} {selectedHistory.last_name}</h2></div><button className="filter" onClick={()=>setSelectedHistory(null)}>Close ×</button></div>{history.length ? history.map(item=><div className="history-item" key={item.id}><b>{item.summary}</b><small>{item.action} · {new Date(item.created_at).toLocaleString()}</small></div>) : <p className="muted">No activity recorded yet.</p>}</div>}
    <p className="demo-note">Workspace-scoped live records · Ownership and changes are recorded in the activity history.</p>
  </section>;
}

function PipelinePage({ workspaceId }) {
  const [stages, setStages] = useState([]);
  const [deals, setDeals] = useState([]);
  const [leads, setLeads] = useState([]);
  const [members, setMembers] = useState([]);
  const [companies, setCompanies] = useState([]);
  const [contacts, setContacts] = useState([]);
  const [showForm, setShowForm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ title: "", amount: "", currency: "USD", stage_id: "", lead_id: "", company_id: "", contact_id: "", owner_user_id: "", expected_close_date: "", notes: "" });

  async function load() {
    setError("");
    try {
      const [s,d,l,m,c,ct] = await Promise.all([
        apiFetch("/api/v1/pipeline/stages"), apiFetch("/api/v1/deals"),
        apiFetch("/api/v1/leads?limit=100"), apiFetch(`/api/v1/workspaces/${workspaceId}/members`),
        apiFetch("/api/v1/companies?limit=250"), apiFetch("/api/v1/contacts?limit=250")
      ]);
      for (const response of [s,d,l,m,c,ct]) if (!response.ok) await responseError(response,"Unable to load pipeline.");
      const [stageData,dealData,leadData,memberData,companyData,contactData] = await Promise.all([s.json(),d.json(),l.json(),m.json(),c.json(),ct.json()]);
      setStages(stageData); setDeals(dealData); setLeads(leadData); setMembers(memberData); setCompanies(companyData); setContacts(contactData);
      setForm(current=>({...current,stage_id:current.stage_id || stageData[0]?.id || ""}));
    } catch(err) { setError(err.message); }
  }
  useEffect(()=>{load();},[workspaceId]);
  async function createDeal(event) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const payload = {...form, amount: form.amount || "0", stage_id: form.stage_id,
        lead_id: form.lead_id || null, company_id: form.company_id || null, contact_id: form.contact_id || null, owner_user_id: form.owner_user_id || null,
        expected_close_date: form.expected_close_date || null};
      const response = await apiFetch("/api/v1/deals",{method:"POST",body:JSON.stringify(payload)});
      if(!response.ok) await responseError(response,"Unable to create deal.");
      setShowForm(false); setForm({...form,title:"",amount:"",lead_id:"",company_id:"",contact_id:"",owner_user_id:"",expected_close_date:"",notes:""}); await load();
    } catch(err){setError(err.message);}
    finally{setBusy(false);}
  }
  async function moveDeal(deal, stage_id) {
    try {
      const response=await apiFetch(`/api/v1/deals/${deal.id}`,{method:"PATCH",body:JSON.stringify({stage_id})});
      if(!response.ok) await responseError(response,"Unable to move deal.");
      await load();
    } catch(err){setError(err.message);}
  }
  async function removeDeal(deal) {
    if(!window.confirm(`Delete deal “${deal.title}”?`)) return;
    const response=await apiFetch(`/api/v1/deals/${deal.id}`,{method:"DELETE"});
    if(!response.ok){setError("Unable to delete deal.");return;} await load();
  }
  const total = useMemo(()=>deals.reduce((sum,d)=>sum+Number(d.amount),0),[deals]);
  return <section className="pipeline-page">
    <div className="leads-heading"><div><p className="eyebrow">REVENUE EXECUTION</p><h1>Sales pipeline</h1><p className="muted">Track opportunities from qualification through close.</p></div><button className="primary" onClick={()=>setShowForm(!showForm)}>＋ Add deal</button></div>
    <div className="pipeline-summary"><div className="panel"><small>OPEN DEALS</small><strong>{deals.filter(d=>!stages.find(s=>s.id===d.stage_id)?.is_won&&!stages.find(s=>s.id===d.stage_id)?.is_lost).length}</strong></div><div className="panel"><small>TOTAL DEAL VALUE</small><strong>{total.toLocaleString("en-US",{style:"currency",currency:"USD",maximumFractionDigits:0})}</strong></div><div className="panel"><small>PIPELINE STAGES</small><strong>{stages.length}</strong></div></div>
    {showForm && <form className="lead-form panel" onSubmit={createDeal}><div className="panel-head"><h2>Create opportunity</h2><button type="button" className="filter" onClick={()=>setShowForm(false)}>Close ×</button></div><div className="lead-form-grid">
      <label>Deal name<input required minLength="2" maxLength="180" value={form.title} onChange={e=>setForm({...form,title:e.target.value})} placeholder="Annual service agreement"/></label>
      <label>Value<input required type="number" min="0" step="0.01" value={form.amount} onChange={e=>setForm({...form,amount:e.target.value})} placeholder="15000"/></label>
      <label>Currency<select value={form.currency} onChange={e=>setForm({...form,currency:e.target.value})}><option>USD</option><option>EUR</option><option>GBP</option><option>CAD</option><option>COP</option></select></label>
      <label>Stage<select required value={form.stage_id} onChange={e=>setForm({...form,stage_id:e.target.value})}>{stages.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
      <label>Related lead<select value={form.lead_id} onChange={e=>{const lead=leads.find(l=>l.id===e.target.value);setForm({...form,lead_id:e.target.value,company_id:lead?(lead.company_id||""):form.company_id,contact_id:lead?(lead.contact_id||""):form.contact_id});}}><option value="">No linked lead</option>{leads.map(l=><option key={l.id} value={l.id}>{l.first_name} {l.last_name}</option>)}</select></label>
      <label>Company record<select value={form.company_id} onChange={e=>setForm({...form,company_id:e.target.value,contact_id:contacts.some(c=>c.id===form.contact_id&&c.company_id!==e.target.value)?"":form.contact_id})}><option value="">No linked company</option>{companies.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label>Contact record<select value={form.contact_id} onChange={e=>{const contact=contacts.find(c=>c.id===e.target.value);setForm({...form,contact_id:e.target.value,company_id:contact?.company_id||form.company_id});}}><option value="">No linked contact</option>{contacts.filter(c=>!form.company_id||c.company_id===form.company_id).map(c=><option key={c.id} value={c.id}>{c.first_name} {c.last_name} · {c.email}</option>)}</select></label>
      <label>Owner<select value={form.owner_user_id} onChange={e=>setForm({...form,owner_user_id:e.target.value})}><option value="">Unassigned</option>{members.map(m=><option key={m.user.id} value={m.user.id}>{m.user.full_name}</option>)}</select></label>
      <label>Expected close<input type="date" value={form.expected_close_date} onChange={e=>setForm({...form,expected_close_date:e.target.value})}/></label>
      <label className="lead-notes">Notes<textarea maxLength="5000" value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})}/></label>
    </div><div className="form-actions"><button type="button" className="filter" onClick={()=>setShowForm(false)}>Cancel</button><button className="primary" disabled={busy}>{busy?"Saving...":"Create deal"}</button></div></form>}
    {error&&<div className="leads-error">{error}</div>}
    <div className="kanban">{stages.map(stage=><section className="kanban-column" key={stage.id}><div className="kanban-head"><span>{stage.name}</span><b>{deals.filter(d=>d.stage_id===stage.id).length}</b></div><small className="stage-probability">{stage.probability}% probability</small>
      {deals.filter(d=>d.stage_id===stage.id).map(deal=><article className="deal-card panel" key={deal.id}><div className="deal-card-head"><strong>{deal.title}</strong><button className="delete-lead" onClick={()=>removeDeal(deal)}>×</button></div><b className="deal-amount">{Number(deal.amount).toLocaleString("en-US",{style:"currency",currency:deal.currency,maximumFractionDigits:0})}</b><small>{companies.find(c=>c.id===deal.company_id)?.name || (deal.expected_close_date?new Date(deal.expected_close_date+"T00:00:00").toLocaleDateString():"No company linked")}</small><select aria-label={`Move ${deal.title} to stage`} value={deal.stage_id} onChange={e=>moveDeal(deal,e.target.value)}>{stages.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></article>)}
      {deals.filter(d=>d.stage_id===stage.id).length===0&&<p className="empty-stage">No opportunities yet</p>}
    </section>)}</div>
  </section>;
}

function TeamPage({ workspace, onWorkspaceCreated, user }) {
  const [members,setMembers]=useState([]);
  const [email,setEmail]=useState("");
  const [role,setRole]=useState("member");
  const [workspaceName,setWorkspaceName]=useState("");
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const [busy,setBusy]=useState(false);
  async function load(){const r=await apiFetch(`/api/v1/workspaces/${workspace.id}/members`);if(r.ok)setMembers(await r.json());}
  useEffect(()=>{if(workspace?.id)load();},[workspace?.id]);
  async function addMember(e){e.preventDefault();setBusy(true);setError("");setNotice("");try{const r=await apiFetch(`/api/v1/workspaces/${workspace.id}/members`,{method:"POST",body:JSON.stringify({email,role})});if(!r.ok)await responseError(r,"Unable to add member.");setEmail("");setNotice("Member added.");await load();}catch(err){setError(err.message);}finally{setBusy(false);}}
  async function updateRole(member,next){const r=await apiFetch(`/api/v1/workspaces/${workspace.id}/members/${member.user.id}`,{method:"PATCH",body:JSON.stringify({role:next})});if(!r.ok){setError("Unable to update member role.");return;}await load();}
  async function remove(member){if(!window.confirm(`Remove ${member.user.full_name} from this workspace?`))return;const r=await apiFetch(`/api/v1/workspaces/${workspace.id}/members/${member.user.id}`,{method:"DELETE"});if(!r.ok){setError("Unable to remove member.");return;}await load();}
  async function createWorkspace(e){e.preventDefault();setBusy(true);setError("");try{const r=await apiFetch("/api/v1/workspaces",{method:"POST",body:JSON.stringify({name:workspaceName})});if(!r.ok)await responseError(r,"Unable to create workspace.");const w=await r.json();setWorkspaceName("");await onWorkspaceCreated(w);}catch(err){setError(err.message);}finally{setBusy(false);}}
  const canManage = workspace.role === "owner" || workspace.role === "admin";
  const canGrantAdmin = workspace.role === "owner";
  return <section className="team-page"><div className="leads-heading"><div><p className="eyebrow">WORKSPACE ADMINISTRATION</p><h1>Team & access</h1><p className="muted">Manage membership and control who can change workspace data.</p></div></div>
    {error&&<div className="leads-error">{error}</div>}{notice&&<p className="success-note">{notice}</p>}
    <div className="panel team-panel"><div className="panel-head"><div><p className="eyebrow">CURRENT WORKSPACE</p><h2>{workspace.name}</h2></div><span className="role-pill">{workspace.role}</span></div>
      {canManage ? <form className="invite-form" onSubmit={addMember}><label>Invite an existing KRYPTA user<input type="email" required value={email} onChange={e=>setEmail(e.target.value)} placeholder="teammate@company.com"/></label><label>Role<select value={role} onChange={e=>setRole(e.target.value)}><option value="member">Member — can edit CRM</option><option value="viewer">Viewer — read only</option>{canGrantAdmin&&<option value="admin">Admin — manage team</option>}</select></label><button className="primary" disabled={busy}>Add member</button></form> : <p className="muted">Your role is read-only for team administration. Ask a workspace owner or admin for access changes.</p>}
      <div className="member-list">{members.map(m=><div className="member-row" key={m.user.id}><b className="user-avatar">{m.user.full_name.split(" ").map(x=>x[0]).slice(0,2).join("").toUpperCase()}</b><span><strong>{m.user.full_name}</strong><small>{m.user.email}</small></span>{m.role==="owner"?<span className="role-pill">Owner</span>:<><select value={m.role} onChange={e=>updateRole(m,e.target.value)} disabled={!canManage||m.role==="admin"&&!canGrantAdmin}><option value="admin">Admin</option><option value="member">Member</option><option value="viewer">Viewer</option></select>{canManage&&!(workspace.role==="admin"&&m.role==="admin")&&<button className="filter" onClick={()=>remove(m)}>Remove</button>}</>}</div>)}</div>
    </div>
    <div className="panel team-panel workspace-create"><p className="eyebrow">MULTI-WORKSPACE</p><h2>Create another workspace</h2><p className="muted">Keep client or business operations separated under your account.</p><form className="invite-form" onSubmit={createWorkspace}><label>Workspace name<input required minLength="2" maxLength="120" value={workspaceName} onChange={e=>setWorkspaceName(e.target.value)} placeholder="New business or client"/></label><button className="primary" disabled={busy}>Create workspace</button></form></div>
  </section>;
}


function HubSpotPage({ workspaceId, role }) {
  const [info,setInfo]=useState(null);
  const [runs,setRuns]=useState([]);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [message,setMessage]=useState("");
  const canManage=role==="owner"||role==="admin";
  async function load(){
    setLoading(true);setError("");
    try{
      const [s,r]=await Promise.all([apiFetch("/api/v1/integrations/hubspot/status"),apiFetch("/api/v1/integrations/hubspot/sync-runs")]);
      if(!s.ok)await responseError(s,"Unable to load integration status.");
      setInfo(await s.json());if(r.ok)setRuns(await r.json());
    }catch(err){setError(err.message);}finally{setLoading(false);}
  }
  useEffect(()=>{
    load();
    const params=new URLSearchParams(window.location.search);
    if(params.get("integration")==="hubspot"){
      setMessage(params.get("status")==="connected"?"HubSpot connected successfully.":params.get("status")==="denied"?"HubSpot authorization was cancelled.":"HubSpot could not complete authorization. Check app settings and try again.");
      window.history.replaceState({}, "", window.location.pathname);
    }
  },[workspaceId]);
  async function connect(){
    setBusy(true);setError("");
    try{const r=await apiFetch("/api/v1/integrations/hubspot/connect");if(!r.ok)await responseError(r,"Unable to start HubSpot authorization.");const data=await r.json();window.location.assign(data.authorization_url);}
    catch(err){setError(err.message);setBusy(false);}
  }
  async function sync(){
    setBusy(true);setError("");setMessage("");
    try{const r=await apiFetch("/api/v1/integrations/hubspot/sync",{method:"POST"});if(!r.ok)await responseError(r,"HubSpot sync could not be queued.");const result=await r.json();setMessage(result.status==="queued"||result.status==="running"?"HubSpot sync queued. Live progress will appear below.":"HubSpot sync request accepted.");await load();}
    catch(err){setError(err.message);await load();}
    finally{setBusy(false);}
  }
  async function retrySync(run){
    setBusy(true);setError("");setMessage("");
    try{const r=await apiFetch(`/api/v1/integrations/hubspot/sync-runs/${run.id}/retry`,{method:"POST"});if(!r.ok)await responseError(r,"Unable to retry this sync.");setMessage("HubSpot sync retry queued.");await load();}
    catch(err){setError(err.message);await load();}
    finally{setBusy(false);}
  }
  useEffect(()=>{
    if(!runs.some(run=>["queued","running","retrying"].includes(run.status)))return;
    const timer=window.setInterval(()=>load(),4000);
    return ()=>window.clearInterval(timer);
  },[runs,workspaceId]);
  async function disconnect(){
    if(!window.confirm("Disconnect HubSpot from this workspace?"))return;
    setBusy(true);setError("");
    try{const r=await apiFetch("/api/v1/integrations/hubspot/disconnect",{method:"DELETE"});if(!r.ok)await responseError(r,"Unable to disconnect HubSpot.");setMessage("HubSpot disconnected. Local CRM records are kept.");await load();}
    catch(err){setError(err.message);}finally{setBusy(false);}
  }
  return <section className="integration-page">
    <div className="leads-heading"><div><p className="eyebrow">CONNECTED WORKSPACE</p><h1>Integrations</h1><p className="muted">Connect the systems your team already uses.</p></div></div>
    {error&&<div className="leads-error">{error}</div>}{message&&<p className="success-note">{message}</p>}
    <article className="panel integration-detail">
      <div className="integration-brand"><b className="hub">●</b><div><h2>HubSpot CRM</h2><p className="muted">Contacts and sales opportunities</p></div><span className={info?.connected?"connection-pill connected":"connection-pill"}>{loading?"Checking…":info?.connected?"Connected":"Not connected"}</span></div>
      <p className="integration-description">Authorize KRYPTA to import HubSpot contacts into Leads and HubSpot deals into your sales pipeline. Access tokens are encrypted before being stored in the database and refreshed automatically when they are close to expiry.</p>
      {info?.connected&&<div className="integration-meta"><div><small>HUBSPOT PORTAL</small><strong>{info.portal_id||"Connected account"}</strong></div><div><small>LAST SYNC</small><strong>{info.last_sync_at?new Date(info.last_sync_at).toLocaleString():"Not synced yet"}</strong></div><div><small>GRANTED SCOPES</small><strong>{info.scopes.length} permissions</strong></div></div>}
      {!info?.configured&&<div className="setup-hint"><b>Setup required</b><span>Add HUBSPOT_CLIENT_ID, HUBSPOT_CLIENT_SECRET, HUBSPOT_REDIRECT_URI and HUBSPOT_TOKEN_ENCRYPTION_KEY to the API environment, then register the exact redirect URL in your HubSpot app.</span></div>}
      <div className="integration-actions">{info?.connected?<><button className="primary" onClick={sync} disabled={busy||!canManage}>{busy?"Working…":"↻ Sync contacts & deals"}</button><button className="filter" onClick={disconnect} disabled={busy||!canManage}>Disconnect</button></>:<button className="primary" onClick={connect} disabled={busy||loading||!info?.configured||!canManage}>{busy?"Starting…":"Connect HubSpot →"}</button>}</div>
      {!canManage&&<p className="muted">Only workspace owners and admins can connect, sync or disconnect provider integrations.</p>}
      <p className="demo-note">Initial sync is HubSpot → KRYPTA. It imports contacts and deals; it does not push KRYPTA edits back into HubSpot.</p>
    </article>
    <article className="panel sync-history"><div className="panel-head"><div><p className="eyebrow">SYNC HISTORY</p><h2>Recent synchronization runs</h2></div><button className="filter" onClick={load}>Refresh</button></div>
      {runs.length===0?<p className="muted">No synchronization runs yet.</p>:<div className="sync-runs">{runs.map(run=><div className="sync-run" key={run.id}><div><strong>{run.object_type}</strong><small>{new Date(run.started_at).toLocaleString()}</small>{run.current_object&&<small>Importing {run.current_object}…</small>}{(run.contacts_imported||run.deals_imported)&&<small>{run.contacts_imported} contacts · {run.deals_imported} deals processed</small>}</div><span className={`sync-status ${run.status}`}>{run.status}</span><b>{run.imported_count} imported</b><small>{run.skipped_count} skipped</small>{run.error_message&&<small className="sync-error">{run.error_message}</small>}{run.status==="failed"&&canManage&&<button className="filter" disabled={busy} onClick={()=>retrySync(run)}>Retry</button>}</div>)}</div>}
    </article>
  </section>;
}


function AutomationsPage({ workspaceId, role }) {
  const [items,setItems]=useState([]);
  const [runs,setRuns]=useState([]);
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [showForm,setShowForm]=useState(false);
  const [form,setForm]=useState({name:"",description:"",trigger_event:"lead.created",condition_field:"",condition_value:"",action_type:"create_activity",summary:"A new lead was added to KRYPTA.",status:"qualified"});
  const canManage=["owner","admin","member"].includes(role);
  async function load(){
    setLoading(true);setError("");
    try{
      const [a,r]=await Promise.all([apiFetch("/api/v1/automations"),apiFetch("/api/v1/automations/runs?limit=50")]);
      if(!a.ok)await responseError(a,"Unable to load automations.");
      setItems(await a.json());if(r.ok)setRuns(await r.json());
    }catch(err){setError(err.message);}finally{setLoading(false);}
  }
  useEffect(()=>{load();},[workspaceId]);
  async function create(event){
    event.preventDefault();setBusy(true);setError("");
    try{
      const conditions=form.condition_field?[{field:form.condition_field,operator:"eq",value:form.condition_value}]:[];
      const config=form.action_type==="create_activity"?{summary:form.summary}:{status:form.status};
      const response=await apiFetch("/api/v1/automations",{method:"POST",body:JSON.stringify({
        name:form.name,description:form.description||null,trigger_event:form.trigger_event,conditions,
        actions:[{type:form.action_type,config}],is_active:true
      })});
      if(!response.ok)await responseError(response,"Unable to create automation.");
      setShowForm(false);setForm({...form,name:"",description:""});await load();
    }catch(err){setError(err.message);}finally{setBusy(false);}
  }
  async function toggle(item){
    const response=await apiFetch("/api/v1/automations/"+item.id,{method:"PATCH",body:JSON.stringify({is_active:!item.is_active})});
    if(!response.ok){setError("Unable to update automation.");return;}await load();
  }
  async function remove(item){
    if(!window.confirm("Delete automation “"+item.name+"”?"))return;
    const response=await apiFetch("/api/v1/automations/"+item.id,{method:"DELETE"});
    if(!response.ok){setError("Unable to delete automation.");return;}await load();
  }
  async function retry(run){
    setBusy(true);setError("");
    try{const response=await apiFetch("/api/v1/automations/runs/"+run.id+"/retry",{method:"POST"});if(!response.ok)await responseError(response,"Retry failed.");await load();}
    catch(err){setError(err.message);}finally{setBusy(false);}
  }
  const eventLabel={"lead.created":"When a lead is created","lead.status_changed":"When a lead status changes","deal.created":"When a deal is created","deal.stage_changed":"When a deal changes stage"};
  return <section className="automation-page">
    <div className="leads-heading"><div><p className="eyebrow">WORKFLOW AUTOMATION</p><h1>Automations</h1><p className="muted">Turn repeatable business events into reliable actions.</p></div><button className="primary" onClick={()=>setShowForm(!showForm)}>＋ New automation</button></div>
    {error&&<div className="leads-error">{error}</div>}
    {showForm&&<form className="panel lead-form automation-form" onSubmit={create}>
      <div className="panel-head"><h2>Build a workflow</h2><button type="button" className="filter" onClick={()=>setShowForm(false)}>Close ×</button></div>
      <div className="lead-form-grid">
        <label>Automation name<input required minLength="2" maxLength="120" value={form.name} onChange={e=>setForm({...form,name:e.target.value})} placeholder="Qualify inbound leads"/></label>
        <label>Trigger<select value={form.trigger_event} onChange={e=>setForm({...form,trigger_event:e.target.value})}>{Object.entries(eventLabel).map(([value,label])=><option key={value} value={value}>{label}</option>)}</select></label>
        <label>Description<input maxLength="500" value={form.description} onChange={e=>setForm({...form,description:e.target.value})} placeholder="Optional purpose"/></label>
        <label>Condition field (optional)<select value={form.condition_field} onChange={e=>setForm({...form,condition_field:e.target.value,condition_value:""})}><option value="">Run for every matching event</option><option value="status">Lead status</option><option value="source">Lead source</option><option value="company">Company</option><option value="currency">Deal currency</option></select></label>
        {form.condition_field&&<label>Must equal<input required value={form.condition_value} onChange={e=>setForm({...form,condition_value:e.target.value})} placeholder="e.g. new"/></label>}
        <label>Action<select value={form.action_type} onChange={e=>setForm({...form,action_type:e.target.value})}><option value="create_activity">Create activity log</option><option value="update_lead_status">Update lead status</option></select></label>
        {form.action_type==="create_activity"?<label className="lead-notes">Activity summary<input required maxLength="240" value={form.summary} onChange={e=>setForm({...form,summary:e.target.value})}/></label>:<label>Set lead status<select value={form.status} onChange={e=>setForm({...form,status:e.target.value})}><option value="new">New</option><option value="contacted">Contacted</option><option value="qualified">Qualified</option><option value="disqualified">Disqualified</option></select></label>}
      </div>
      <p className="demo-note">Actions run when matching CRM events are saved. Lead status updates and activity logging are supported; custom code is never executed.</p>
      <div className="form-actions"><button type="button" className="filter" onClick={()=>setShowForm(false)}>Cancel</button><button className="primary" disabled={busy}>{busy?"Saving…":"Create automation"}</button></div>
    </form>}
    <div className="automation-stats"><div className="panel"><small>WORKFLOWS</small><strong>{items.length}</strong></div><div className="panel"><small>ACTIVE</small><strong>{items.filter(x=>x.is_active).length}</strong></div><div className="panel"><small>RECENT RUNS</small><strong>{runs.length}</strong></div></div>
    <article className="panel automation-list"><div className="panel-head"><div><p className="eyebrow">WORKSPACE WORKFLOWS</p><h2>Automation rules</h2></div><button className="filter" onClick={load}>Refresh</button></div>
      {loading?<div className="leads-state">Loading automations…</div>:items.length===0?<div className="leads-state"><b>No automations yet</b><span>Create your first rule to automate a repeatable CRM task.</span></div>:items.map(item=><div className="automation-rule" key={item.id}><div className="automation-rule-icon">ϟ</div><div className="automation-rule-main"><strong>{item.name}</strong><small>{eventLabel[item.trigger_event]||item.trigger_event} · {(item.actions||[]).map(a=>a.type.replaceAll("_"," ")).join(", ")}</small></div><span className={"connection-pill "+(item.is_active?"connected":"")}>{item.is_active?"Active":"Paused"}</span><button className="filter" onClick={()=>toggle(item)}>{item.is_active?"Pause":"Activate"}</button><button className="filter" onClick={()=>remove(item)}>Delete</button></div>)}
    </article>
    <article className="panel automation-list"><div className="panel-head"><div><p className="eyebrow">EXECUTION HISTORY</p><h2>Recent runs</h2></div><button className="filter" onClick={load}>Refresh</button></div>
      {runs.length===0?<p className="muted">No automation executions yet. Create a lead or deal that matches an active trigger.</p>:runs.map(run=><div className="automation-run" key={run.id}><div><strong>{run.trigger_event}</strong><small>{new Date(run.created_at).toLocaleString()} · Attempt {run.attempts}</small>{run.error_message&&<small className="sync-error">{run.error_message}</small>}</div><span className={"sync-status "+run.status}>{run.status}</span>{run.status==="failed"&&<button className="filter" disabled={busy} onClick={()=>retry(run)}>Retry</button>}</div>)}
    </article>
  </section>;
}

export default function App() {
  const authAction = new URLSearchParams(window.location.search).get("auth");
  const [token,setToken]=useState(()=>authAction ? "" : sessionStorage.getItem("krypta_token")||"");
  const [user,setUser]=useState(null);
  const [workspaces,setWorkspaces]=useState([]);
  const [workspaceId,setWorkspaceId]=useState(()=>sessionStorage.getItem("krypta_workspace")||"");
  const [active,setActive]=useState(()=>new URLSearchParams(window.location.search).get("integration")==="gmail"?"Gmail":new URLSearchParams(window.location.search).get("integration")==="hubspot"?"Integrations":"Overview");
  const [api,setApi]=useState("checking");
  const [authLoading,setAuthLoading]=useState(Boolean(sessionStorage.getItem("krypta_token")) && !authAction);
  const workspace=workspaces.find(w=>w.id===workspaceId)||workspaces[0];

  function acceptAuth(data){
    sessionStorage.setItem("krypta_token",data.access_token);
    sessionStorage.setItem("krypta_workspace",data.active_workspace_id);
    setToken(data.access_token);setUser(data.user);setWorkspaces(data.workspaces);setWorkspaceId(data.active_workspace_id);
  }
  function logout(){
    const current = sessionStorage.getItem("krypta_token");
    fetch("/api/v1/auth/logout", { method: "POST", headers: current ? { Authorization: `Bearer ${current}` } : {}, credentials: "include" }).catch(()=>{});
    sessionStorage.removeItem("krypta_token");sessionStorage.removeItem("krypta_workspace");
    setToken("");setUser(null);setWorkspaces([]);setWorkspaceId("");
  }
  useEffect(()=>{
    if(!token){setAuthLoading(false);return;}
    let mounted=true;
    Promise.all([apiFetch("/api/v1/auth/me"),apiFetch("/api/v1/workspaces")]).then(async([u,w])=>{
      if(!u.ok||!w.ok)throw new Error("Session expired");
      const [userData,workspaceData]=await Promise.all([u.json(),w.json()]);
      if(!mounted)return;
      setUser(userData);setWorkspaces(workspaceData);
      const stored=sessionStorage.getItem("krypta_workspace");
      const selected=workspaceData.find(x=>x.id===stored)||workspaceData[0];
      if(selected){setWorkspaceId(selected.id);sessionStorage.setItem("krypta_workspace",selected.id);}
      else logout();
    }).catch(()=>{if(mounted)logout();}).finally(()=>mounted&&setAuthLoading(false));
    return()=>{mounted=false;};
  },[token]);
  useEffect(()=>{
    if(!token)return;
    apiFetch("/api/v1/health").then(r=>setApi(r.ok?"connected":"offline")).catch(()=>setApi("offline"));
  },[token]);
  async function changeWorkspace(id){
    const response=await apiFetch("/api/v1/auth/select-workspace",{method:"POST",body:JSON.stringify({workspace_id:id})});
    if(!response.ok)return;
    const data=await response.json();acceptAuth(data);setActive("Overview");
  }
  async function createWorkspace(w){
    const response=await apiFetch("/api/v1/auth/select-workspace",{method:"POST",body:JSON.stringify({workspace_id:w.id})});
    if(response.ok){const data=await response.json();acceptAuth(data);setActive("Overview");}
  }
  if(authLoading)return <main className="auth-shell"><div className="auth-card"><p className="eyebrow">KRYPTA</p><h1>Loading workspace…</h1></div></main>;
  if(!token||!user)return <AuthPage onAuthenticated={acceptAuth}/>;

  return <div className="shell">
    <aside className="sidebar">
      <a className="brand" href="#"><span className="brand-mark">K</span><span className="brand-name">KRYPTA<span>.</span></span></a>
      <div className="workspace"><b>{workspace?.name?.[0]||"K"}</b><span><strong>{workspace?.name||"Workspace"}</strong><small>{workspace?.role||"Member"}</small></span><i>⌄</i></div>
      <nav>{groups.map(group=><section className="nav-group" key={group.title}><h3>{group.title}</h3>{group.items.map(([label,icon])=><button key={label} className={active===label?"nav-link selected":"nav-link"} onClick={()=>setActive(label)}><span>{icon}</span>{label}</button>)}</section>)}</nav>
      <div className="sidebar-bottom"><div className="brand-note"><b>✦</b><strong>Your command center.</strong><p>One clear view of the work moving your business forward.</p></div><div className="user-row"><b>{user.full_name.split(" ").map(x=>x[0]).slice(0,2).join("").toUpperCase()}</b><span><strong>{user.full_name}</strong><small>{user.email}</small></span><button className="signout" onClick={logout}>↗</button></div></div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="crumb">Workspace <span>/</span> <b>{active}</b></div><div className="top-actions"><select className="workspace-switch" aria-label="Switch workspace" value={workspaceId} onChange={e=>changeWorkspace(e.target.value)}>{workspaces.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select><span className={"api-status "+api}><i/>{api==="connected"?"API connected":api==="checking"?"Checking API":"API offline"}</span><button className="filter" onClick={logout}>Sign out</button></div></header>
      <div className="page">
        {active==="Companies & contacts"?<CompaniesPage workspaceId={workspaceId}/>:active==="Customer timeline"?<CustomerTimelinePage workspaceId={workspaceId}/>:active==="Campaigns"?<CampaignsPage workspaceId={workspaceId}/>:active==="Quotes"?<QuotesPage workspaceId={workspaceId}/>:active==="Support"?<CustomerOpsPage workspaceId={workspaceId}/>:active==="Analytics"?<AnalyticsPage workspaceId={workspaceId}/>:active==="Gmail"?<GmailPage workspaceId={workspaceId} role={workspace?.role}/>:active==="Leads"?<LeadsPage workspaceId={workspaceId}/>:active==="Sales pipeline"?<PipelinePage workspaceId={workspaceId}/>:active==="Team & access"?<TeamPage workspace={workspace} onWorkspaceCreated={createWorkspace} user={user}/>:active==="Integrations"?<HubSpotPage workspaceId={workspaceId} role={workspace?.role}/>:active==="Account security"?<SecurityPage onLogout={logout}/>:active==="Automations"?<AutomationsPage workspaceId={workspaceId} role={workspace?.role}/>:<DashboardPage workspaceId={workspaceId} onNavigate={setActive}/> }
      </div>
    </main>
  </div>;
}
