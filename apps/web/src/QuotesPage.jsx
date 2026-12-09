import { useEffect, useMemo, useState } from "react";

async function request(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = sessionStorage.getItem("krypta_token");
  const workspace = sessionStorage.getItem("krypta_workspace");
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspace) headers["X-Workspace-ID"] = workspace;
  if (options.body) headers["Content-Type"] = "application/json";
  const send = () => {
    const currentToken = sessionStorage.getItem("krypta_token");
    const nextHeaders = { ...headers };
    if (currentToken) nextHeaders.Authorization = `Bearer ${currentToken}`;
    return fetch(path, { ...options, headers: nextHeaders, credentials: "include" });
  };
  let response = await send();
  if (response.status === 401 && !path.includes("/auth/refresh")) {
    const refreshed = await fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" });
    if (refreshed.ok) {
      const data = await refreshed.json();
      if (data.access_token) sessionStorage.setItem("krypta_token", data.access_token);
      response = await send();
    }
  }
  if (!response.ok) {
    let message = "Unable to complete the request.";
    try { const body = await response.json(); message = body.detail || message; } catch {}
    throw new Error(message);
  }
  return response.json();
}
const statuses = ["draft", "sent", "approved", "rejected", "expired"];
const money = (value, currency) => {
  try { return new Intl.NumberFormat(undefined, { style: "currency", currency }).format(Number(value || 0)); }
  catch { return `${currency} ${Number(value || 0).toFixed(2)}`; }
};
const blankItem = () => ({ description: "", quantity: "1", unit_price: "0.00" });

export default function QuotesPage({ workspaceId }) {
  const [quotes, setQuotes] = useState([]);
  const [leads, setLeads] = useState([]);
  const [companies, setCompanies] = useState([]), [contacts, setContacts] = useState([]);
  const [editId, setEditId] = useState("");
  const [selected, setSelected] = useState("");
  const [detail, setDetail] = useState(null);
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("all");
  const [showForm, setShowForm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ title: "", currency: "USD", customer_name: "", customer_email: "", lead_id: "", company_id: "", contact_id: "", valid_until: "", notes: "", items: [blankItem()] });

  async function load() {
    setLoading(true); setError("");
    try {
      const params = new URLSearchParams();
      if (status !== "all") params.set("status", status);
      if (search.trim()) params.set("search", search.trim());
      const [rows, leadRows, companyRows, contactRows] = await Promise.all([request(`/api/v1/quotes?${params}`), request("/api/v1/leads?limit=100"), request("/api/v1/companies"), request("/api/v1/contacts")]);
      setQuotes(rows); setLeads(leadRows); setCompanies(companyRows); setContacts(contactRows);
      if (selected && rows.some(q => q.id === selected)) {
        const current = await request(`/api/v1/quotes/${selected}`);
        setDetail(current);
      } else if (rows.length) {
        setSelected(rows[0].id);
        setDetail(await request(`/api/v1/quotes/${rows[0].id}`));
      } else { setSelected(""); setDetail(null); }
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }
  useEffect(() => { load(); }, [workspaceId, status, search]);
  async function selectQuote(id) {
    setSelected(id); setError("");
    try { setDetail(await request(`/api/v1/quotes/${id}`)); }
    catch (e) { setError(e.message); }
  }
  function updateItem(index, patch) {
    setForm(current => ({ ...current, items: current.items.map((item, i) => i === index ? { ...item, ...patch } : item) }));
  }
  const previewTotal = useMemo(() => form.items.reduce((sum, item) => sum + (Number(item.quantity) || 0) * (Number(item.unit_price) || 0), 0), [form.items]);
  async function create(event) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const payload = { ...form, lead_id: form.lead_id || null, company_id: form.company_id || null, contact_id: form.contact_id || null, valid_until: form.valid_until || null, items: form.items.map(item => ({ ...item, quantity: Number(item.quantity), unit_price: Number(item.unit_price) })) };
      const saved = editId ? await request(`/api/v1/quotes/${editId}`, { method: "PATCH", body: JSON.stringify(payload) }) : await request("/api/v1/quotes", { method: "POST", body: JSON.stringify(payload) });
      setEditId(""); setForm({ title: "", currency: "USD", customer_name: "", customer_email: "", lead_id: "", valid_until: "", notes: "", items: [blankItem()] });
      setShowForm(false); await load(); await selectQuote(saved.id);
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  async function transition(next) {
    if (!detail) return;
    setBusy(true); setError("");
    try {
      let updated;
      if (next === "sent") updated = await request(`/api/v1/quotes/${detail.id}`, { method: "PATCH", body: JSON.stringify({ status: "sent" }) });
      else updated = await request(`/api/v1/quotes/${detail.id}/decision?decision=${next}`, { method: "POST" });
      setDetail(updated); await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  }
  const counts = useMemo(() => Object.fromEntries(statuses.map(s => [s, quotes.filter(q => q.status === s).length])), [quotes]);
  return <section className="quotes-page">
    <div className="leads-heading"><div><p className="eyebrow">REVENUE OPERATIONS</p><h1>Quotes & proposals</h1><p className="muted">Build commercial proposals, track decisions, and keep every amount tied to its currency.</p></div><button className="primary" onClick={() => { setEditId(""); setForm({title:"",currency:"USD",customer_name:"",customer_email:"",lead_id:"",valid_until:"",notes:"",items:[blankItem()]}); setShowForm(v => !v); }}>＋ New quote</button></div>
    {error && <div className="leads-error" role="alert">{error}<button className="text-link" onClick={() => setError("")}>Dismiss</button></div>}
    <div className="quote-summary">{statuses.slice(0,4).map(s => <article className="panel" key={s}><small>{s.toUpperCase()}</small><strong>{counts[s] || 0}</strong></article>)}</div>
    {showForm && <form className="panel quote-form" onSubmit={create}>
      <div className="panel-head"><div><p className="eyebrow">NEW PROPOSAL</p><h2>Quote details</h2></div><button type="button" className="filter" onClick={() => { setShowForm(false); setEditId(""); }}>Close ×</button></div>
      <div className="quote-form-grid">
        <label>Proposal title<input required minLength="3" maxLength="180" value={form.title} onChange={e=>setForm({...form,title:e.target.value})} placeholder="Website redesign"/></label>
        <label>Currency<select value={form.currency} onChange={e=>setForm({...form,currency:e.target.value})}>{["USD","EUR","GBP","COP","CAD","AUD","MXN","BRL"].map(c=><option key={c}>{c}</option>)}</select></label>
        <label>Customer name<input maxLength="160" value={form.customer_name} onChange={e=>setForm({...form,customer_name:e.target.value})} placeholder="Customer or company"/></label>
        <label>Customer email<input type="email" maxLength="254" value={form.customer_email} onChange={e=>setForm({...form,customer_email:e.target.value})} placeholder="buyer@company.com"/></label>
        <label>Link lead<select value={form.lead_id} onChange={e=>setForm({...form,lead_id:e.target.value})}><option value="">No linked lead</option>{leads.map(lead=><option key={lead.id} value={lead.id}>{lead.first_name} {lead.last_name} · {lead.email}</option>)}</select></label>
        <label>Company<select value={form.company_id} onChange={e=>setForm({...form,company_id:e.target.value,contact_id:""})}><option value="">No linked company</option>{companies.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label>Contact<select value={form.contact_id} onChange={e=>setForm({...form,contact_id:e.target.value,company_id:contacts.find(c=>c.id===e.target.value)?.company_id||form.company_id})}><option value="">No linked contact</option>{contacts.filter(c=>!form.company_id||c.company_id===form.company_id).map(c=><option key={c.id} value={c.id}>{c.first_name} {c.last_name} · {c.email}</option>)}</select></label>
        <label>Valid until<input type="date" min={new Date().toISOString().slice(0,10)} value={form.valid_until} onChange={e=>setForm({...form,valid_until:e.target.value})}/></label>
        <label className="quote-notes">Notes<textarea maxLength="10000" value={form.notes} onChange={e=>setForm({...form,notes:e.target.value})} placeholder="Scope, terms, assumptions…"/></label>
      </div>
      <div className="quote-lines-head"><h3>Line items</h3><button type="button" className="filter" onClick={()=>setForm(f=>({...f,items:[...f.items,blankItem()]}))}>＋ Add line</button></div>
      {form.items.map((item,index)=><div className="quote-line-editor" key={index}>
        <label>Description<input required maxLength="240" value={item.description} onChange={e=>updateItem(index,{description:e.target.value})} placeholder="Service or product"/></label>
        <label>Quantity<input required type="number" min="0.001" step="0.001" value={item.quantity} onChange={e=>updateItem(index,{quantity:e.target.value})}/></label>
        <label>Unit price<input required type="number" min="0" step="0.01" value={item.unit_price} onChange={e=>updateItem(index,{unit_price:e.target.value})}/></label>
        <strong>{money((Number(item.quantity)||0)*(Number(item.unit_price)||0),form.currency)}</strong>
        <button type="button" className="delete-lead" aria-label="Remove line item" disabled={form.items.length===1} onClick={()=>setForm(f=>({...f,items:f.items.filter((_,i)=>i!==index)}))}>×</button>
      </div>)}
      <div className="quote-total-preview"><span>Estimated total</span><strong>{money(previewTotal,form.currency)}</strong></div>
      <div className="form-actions"><button type="button" className="filter" onClick={()=>setShowForm(false)}>Cancel</button><button className="primary" disabled={busy}>{busy?"Saving…":editId?"Save draft changes":"Save draft quote"}</button></div>
    </form>}
    <div className="quote-workspace">
      <section className="panel quote-list"><div className="panel-head"><div><p className="eyebrow">PROPOSAL REGISTER</p><h2>Quotes</h2></div><button className="filter" onClick={load}>Refresh</button></div>
        <input className="ticket-search" placeholder="Search title, number or customer" value={search} onChange={e=>setSearch(e.target.value)}/>
        <select className="filter quote-status-filter" value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All statuses</option>{statuses.map(s=><option key={s} value={s}>{s}</option>)}</select>
        {loading?<p className="muted">Loading quotes…</p>:quotes.length?quotes.map(q=><button className={selected===q.id?"quote-row active":"quote-row"} key={q.id} onClick={()=>selectQuote(q.id)}><span><strong>{q.title}</strong><small>{q.quote_number} · {q.customer_name||q.customer_email||"No customer"}</small></span><b>{money(q.total,q.currency)}</b><em className={`quote-status ${q.status}`}>{q.status}</em></button>):<div className="leads-state"><b>No quotes yet</b><span>Create a draft proposal to get started.</span></div>}
      </section>
      <section className="panel quote-detail">{detail?<><div className="panel-head"><div><p className="eyebrow">{detail.quote_number}</p><h2>{detail.title}</h2></div><em className={`quote-status ${detail.status}`}>{detail.status}</em></div>
        <div className="quote-customer"><strong>{detail.customer_name||"Customer not specified"}</strong><span>{detail.customer_email||"No email supplied"}</span><small>{detail.valid_until?`Valid until ${new Date(detail.valid_until+"T00:00:00").toLocaleDateString()}`:"No expiry date"} · Created {new Date(detail.created_at).toLocaleDateString()}</small></div>
        <div className="quote-line-list">{detail.items.map(item=><div className="quote-line-read" key={item.id}><span><strong>{item.description}</strong><small>{item.quantity} × {money(item.unit_price,detail.currency)}</small></span><b>{money(item.line_total,detail.currency)}</b></div>)}</div>
        <div className="quote-totals"><div><span>Subtotal</span><strong>{money(detail.subtotal,detail.currency)}</strong></div><div><span>Total</span><strong>{money(detail.total,detail.currency)}</strong></div></div>
        {detail.notes&&<p className="quote-notes-read">{detail.notes}</p>}
        {detail.status==="draft"&&<div className="quote-actions"><button className="filter" disabled={busy} onClick={()=>{setEditId(detail.id);setForm({title:detail.title,currency:detail.currency,customer_name:detail.customer_name||"",customer_email:detail.customer_email||"",lead_id:detail.lead_id||"",company_id:detail.company_id||"",contact_id:detail.contact_id||"",valid_until:detail.valid_until||"",notes:detail.notes||"",items:detail.items.map(item=>({description:item.description,quantity:String(item.quantity),unit_price:String(item.unit_price)}))});setShowForm(true);window.scrollTo({top:0,behavior:"smooth"});}}>Edit draft</button><button className="primary" disabled={busy} onClick={()=>transition("sent")}>Mark as sent →</button></div>}
        {detail.status==="sent"&&<div className="quote-actions"><span className="muted">Record the customer's decision.</span><button className="filter" disabled={busy} onClick={()=>transition("rejected")}>Reject</button><button className="primary" disabled={busy} onClick={()=>transition("approved")}>Approve proposal</button></div>}
      </>:<div className="ticket-empty"><h2>Select a quote</h2><p className="muted">Choose a proposal to review its line items and status.</p></div>}</section>
    </div>
    <p className="demo-note">Totals are calculated and persisted by the API using decimal arithmetic. Each quote has one currency; mixed-currency line items are not supported.</p>
  </section>;
}
