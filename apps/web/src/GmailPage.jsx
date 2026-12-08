import { useEffect, useState } from "react";

async function gmailFetch(path, options = {}) {
  const token = sessionStorage.getItem("krypta_token");
  const workspace = sessionStorage.getItem("krypta_workspace");
  const headers = { ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  if (workspace) headers["X-Workspace-ID"] = workspace;
  if (options.body) headers["Content-Type"] = "application/json";
  return fetch(path, { ...options, headers, credentials: "include" });
}

async function readError(response, fallback) {
  let data = {};
  try { data = await response.json(); } catch {}
  throw new Error(data.detail || fallback);
}

export default function GmailPage({ workspaceId, role }) {
  const [info, setInfo] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({ to: "", subject: "", body: "" });
  const canManage = role === "owner" || role === "admin";
  const canSend = ["owner", "admin", "member"].includes(role);

  async function load() {
    setLoading(true); setError("");
    try {
      const [response, historyResponse] = await Promise.all([gmailFetch("/api/v1/integrations/gmail/status"), gmailFetch("/api/v1/integrations/gmail/history?limit=25")]);
      if (!response.ok) await readError(response, "Unable to load Gmail status.");
      setInfo(await response.json());
      if (historyResponse.ok) setHistory(await historyResponse.json());
    } catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }

  useEffect(() => {
    load();
    const params = new URLSearchParams(window.location.search);
    if (params.get("integration") === "gmail") {
      setNotice(params.get("status") === "connected"
        ? "Gmail connected successfully."
        : params.get("status") === "denied"
          ? "Google authorization was cancelled."
          : "Gmail could not complete authorization. Check Google app settings and try again.");
      window.history.replaceState({}, "", window.location.pathname);
    }
  }, [workspaceId]);

  async function connect() {
    setBusy(true); setError("");
    try {
      const response = await gmailFetch("/api/v1/integrations/gmail/connect");
      if (!response.ok) await readError(response, "Unable to start Gmail authorization.");
      const data = await response.json();
      window.location.assign(data.authorization_url);
    } catch (err) { setError(err.message); setBusy(false); }
  }

  async function disconnect() {
    if (!window.confirm("Disconnect Gmail from this workspace?")) return;
    setBusy(true); setError("");
    try {
      const response = await gmailFetch("/api/v1/integrations/gmail/disconnect", { method: "DELETE" });
      if (!response.ok) await readError(response, "Unable to disconnect Gmail.");
      setNotice("Gmail disconnected. No messages or CRM records were deleted.");
      await load();
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  async function send(event) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      const response = await gmailFetch("/api/v1/integrations/gmail/send", {
        method: "POST", body: JSON.stringify(form)
      });
      if (!response.ok) await readError(response, "Unable to send email.");
      const result = await response.json();
      setNotice(`Email sent from ${result.from}.`);
      setForm({ to: "", subject: "", body: "" });
      await load();
    } catch (err) { setError(err.message); }
    finally { setBusy(false); }
  }

  return <section className="integration-page">
    <div className="leads-heading"><div><p className="eyebrow">CONNECTED WORKSPACE</p><h1>Gmail</h1><p className="muted">Send customer communication from your connected business inbox.</p></div></div>
    {error && <div className="leads-error">{error}</div>}
    {notice && <p className="success-note">{notice}</p>}
    <article className="panel integration-detail">
      <div className="integration-brand"><b className="hub">✉</b><div><h2>Google Gmail</h2><p className="muted">Workspace email connection</p></div><span className={info?.connected ? "connection-pill connected" : "connection-pill"}>{loading ? "Checking…" : info?.connected ? "Connected" : "Not connected"}</span></div>
      <p className="integration-description">Connect a Google account using OAuth. KRYPTA requests the Gmail send permission only, encrypts access and refresh tokens at rest, and refreshes access automatically. Email content is sent only when a workspace member submits the form below.</p>
      {info?.connected && <div className="integration-meta"><div><small>CONNECTED ACCOUNT</small><strong>{info.email_address}</strong></div><div><small>GRANTED PERMISSIONS</small><strong>{info.scopes.length} scope(s)</strong></div><div><small>CONNECTION STATUS</small><strong>{info.status}</strong></div></div>}
      {!info?.configured && <div className="setup-hint"><b>Setup required</b><span>Add GMAIL_CLIENT_ID, GMAIL_CLIENT_SECRET, GMAIL_REDIRECT_URI and GMAIL_TOKEN_ENCRYPTION_KEY to the API environment. Enable the Gmail API and register the exact OAuth redirect URI in Google Cloud.</span></div>}
      <div className="integration-actions">{info?.connected
        ? <button className="filter" onClick={disconnect} disabled={busy || !canManage}>Disconnect Gmail</button>
        : <button className="primary" onClick={connect} disabled={busy || loading || !info?.configured || !canManage}>{busy ? "Starting…" : "Connect Gmail →"}</button>}</div>
      {!canManage && <p className="muted">Only workspace owners and admins can connect or disconnect provider accounts.</p>}
    </article>
    {info?.connected && <article className="panel integration-detail">
      <div className="panel-head"><div><p className="eyebrow">COMPOSE</p><h2>Send an email</h2></div></div>
      {canSend ? <form className="lead-form" onSubmit={send}>
        <div className="lead-form-grid">
          <label>To<input type="email" required maxLength="320" value={form.to} onChange={e=>setForm({...form,to:e.target.value})} placeholder="customer@example.com"/></label>
          <label>Subject<input required maxLength="250" value={form.subject} onChange={e=>setForm({...form,subject:e.target.value})} placeholder="Following up on our conversation"/></label>
          <label className="lead-notes">Message<textarea required maxLength="20000" rows="7" value={form.body} onChange={e=>setForm({...form,body:e.target.value})} placeholder="Write your message…"/></label>
        </div>
        <div className="form-actions"><button className="primary" disabled={busy}>{busy ? "Sending…" : "Send email"}</button></div>
        <p className="demo-note">Sending is immediate. Review the recipient and message before submitting. Attachments, templates and automated sequences are not included in this first release.</p>
      </form> : <p className="muted">Your workspace role is read-only and cannot send email.</p>}
    </article>}
    <article className="panel sync-history"><div className="panel-head"><div><p className="eyebrow">MAIL ACTIVITY</p><h2>Recent sent messages</h2></div><button className="filter" onClick={load}>Refresh</button></div>
      {history.length === 0 ? <p className="muted">No email activity recorded yet.</p> : <div className="sync-runs">{history.map(item => <div className="sync-run" key={item.id}><div><strong>{item.subject}</strong><small>To: {item.recipient} · {new Date(item.created_at).toLocaleString()}</small></div><span className={"sync-status " + item.status}>{item.status}</span>{item.error_message && <small className="sync-error">{item.error_message}</small>}</div>)}</div>}
      <p className="demo-note">KRYPTA stores recipient, subject, delivery status and provider message ID—not the message body.</p>
    </article>
  </section>;
}
