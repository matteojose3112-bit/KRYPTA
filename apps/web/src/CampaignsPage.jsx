import { useEffect, useMemo, useState } from "react";

async function campaignRequest(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  const token = sessionStorage.getItem("krypta_token");
  const workspace = sessionStorage.getItem("krypta_workspace");
  if (token) headers.Authorization = "Bearer " + token;
  if (workspace) headers["X-Workspace-ID"] = workspace;
  if (options.body) headers["Content-Type"] = "application/json";
  const send = () => {
    const next = { ...headers };
    const current = sessionStorage.getItem("krypta_token");
    if (current) next.Authorization = "Bearer " + current;
    return fetch(path, { ...options, headers: next, credentials: "include" });
  };
  let response = await send();
  if (response.status === 401) {
    const refresh = await fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" }).catch(() => null);
    if (refresh && refresh.ok) {
      const session = await refresh.json();
      if (session.access_token) sessionStorage.setItem("krypta_token", session.access_token);
      response = await send();
    }
  }
  if (!response.ok) {
    let message = "Unable to complete the campaign request.";
    try { const body = await response.json(); message = Array.isArray(body.detail) ? body.detail.map(x => x.msg).join(", ") : body.detail || message; } catch {}
    throw new Error(message);
  }
  return response.status === 204 ? null : response.json();
}
const channels = ["paid_search","paid_social","organic_search","organic_social","email","referral","event","partner","direct","other"];
const statuses = ["draft","active","paused","completed"];
const emptyForm = () => ({name:"",channel:"paid_search",source:"",medium:"",campaign_code:"",content:"",term:"",landing_url:"",budget:"0",spend:"0",currency:"USD",status:"draft",start_date:"",end_date:"",notes:""});
const money = (value, code) => { try { return new Intl.NumberFormat(undefined,{style:"currency",currency:code}).format(Number(value||0)); } catch { return code + " " + Number(value||0).toFixed(2); } };

export default function CampaignsPage({workspaceId}) {
  const [campaigns,setCampaigns]=useState([]);
  const [selected,setSelected]=useState("");
  const [performance,setPerformance]=useState(null);
  const [form,setForm]=useState(emptyForm());
  const [editing,setEditing]=useState("");
  const [showForm,setShowForm]=useState(false);
  const [search,setSearch]=useState("");
  const [status,setStatus]=useState("all");
  const [loading,setLoading]=useState(true);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  async function selectCampaign(id) {
    setSelected(id);
    try { setPerformance(await campaignRequest("/api/v1/campaigns/" + id + "/performance")); }
    catch(e) { setError(e.message); }
  }
  async function load() {
    setLoading(true);setError("");
    try {
      const params=new URLSearchParams();
      if(status!=="all")params.set("status",status);
      if(search.trim())params.set("search",search.trim());
      const rows=await campaignRequest("/api/v1/campaigns?" + params);
      setCampaigns(rows);
      if(selected&&rows.some(row=>row.id===selected)) await selectCampaign(selected);
      else if(rows.length) await selectCampaign(rows[0].id);
      else {setSelected("");setPerformance(null);}
    } catch(e) {setError(e.message);}
    finally {setLoading(false);}
  }
  useEffect(()=>{load();},[workspaceId,status,search]);
  function startCreate(){setEditing("");setForm(emptyForm());setShowForm(true);}
  function startEdit(row){setEditing(row.id);setForm({...row,budget:String(row.budget),spend:String(row.spend),start_date:row.start_date||"",end_date:row.end_date||"",notes:row.notes||""});setShowForm(true);}
  async function save(event){
    event.preventDefault();setBusy(true);setError("");
    try{
      const payload={...form,budget:Number(form.budget),spend:Number(form.spend),start_date:form.start_date||null,end_date:form.end_date||null};
      const saved=editing?await campaignRequest("/api/v1/campaigns/"+editing,{method:"PATCH",body:JSON.stringify(payload)}):await campaignRequest("/api/v1/campaigns",{method:"POST",body:JSON.stringify(payload)});
      setShowForm(false);setEditing("");await load();await selectCampaign(saved.id);
    }catch(e){setError(e.message);}
    finally{setBusy(false);}
  }
  async function changeStatus(next){
    if(!selected)return;setBusy(true);setError("");
    try{await campaignRequest("/api/v1/campaigns/"+selected,{method:"PATCH",body:JSON.stringify({status:next})});await load();}
    catch(e){setError(e.message);}finally{setBusy(false);}
  }
  const totals=useMemo(()=>({active:campaigns.filter(x=>x.status==="active").length,withSpend:campaigns.filter(x=>Number(x.spend||0)>0).length}),[campaigns]);
  const current=campaigns.find(x=>x.id===selected);
  return <section className="campaigns-page">
    <div className="leads-heading"><div><p className="eyebrow">ACQUISITION / ATTRIBUTION</p><h1>Campaigns</h1><p className="muted">Track channel investment, attach campaign touchpoints to leads, and measure downstream pipeline outcomes.</p></div><button className="primary" onClick={startCreate}>＋ New campaign</button></div>
    {error&&<div className="leads-error" role="alert">{error}<button className="text-link" onClick={()=>setError("")}>Dismiss</button></div>}
    <div className="quote-summary"><article className="panel"><small>CAMPAIGNS IN VIEW</small><strong>{campaigns.length}</strong></article><article className="panel"><small>ACTIVE</small><strong>{totals.active}</strong></article><article className="panel"><small>CAMPAIGNS WITH SPEND</small><strong>{totals.withSpend}</strong><small>Spend is reported in each campaign currency</small></article><article className="panel"><small>ATTRIBUTED LEADS</small><strong>{performance?performance.leads:"—"}</strong><small>Selected campaign</small></article></div>
    {showForm&&<form className="panel quote-form" onSubmit={save}>
      <div className="panel-head"><div><p className="eyebrow">{editing?"EDIT CAMPAIGN":"NEW CAMPAIGN"}</p><h2>{editing?"Campaign settings":"Campaign details"}</h2></div><button type="button" className="filter" onClick={()=>setShowForm(false)}>Close ×</button></div>
      <div className="quote-form-grid">
        <label>Campaign name<input required minLength="2" maxLength="160" value={form.name} onChange={e=>setForm({...form,name:e.target.value})} placeholder="Spring product launch"/></label>
        <label>Channel<select value={form.channel} onChange={e=>setForm({...form,channel:e.target.value})}>{channels.map(x=><option key={x} value={x}>{x.replaceAll("_"," ")}</option>)}</select></label>
        <label>UTM source<input maxLength="100" value={form.source||""} onChange={e=>setForm({...form,source:e.target.value})} placeholder="google, linkedin, newsletter"/></label>
        <label>UTM medium<input maxLength="100" value={form.medium||""} onChange={e=>setForm({...form,medium:e.target.value})} placeholder="cpc, social, email"/></label>
        <label>UTM campaign code<input maxLength="120" value={form.campaign_code||""} onChange={e=>setForm({...form,campaign_code:e.target.value})} placeholder="spring-launch-2026"/></label>
        <label>UTM content<input maxLength="160" value={form.content||""} onChange={e=>setForm({...form,content:e.target.value})} placeholder="hero-banner-a"/></label>
        <label>UTM term<input maxLength="160" value={form.term||""} onChange={e=>setForm({...form,term:e.target.value})} placeholder="target keyword"/></label>
        <label>Landing page URL<input type="url" maxLength="1000" value={form.landing_url||""} onChange={e=>setForm({...form,landing_url:e.target.value})} placeholder="https://example.com/landing"/></label>
        <label>Budget<input type="number" min="0" step="0.01" required value={form.budget} onChange={e=>setForm({...form,budget:e.target.value})}/></label>
        <label>Actual spend<input type="number" min="0" step="0.01" required value={form.spend} onChange={e=>setForm({...form,spend:e.target.value})}/></label>
        <label>Currency<select value={form.currency} onChange={e=>setForm({...form,currency:e.target.value})}>{["USD","EUR","GBP","COP","CAD","AUD","MXN","BRL"].map(x=><option key={x}>{x}</option>)}</select></label>
        <label>Status<select value={form.status} onChange={e=>setForm({...form,status:e.target.value})}>{statuses.map(x=><option key={x}>{x}</option>)}</select></label>
        <label>Start date<input type="date" value={form.start_date||""} onChange={e=>setForm({...form,start_date:e.target.value})}/></label>
        <label>End date<input type="date" value={form.end_date||""} onChange={e=>setForm({...form,end_date:e.target.value})}/></label>
        <label className="quote-notes">Notes<textarea maxLength="5000" value={form.notes||""} onChange={e=>setForm({...form,notes:e.target.value})} placeholder="Audience, objectives, owner, context…"/></label>
      </div>
      <div className="form-actions"><button type="button" className="filter" onClick={()=>setShowForm(false)}>Cancel</button><button className="primary" disabled={busy}>{busy?"Saving…":editing?"Save campaign":"Create campaign"}</button></div>
    </form>}
    <div className="quote-workspace">
      <section className="panel quote-list"><div className="panel-head"><div><p className="eyebrow">CAMPAIGN REGISTER</p><h2>Campaigns</h2></div><button className="filter" onClick={load}>Refresh</button></div>
        <input className="ticket-search" placeholder="Search campaign, source or UTM code" value={search} onChange={e=>setSearch(e.target.value)}/>
        <select className="filter quote-status-filter" value={status} onChange={e=>setStatus(e.target.value)}><option value="all">All statuses</option>{statuses.map(x=><option key={x}>{x}</option>)}</select>
        {loading?<p className="muted">Loading campaigns…</p>:campaigns.length?campaigns.map(row=><button className={selected===row.id?"quote-row active":"quote-row"} key={row.id} onClick={()=>selectCampaign(row.id)}><span><strong>{row.name}</strong><small>{row.channel.replaceAll("_"," ")} · {row.source||"No source"} · {row.campaign_code||"No UTM code"}</small></span><b>{money(row.spend,row.currency)}</b><em className={"quote-status "+row.status}>{row.status}</em></button>):<div className="leads-state"><b>No campaigns yet</b><span>Create a campaign to begin recording spend and attribution.</span></div>}
      </section>
      <section className="panel quote-detail">{current&&performance?<><div className="panel-head"><div><p className="eyebrow">{current.channel.replaceAll("_"," ").toUpperCase()} · {current.campaign_code||"NO CAMPAIGN CODE"}</p><h2>{current.name}</h2></div><em className={"quote-status "+current.status}>{current.status}</em></div>
        <div className="quote-customer"><strong>{current.source||"Source not specified"}{current.medium?" / "+current.medium:""}</strong><span>{current.landing_url||"No landing page configured"}</span><small>{current.start_date||"No start"} → {current.end_date||"No end"} · {current.currency}</small></div>
        <div className="campaign-metrics"><article><small>LEADS</small><strong>{performance.leads}</strong></article><article><small>QUALIFIED</small><strong>{performance.qualified_leads}</strong></article><article><small>DEALS</small><strong>{performance.deals}</strong></article><article><small>WON DEALS</small><strong>{performance.won_deals}</strong></article></div>
        <div className="quote-totals"><div><span>Budget</span><strong>{money(current.budget,current.currency)}</strong></div><div><span>Spend</span><strong>{money(performance.spend,current.currency)}</strong></div><div><span>Attributed won revenue ("+current.currency+")</span><strong>{money(performance.same_currency_won_revenue,current.currency)}</strong></div><div><span>ROAS</span><strong>{performance.roas===null?"—":performance.roas+"×"}</strong></div><div><span>Cost per lead</span><strong>{performance.cost_per_lead===null?"—":money(performance.cost_per_lead,current.currency)}</strong></div></div>
        <div className="campaign-revenue-breakdown"><strong>Won revenue by currency</strong>{performance.won_revenue_by_currency.length?performance.won_revenue_by_currency.map(x=><span key={x.currency}>{money(x.amount,x.currency)}</span>):<small>No won revenue attributed yet</small>}</div>
        <div className="quote-actions"><button className="filter" disabled={busy} onClick={()=>startEdit(current)}>Edit campaign</button>{current.status!=="completed"&&<button className="filter" disabled={busy} onClick={()=>changeStatus(current.status==="active"?"paused":"active")}>{current.status==="active"?"Pause":"Activate"}</button>}{current.status!=="completed"&&<button className="primary" disabled={busy} onClick={()=>changeStatus("completed")}>Complete campaign</button>}</div>
      </>:<div className="ticket-empty"><h2>Select a campaign</h2><p className="muted">Review its acquisition metrics and attributed pipeline.</p></div>}</section>
    </div>
    <p className="analytics-disclaimer">Attribution model: a campaign is associated with a lead and can be reassigned by workspace users. A deal inherits campaign attribution through its linked lead. ROAS is calculated only when won revenue and campaign spend share the campaign currency; other deal currencies are reported separately. UTM values are stored on the campaign; automatic website click/session capture and multi-touch attribution are not included.</p>
  </section>;
}
