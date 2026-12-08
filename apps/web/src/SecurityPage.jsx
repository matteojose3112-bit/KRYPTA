import { useCallback, useEffect, useState } from "react";

async function securityFetch(path, options = {}) {
  const token = sessionStorage.getItem("krypta_token");
  const headers = { ...(options.headers || {}) };
  if (token) headers.Authorization = `Bearer ${token}`;
  let response = await fetch(path, { ...options, headers, credentials: "include" });
  if (response.status === 401 && path !== "/api/v1/auth/refresh") {
    const refreshed = await fetch("/api/v1/auth/refresh", { method: "POST", credentials: "include" }).catch(() => null);
    if (refreshed?.ok) {
      const session = await refreshed.json();
      if (session.access_token) sessionStorage.setItem("krypta_token", session.access_token);
      headers.Authorization = `Bearer ${session.access_token}`;
      response = await fetch(path, { ...options, headers, credentials: "include" });
    }
  }
  if (!response.ok) {
    let message = "Unable to update account security.";
    try { message = (await response.json()).detail || message; } catch {}
    throw new Error(message);
  }
  return response.status === 204 ? null : response.json();
}

export default function SecurityPage({ onLogout }) {
  const [sessions, setSessions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const load = useCallback(async () => {
    setLoading(true); setError("");
    try { setSessions(await securityFetch("/api/v1/auth/sessions")); }
    catch (err) { setError(err.message); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function revoke(id, current) {
    setBusy(id); setError("");
    try {
      await securityFetch(`/api/v1/auth/sessions/${id}`, { method: "DELETE" });
      if (current) onLogout();
      else await load();
    } catch (err) { setError(err.message); }
    finally { setBusy(""); }
  }
  async function revokeAll() {
    setBusy("all"); setError("");
    try { await securityFetch("/api/v1/auth/logout-all", { method: "POST" }); onLogout(); }
    catch (err) { setError(err.message); }
    finally { setBusy(""); }
  }

  return <section className="security-page">
    <div className="leads-heading"><div><p className="eyebrow">ACCOUNT PROTECTION</p><h1>Account security</h1><p className="muted">Review active sign-in sessions and revoke access you no longer recognize.</p></div><button className="filter" onClick={load} disabled={loading}>↻ Refresh</button></div>
    <article className="panel security-panel">
      <div className="panel-head"><div><p className="eyebrow">ACTIVE SESSIONS</p><h2>Signed-in devices</h2></div><span className="role-pill">{sessions.length} active</span></div>
      <p className="muted security-explainer">Sessions expire automatically. Signing out a session revokes its refresh credential and invalidates its access tokens immediately.</p>
      {error && <div className="leads-error" role="alert">{error}</div>}
      {loading ? <div className="leads-state">Loading sessions…</div> : sessions.length === 0 ? <div className="leads-state"><b>No active sessions found</b></div> :
        <div className="security-session-list">{sessions.map(session => <div className="security-session" key={session.id}>
          <span className="session-device">⌘</span>
          <span className="session-info"><strong>{session.current ? "This device" : "Signed-in device"}</strong><small>Started {new Date(session.created_at).toLocaleString()}</small><small>{session.last_used_at ? `Last refreshed ${new Date(session.last_used_at).toLocaleString()}` : "No refresh activity yet"}</small></span>
          {session.current ? <span className="connection-pill connected">Current</span> : <button className="filter" disabled={busy===session.id} onClick={() => revoke(session.id, false)}>{busy===session.id ? "Revoking…" : "Revoke"}</button>}
        </div>)}</div>}
      <div className="security-footer"><button className="filter danger-action" disabled={busy==="all" || sessions.length===0} onClick={revokeAll}>{busy==="all" ? "Signing out…" : "Sign out all devices"}</button></div>
    </article>
    <article className="panel security-panel">
      <p className="eyebrow">CREDENTIAL SAFETY</p><h2>Password recovery</h2>
      <p className="muted security-explainer">If you suspect your password has been exposed, use the sign-in screen’s “Forgot password” flow. A successful reset revokes every active session.</p>
    </article>
  </section>;
}
