import { useEffect, useState } from "react";

async function api(path, options = {}) {
  const token = sessionStorage.getItem("krypta_token"), workspace = sessionStorage.getItem("krypta_workspace");
  const headers = { ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspace) headers["X-Workspace-ID"] = workspace;
  if (options.body) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { ...options, headers, credentials: "include" });
  if (!response.ok) { let message = "Unable to complete this request."; try { message = (await response.json()).detail || message; } catch {} throw new Error(message); }
  return response.status === 204 ? null : response.json();
}
const emptyCompany = { name:"",domain:"",industry:"",website:"",phone:"",employee_count:"",notes:"" };
const emptyContact = { first_name:"",last_name:"",email:"",phone:"",job_title:"",company_id:"",status:"active",notes:"" };

export default function CompaniesPage({ workspaceId }) {
  const [tab,setTab]=useState("companies"), [companies,setCompanies]=useState([]), [contacts,setContacts]=useState([]);
  const [search,setSearch]=useState(""), [companyForm,setCompanyForm]=useState(emptyCompany), [contactForm,setContactForm]=useState(emptyContact);
  const [editing,setEditing]=useState(null), [showForm,setShowForm]=useState(false), [busy,setBusy]=useState(false);
  const [loading,setLoading]=useState(true), [error,setError]=useState("");
  const [companyDuplicates,setCompanyDuplicates]=useState([]),[contactDuplicates,setContactDuplicates]=useState([]),[leadDuplicates,setLeadDuplicates]=useState([]);
  async function load(){
    setLoading(true);setError("");
    try{
      const params=new URLSearchParams({limit:"250"});if(search.trim())params.set("search",search.trim());
      const [co,ct,cd,td,ld]=await Promise.all([api(`/api/v1/companies?${params}`),api(`/api/v1/contacts?${params}`),api("/api/v1/companies/duplicates"),api("/api/v1/contacts/duplicates"),api("/api/v1/leads/duplicates")]);
      setCompanies(co);setContacts(ct);setCompanyDuplicates(cd);setContactDuplicates(td);setLeadDuplicates(ld);
    }catch(err){setError(err.message);}finally{setLoading(false);}
  }
  useEffect(()=>{load();},[workspaceId,search]);

  async function mergeCandidate(kind,candidate){
    setBusy(true);setError("");
    try{
      const resource=kind==="company"?"companies":kind==="contact"?"contacts":"leads";
      const targetParam=kind==="company"?"target_company_id":kind==="contact"?"target_contact_id":"target_lead_id";
      const params=new URLSearchParams({[targetParam]:candidate.target_id});
      const preview=await api(`/api/v1/${resource}/${candidate.source_id}/merge-preview?${params}`);
      const countText=Object.entries(preview.counts||{}).map(([key,value])=>value+" "+key).join(", ");
      const fieldText=(preview.fields||[]).filter(x=>x.source!==null&&x.source!==undefined&&x.source!=="").map(x=>x.field+": "+(x.decision==="use_source"?"use source":x.decision==="combine_notes"?"combine both":"keep target")).join("; ");
      const conflictText=(preview.conflicts||[]).join("\n");
      const message="Merge \""+candidate.source_name+"\" into \""+candidate.target_name+"\"?\n\nLinked records: "+(countText||"none")+".\nField decisions: "+(fieldText||"keep target values")+".\n"+(conflictText?"Conflicts: "+conflictText+"\n":"")+"\nThe source record will be removed.";
      if(!preview.can_merge){setError(conflictText||"This merge needs conflict resolution first.");return;}
      if(!window.confirm(message))return;
      await api(`/api/v1/${resource}/${candidate.source_id}/merge?${params}`,{method:"POST"});
      await load();
    }catch(err){setError(err.message);}finally{setBusy(false);}
  }
  function create(){setEditing(null);setCompanyForm(emptyCompany);setContactForm(emptyContact);setShowForm(true);setError("");}
  function edit(row){setEditing(row);if(tab==="companies")setCompanyForm({...emptyCompany,...row,employee_count:row.employee_count??""});else setContactForm({...emptyContact,...row,company_id:row.company_id||""});setShowForm(true);setError("");}
  async function save(event){
    event.preventDefault();setBusy(true);setError("");
    try{
      const isCompany=tab==="companies";
      const data=isCompany?{...companyForm,domain:companyForm.domain||null,industry:companyForm.industry||null,website:companyForm.website||null,phone:companyForm.phone||null,employee_count:companyForm.employee_count===""?null:Number(companyForm.employee_count),notes:companyForm.notes||null}:{...contactForm,company_id:contactForm.company_id||null,phone:contactForm.phone||null,job_title:contactForm.job_title||null,notes:contactForm.notes||null};
      const path=isCompany?"/api/v1/companies":"/api/v1/contacts";
      await api(editing?`${path}/${editing.id}`:path,{method:editing?"PATCH":"POST",body:JSON.stringify(data)});
      setShowForm(false);setEditing(null);await load();
    }catch(err){setError(err.message);}finally{setBusy(false);}
  }
  async function remove(row){
    const label=tab==="companies"?row.name:`${row.first_name} ${row.last_name}`;
    if(!window.confirm(`Delete ${label}? This cannot be undone.`))return;
    try{await api(`/api/v1/${tab}/${row.id}`,{method:"DELETE"});await load();}catch(err){setError(err.message);}
  }
  const companyById=Object.fromEntries(companies.map(row=>[row.id,row.name]));
  return <section className="companies-page">
    <div className="leads-heading"><div><p className="eyebrow">CUSTOMER RELATIONSHIP MANAGEMENT</p><h1>Companies & contacts</h1><p className="muted">Build a customer directory and connect people to the organizations they represent.</p></div><button className="primary" onClick={create}>＋ Add {tab==="companies"?"company":"contact"}</button></div>
    <div className="companies-toolbar"><div className="companies-tabs"><button className={tab==="companies"?"active":""} onClick={()=>{setTab("companies");setShowForm(false);}}>Companies <b>{companies.length}</b></button><button className={tab==="contacts"?"active":""} onClick={()=>{setTab("contacts");setShowForm(false);}}>Contacts <b>{contacts.length}</b></button></div><input className="ticket-search" aria-label="Search directory" value={search} onChange={e=>setSearch(e.target.value)} placeholder="Search name, domain, email or role…"/></div>
    {error&&<div className="form-error" role="alert">{error}</div>}

    {(companyDuplicates.length>0||contactDuplicates.length>0||leadDuplicates.length>0)&&<div className="panel companies-duplicates">
      <div className="panel-head"><div><p className="eyebrow">DATA QUALITY</p><h2>Possible duplicate records</h2><p className="muted">Review each match before merging. Merges are permanent and preserve linked CRM history.</p></div><span className="connection-pill">{companyDuplicates.length+contactDuplicates.length+leadDuplicates.length} candidates</span></div>
      {companyDuplicates.length>0&&<div className="duplicate-group"><h3>Companies</h3>{companyDuplicates.map((item,index)=><div className="duplicate-row" key={item.source_id+item.target_id}><div><strong>{item.source_name}</strong><span> → {item.target_name}</span><small>{item.match_basis==="matching_domain"?"Normalized website domain · "+item.confidence+"% confidence":"Same normalized company name · "+item.confidence+"% confidence"}</small></div><button className="filter" disabled={busy} onClick={()=>mergeCandidate("company",item)}>Merge into {item.target_name}</button></div>)}</div>}
      {leadDuplicates.length>0&&<div className="duplicate-group"><h3>Leads</h3>{leadDuplicates.map(item=><div className="duplicate-row" key={item.source_id+item.target_id}><div><strong>{item.source_name}</strong><span> → {item.target_name}</span><small>Exact normalized email · {item.confidence}% confidence</small></div><button className="filter" disabled={busy} onClick={()=>mergeCandidate("lead",item)}>Merge into {item.target_name}</button></div>)}</div>}\n      {contactDuplicates.length>0&&<div className="duplicate-group"><h3>Contacts</h3>{contactDuplicates.map(item=><div className="duplicate-row" key={item.source_id+item.target_id}><div><strong>{item.source_name}</strong><span> → {item.target_name}</span><small>{item.match_basis==="matching_email"?"Same email address · "+item.confidence+"% confidence":"Same normalized name and phone · "+item.confidence+"% confidence"}</small></div><button className="filter" disabled={busy} onClick={()=>mergeCandidate("contact",item)}>Merge into {item.target_name}</button></div>)}</div>}
    </div>}
    {showForm&&<form className="panel companies-form" onSubmit={save}><div className="panel-head"><div><p className="eyebrow">{editing?"UPDATE RECORD":"NEW RECORD"}</p><h2>{editing?"Edit":"Create"} {tab==="companies"?"company":"contact"}</h2></div><button type="button" className="filter" onClick={()=>setShowForm(false)}>Close ×</button></div>
      {tab==="companies"?<div className="companies-form-grid">
        <label>Company name<input required minLength="2" maxLength="180" value={companyForm.name} onChange={e=>setCompanyForm({...companyForm,name:e.target.value})}/></label>
        <label>Website domain<input maxLength="253" value={companyForm.domain} onChange={e=>setCompanyForm({...companyForm,domain:e.target.value})} placeholder="example.com"/></label>
        <label>Industry<input maxLength="100" value={companyForm.industry} onChange={e=>setCompanyForm({...companyForm,industry:e.target.value})}/></label>
        <label>Website URL<input type="url" maxLength="500" value={companyForm.website} onChange={e=>setCompanyForm({...companyForm,website:e.target.value})} placeholder="https://example.com"/></label>
        <label>Phone<input maxLength="40" value={companyForm.phone} onChange={e=>setCompanyForm({...companyForm,phone:e.target.value})}/></label>
        <label>Employees<input type="number" min="0" max="100000000" value={companyForm.employee_count} onChange={e=>setCompanyForm({...companyForm,employee_count:e.target.value})}/></label>
        <label className="companies-notes">Notes<textarea maxLength="5000" value={companyForm.notes} onChange={e=>setCompanyForm({...companyForm,notes:e.target.value})}/></label>
      </div>:<div className="companies-form-grid">
        <label>First name<input required maxLength="80" value={contactForm.first_name} onChange={e=>setContactForm({...contactForm,first_name:e.target.value})}/></label>
        <label>Last name<input required maxLength="80" value={contactForm.last_name} onChange={e=>setContactForm({...contactForm,last_name:e.target.value})}/></label>
        <label>Email<input required type="email" maxLength="254" value={contactForm.email} onChange={e=>setContactForm({...contactForm,email:e.target.value})}/></label>
        <label>Company<select value={contactForm.company_id} onChange={e=>setContactForm({...contactForm,company_id:e.target.value})}><option value="">No company</option>{companies.map(row=><option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
        <label>Phone<input maxLength="40" value={contactForm.phone} onChange={e=>setContactForm({...contactForm,phone:e.target.value})}/></label>
        <label>Job title<input maxLength="120" value={contactForm.job_title} onChange={e=>setContactForm({...contactForm,job_title:e.target.value})}/></label>
        <label>Status<select value={contactForm.status} onChange={e=>setContactForm({...contactForm,status:e.target.value})}><option value="active">Active</option><option value="inactive">Inactive</option></select></label>
        <label className="companies-notes">Notes<textarea maxLength="5000" value={contactForm.notes} onChange={e=>setContactForm({...contactForm,notes:e.target.value})}/></label>
      </div>}
      <div className="form-actions"><button type="button" className="filter" onClick={()=>setShowForm(false)}>Cancel</button><button className="primary" disabled={busy}>{busy?"Saving…":editing?"Save changes":"Create record"}</button></div>
    </form>}
    <div className="panel companies-table-wrap">{loading?<div className="leads-state">Loading customer directory…</div>:tab==="companies"?(companies.length?<table className="leads-table"><thead><tr><th>COMPANY</th><th>DOMAIN</th><th>INDUSTRY</th><th>EMPLOYEES</th><th>CONTACTS</th><th/></tr></thead><tbody>{companies.map(row=><tr key={row.id}><td><strong>{row.name}</strong><small>{row.website||"—"}</small></td><td>{row.domain||"—"}</td><td>{row.industry||"—"}</td><td>{row.employee_count??"—"}</td><td>{contacts.filter(x=>x.company_id===row.id).length}</td><td><button className="filter" onClick={()=>edit(row)}>Edit</button> <button className="delete-lead" onClick={()=>remove(row)} aria-label={`Delete ${row.name}`}>×</button></td></tr>)}</tbody></table>:<div className="leads-state"><b>No companies yet</b><span>Add an organization to start your customer directory.</span></div>):(contacts.length?<table className="leads-table"><thead><tr><th>CONTACT</th><th>COMPANY</th><th>JOB TITLE</th><th>PHONE</th><th>STATUS</th><th/></tr></thead><tbody>{contacts.map(row=><tr key={row.id}><td><strong>{row.first_name} {row.last_name}</strong><small>{row.email}</small></td><td>{companyById[row.company_id]||"—"}</td><td>{row.job_title||"—"}</td><td>{row.phone||"—"}</td><td><span className={`connection-pill ${row.status==="active"?"connected":""}`}>{row.status}</span></td><td><button className="filter" onClick={()=>edit(row)}>Edit</button> <button className="delete-lead" onClick={()=>remove(row)} aria-label={`Delete ${row.first_name}`}>×</button></td></tr>)}</tbody></table>:<div className="leads-state"><b>No contacts yet</b><span>Add people and optionally associate them with a company.</span></div>)}</div>
    <p className="demo-note">Workspace-scoped records · Company deletion preserves contacts by clearing their company association · Duplicate company names and contact emails are rejected.</p>
  </section>;
}
