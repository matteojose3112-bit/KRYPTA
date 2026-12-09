import { useEffect, useMemo, useState } from "react";

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = sessionStorage.getItem("krypta_token");
  const workspace = sessionStorage.getItem("krypta_workspace");
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspace) headers["X-Workspace-ID"] = workspace;
  if (options.body) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { ...options, headers, credentials: "include" });
  if (!response.ok) { let message = "Request failed"; try { message = (await response.json()).detail || message; } catch {} throw new Error(message); }
  return response.status === 204 ? null : response.json();
}

export default function CustomerOpsPage({ workspaceId }) {
  const [tickets,setTickets]=useState([]),[members,setMembers]=useState([]),[selected,setSelected]=useState("");
  const [companies,setCompanies]=useState([]),[contacts,setContacts]=useState([]);
  const [comments,setComments]=useState([]),[note,setNote]=useState("");
  const [form,setForm]=useState({subject:"",description:"",customer_name:"",customer_email:"",priority:"normal",company_id:"",contact_id:""});
  const [status,setStatus]=useState("all"),[search,setSearch]=useState(""),[loading,setLoading]=useState(true),[saving,setSaving]=useState(false),[error,setError]=useState("");
  const active=tickets.find(t=>t.id===selected);
  async function load(){
    setLoading(true);setError("");
    try{
      const params=new URLSearchParams();if(status!=="all")params.set("status",status);if(search.trim())params.set("search",search.trim());
      const [rows,team,companyRows,contactRows]=await Promise.all([api(`/api/v1/tickets?${params}`),api(`/api/v1/workspaces/${workspaceId}/members`),api("/api/v1/companies"),api("/api/v1/contacts")]);
      setTickets(rows);setMembers(team);setCompanies(companyRows);setContacts(contactRows);
      if(!selected&&rows.length)setSelected(rows[0].id);
      if(selected&&!rows.some(t=>t.id===selected))setSelected(rows[0]?.id||"");
    }catch(e){setError(e.message)}finally{setLoading(false)}
  }
  async function loadComments(id){if(!id){setComments([]);return}try{setComments(await api(`/api/v1/tickets/${id}/comments`))}catch(e){setError(e.message)}}
  useEffect(()=>{load()},[workspaceId,status,search]);
  useEffect(()=>{loadComments(selected)},[selected]);
  async function create(e){e.preventDefault();setSaving(true);try{const item=await api("/api/v1/tickets",{method:"POST",body:JSON.stringify(form)});setForm({subject:"",description:"",customer_name:"",customer_email:"",priority:"normal",company_id:"",contact_id:""});await load();setSelected(item.id)}catch(e){setError(e.message)}finally{setSaving(false)}}
  async function patch(values){if(!active)return;setSaving(true);try{const item=await api(`/api/v1/tickets/${active.id}`,{method:"PATCH",body:JSON.stringify(values)});setTickets(rows=>rows.map(t=>t.id===item.id?item:t))}catch(e){setError(e.message)}finally{setSaving(false)}}
  async function addNote(e){e.preventDefault();if(!note.trim()||!active)return;setSaving(true);try{await api(`/api/v1/tickets/${active.id}/comments`,{method:"POST",body:JSON.stringify({body:note})});setNote("");await loadComments(active.id)}catch(e){setError(e.message)}finally{setSaving(false)}}
  const counts=useMemo(()=>({open:tickets.filter(t=>t.status==="open").length,working:tickets.filter(t=>t.status==="in_progress").length,urgent:tickets.filter(t=>t.priority==="urgent"&&!["resolved","closed"].includes(t.status)).length}),[tickets]);
  return <section className="customer-ops">
    <div className="leads-heading"><div><p className="eyebrow">CUSTOMER OPERATIONS</p><h1>Support desk</h1><p className="muted">Manage customer requests, ownership and resolution in one workspace.</p></div></div>
    {error&&<div className="form-error">{error}<button className="text-link" onClick={()=>setError("")}>Dismiss</button></div>}
    <div className="metrics ticket-metrics"><article className="metric"><div className="metric-label">Open requests</div><strong>{counts.open}</strong><small>Awaiting action</small></article><article className="metric"><div className="metric-label">In progress</div><strong>{counts.working}</strong><small>Being handled</small></article><article className="metric"><div className="metric-label">Urgent active</div><strong>{counts.urgent}</strong><small>Needs attention</small></article><article className="metric"><div className="metric-label">All requests</div><strong>{tickets.length}</strong><small>Current view</small></article></div>
    <div className="ticket-layout">
      <section className="panel ticket-list-panel"><div className="panel-head"><div><p className="eyebrow">INCOMING</p><h2>Requests</h2></div><select className="filter" value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All statuses</option>{["open","in_progress","waiting","resolved","closed"].map(s=><option key={s} value={s}>{s.replace("_"," ")}</option>)}</select></div>
        <input className="ticket-search" placeholder="Search requests or customers" value={search} onChange={e=>setSearch(e.target.value)}/>
        {loading?<p className="muted">Loading requests…</p>:tickets.length?tickets.map(t=><button key={t.id} className={selected===t.id?"ticket-row active":"ticket-row"} onClick={()=>setSelected(t.id)}><span><strong>{t.subject}</strong><small>{t.customer_name||t.customer_email||"Customer not specified"}</small></span><em className={`priority-${t.priority}`}>{t.priority}</em><small>{t.status.replace("_"," ")}</small></button>):<p className="muted">No support requests match this view.</p>}
        <form className="ticket-create" onSubmit={create}><p className="eyebrow">NEW REQUEST</p><input required minLength="3" maxLength="180" placeholder="Subject" value={form.subject} onChange={e=>setForm(f=>({...f,subject:e.target.value}))}/><textarea required placeholder="Describe the customer's issue" value={form.description} onChange={e=>setForm(f=>({...f,description:e.target.value}))}/><div className="ticket-form-row"><input placeholder="Customer name" value={form.customer_name} onChange={e=>setForm(f=>({...f,customer_name:e.target.value}))}/><input type="email" placeholder="Customer email" value={form.customer_email} onChange={e=>setForm(f=>({...f,customer_email:e.target.value}))}/></div><select value={form.company_id} onChange={e=>setForm(f=>({...f,company_id:e.target.value,contact_id:""}))}><option value="">No linked company</option>{companies.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select><select value={form.contact_id} onChange={e=>setForm(f=>({...f,contact_id:e.target.value,company_id:contacts.find(c=>c.id===e.target.value)?.company_id||f.company_id}))}><option value="">No linked contact</option>{contacts.filter(c=>!form.company_id||c.company_id===form.company_id).map(c=><option key={c.id} value={c.id}>{c.first_name} {c.last_name} · {c.email}</option>)}</select><select value={form.priority} onChange={e=>setForm(f=>({...f,priority:e.target.value}))}><option value="low">Low priority</option><option value="normal">Normal priority</option><option value="high">High priority</option><option value="urgent">Urgent priority</option></select><button className="primary" disabled={saving}>Create request</button></form>
      </section>
      <section className="panel ticket-detail">{active?<><div className="panel-head"><div><p className="eyebrow">REQUEST DETAILS</p><h2>{active.subject}</h2></div><em className={`priority-${active.priority}`}>{active.priority}</em></div><p className="ticket-description">{active.description}</p>
        <div className="ticket-controls"><label>Status<select value={active.status} disabled={saving} onChange={e=>patch({status:e.target.value})}>{["open","in_progress","waiting","resolved","closed"].map(s=><option key={s} value={s}>{s.replace("_"," ")}</option>)}</select></label><label>Priority<select value={active.priority} disabled={saving} onChange={e=>patch({priority:e.target.value})}>{["low","normal","high","urgent"].map(s=><option key={s} value={s}>{s}</option>)}</select></label><label>Assigned to<select value={active.assigned_to_user_id||""} disabled={saving} onChange={e=>patch({assigned_to_user_id:e.target.value||null})}><option value="">Unassigned</option>{members.map(m=><option key={m.user.id} value={m.user.id}>{m.user.full_name||m.user.email}</option>)}</select></label></div>
        <div className="ticket-customer"><strong>{active.customer_name||"Customer"}</strong><span>{active.customer_email||"No email supplied"}</span><small>Created {new Date(active.created_at).toLocaleString()}</small></div>
        <div className="ticket-thread"><p className="eyebrow">CUSTOMER ACTIVITY</p>{comments.length?comments.map(c=><article key={c.id}><p>{c.body}</p><small>{new Date(c.created_at).toLocaleString()}</small></article>):<p className="muted">No notes yet. Add the first update below.</p>}</div>
        <form className="ticket-note" onSubmit={addNote}><textarea placeholder="Add an internal update or customer context…" value={note} onChange={e=>setNote(e.target.value)} required/><button className="primary" disabled={saving||!note.trim()}>Add note</button></form>
      </>:<div className="ticket-empty"><h2>Select a request</h2><p className="muted">Choose a request to review details and activity.</p></div>}</section>
    </div>
  </section>;
}
