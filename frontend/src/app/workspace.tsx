"use client";

import { ChangeEvent, FormEvent, useEffect, useState } from "react";

type Collection = { id: string; name: string; slug: string; description: string | null };
type DocumentItem = { id: string; collection_id: string; title: string; status: string; created_at: string };
type IngestionJob = { id: string; document_id: string; status: string; error_message: string | null };
type Conversation = { id: string; title: string; message_count: number; updated_at: string };
type Member = { user_id: string; email: string; display_name: string; role: string };
type AuditEvent = { id: string; actor_user_id: string | null; action: string; resource_type: string; resource_id: string | null; created_at: string };
type Citation = { source_id: string; document_title: string | null; source_filename: string | null; page_start: number | null; page_end: number | null };
type SearchHit = { chunk_id: string; document_title: string | null; source_filename: string | null; content: string; score: number; page_start: number | null; page_end: number | null };
type SearchResult = { mode: string; diagnostics: { total_ms: number; reranked: boolean }; results: SearchHit[] };
type AnswerResult = { answer: string; abstained: boolean; reason: string | null; citations: Citation[]; conversation_id: string };

async function api<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api/backend${path}`, { ...init, headers, credentials: "same-origin" });
  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail ?? `Request failed (${response.status})`);
  return payload as T;
}

export default function Workspace() {
  const [authenticated, setAuthenticated] = useState(false);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [organizationName, setOrganizationName] = useState("");
  const [registerMode, setRegisterMode] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [collections, setCollections] = useState<Collection[]>([]);
  const [selectedCollectionId, setSelectedCollectionId] = useState("");
  const [documents, setDocuments] = useState<DocumentItem[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [members, setMembers] = useState<Member[]>([]);
  const [auditEvents, setAuditEvents] = useState<AuditEvent[]>([]);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newMemberEmail, setNewMemberEmail] = useState("");
  const [newMemberRole, setNewMemberRole] = useState("member");
  const [collectionName, setCollectionName] = useState("");
  const [collectionSlug, setCollectionSlug] = useState("");
  const [uploadJob, setUploadJob] = useState<IngestionJob | null>(null);
  const [query, setQuery] = useState("");
  const [searchResult, setSearchResult] = useState<SearchResult | null>(null);
  const [answerResult, setAnswerResult] = useState<AnswerResult | null>(null);
  const [activeConversation, setActiveConversation] = useState<{ title: string; messages: { role: string; content: string; citations?: Citation[] }[] } | null>(null);

  async function signIn() {
    const result = await fetch("/api/session/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email, password }),
      credentials: "same-origin",
    });
    const payload = await result.json().catch(() => ({}));
    if (!result.ok) throw new Error(payload.detail ?? "Sign in failed");
    setAuthenticated(true);
    setError("");
    setNotice("Signed in with a secure HttpOnly session.");
  }

  async function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (registerMode) {
        const response = await fetch("/api/session/register", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            email,
            password,
            display_name: displayName,
            organization_name: organizationName,
          }),
          credentials: "same-origin",
        });
        const payload = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(payload.detail ?? "Registration failed");
        setRegisterMode(false);
        await signIn();
      } else {
        await signIn();
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Authentication failed");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    let active = true;
    fetch("/api/session", { credentials: "same-origin" })
      .then((response) => {
        if (active && response.ok) setAuthenticated(true);
      })
      .catch(() => undefined);
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!authenticated) return;
    let active = true;
    Promise.all([
      api<Collection[]>("/collections"),
      api<Conversation[]>("/conversations"),
      api<Member[]>("/members"),
    ]).then(([nextCollections, nextConversations, nextMembers]) => {
      if (!active) return;
      setCollections(nextCollections);
      setConversations(nextConversations);
      setMembers(nextMembers);
      api<AuditEvent[]>("/audit-events?limit=30")
        .then((events) => { if (active) setAuditEvents(events); })
        .catch(() => { if (active) setAuditEvents([]); });
      setSelectedCollectionId((current) => current || nextCollections[0]?.id || "");
    }).catch(async (reason) => {
      if (active) {
        setError(reason instanceof Error ? reason.message : "Could not load workspace");
        await fetch("/api/session/logout", { method: "POST", credentials: "same-origin" });
        setAuthenticated(false);
        setSelectedCollectionId("");
      }
    });
    return () => { active = false; };
  }, [authenticated]);

  useEffect(() => {
    if (!authenticated || !selectedCollectionId) {
      setDocuments([]);
      return;
    }
    let active = true;
    api<DocumentItem[]>(`/documents?collection_id=${encodeURIComponent(selectedCollectionId)}`)
      .then((items) => { if (active) setDocuments(items); })
      .catch((reason) => { if (active) setError(reason instanceof Error ? reason.message : "Could not load documents"); });
    return () => { active = false; };
  }, [authenticated, selectedCollectionId]);

  async function createCollection(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!authenticated) return;
    setBusy(true);
    setError("");
    try {
      const created = await api<Collection>("/collections", {
        method: "POST",
        body: JSON.stringify({ name: collectionName, slug: collectionSlug, description: "" }),
      });
      setCollections((items) => [created, ...items]);
      setSelectedCollectionId(created.id);
      setCollectionName("");
      setCollectionSlug("");
      setNotice("Collection created.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not create collection");
    } finally {
      setBusy(false);
    }
  }

  async function uploadDocument(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !authenticated || !selectedCollectionId) return;
    setBusy(true);
    setError("");
    const body = new FormData();
    body.append("file", file);
    try {
      const result = await api<{ document: DocumentItem; job: IngestionJob }>(
        `/documents?collection_id=${encodeURIComponent(selectedCollectionId)}`, { method: "POST", body }
      );
      setDocuments((items) => [result.document, ...items]);
      setUploadJob(result.job);
      setNotice("Document uploaded. Ingestion is queued.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Upload failed");
    } finally {
      setBusy(false);
    }
  }

  async function deleteDocument(documentId: string, title: string) {
    if (!authenticated || !window.confirm(`Delete document "${title}"? This removes it from future retrieval.`)) return;
    try {
      await api<{ status: string }>(`/documents/${documentId}`, { method: "DELETE" });
      setDocuments((items) => items.filter((item) => item.id !== documentId));
      setNotice("Document deletion was queued.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not delete document");
    }
  }

  async function refreshJob() {
    if (!authenticated || !uploadJob) return;
    try {
      const job = await api<IngestionJob>(`/documents/jobs/${uploadJob.id}`);
      setUploadJob(job);
      setDocuments((items) => items.map((item) => item.id === job.document_id ? { ...item, status: job.status === "completed" ? "ready" : job.status } : item));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not refresh ingestion status");
    }
  }

  useEffect(() => {
    if (!authenticated || !uploadJob || !["queued", "processing"].includes(uploadJob.status)) return;
    let active = true;
    const timer = window.setInterval(() => {
      api<IngestionJob>(`/documents/jobs/${uploadJob.id}`).then((job) => {
        if (!active) return;
        setUploadJob(job);
        setDocuments((items) => items.map((item) => item.id === job.document_id ? { ...item, status: job.status === "completed" ? "ready" : job.status } : item));
      }).catch((reason) => { if (active) setError(reason instanceof Error ? reason.message : "Could not refresh ingestion status"); });
    }, 2500);
    return () => { active = false; window.clearInterval(timer); };
  }, [authenticated, uploadJob?.id, uploadJob?.status]);
  async function previewDocument(documentId: string) {
    if (!authenticated) return;
    const previewWindow = window.open("about:blank", "_blank");
    try {
      const response = await fetch(`/api/backend/documents/${documentId}/preview`, {
        credentials: "same-origin",
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail ?? `Preview failed (${response.status})`);
      }
      const url = URL.createObjectURL(await response.blob());
      if (previewWindow) previewWindow.location.href = url;
      else {
        const link = document.createElement("a");
        link.href = url;
        link.target = "_blank";
        link.rel = "noopener";
        link.click();
      }
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (reason) {
      previewWindow?.close();
      setError(reason instanceof Error ? reason.message : "Preview failed");
    }
  }

  async function downloadDocument(documentId: string, title: string) {
    if (!authenticated) return;
    try {
      const response = await fetch(`/api/backend/documents/${documentId}/download`, {
        credentials: "same-origin",
      });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.detail ?? `Download failed (${response.status})`);
      }
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement("a");
      link.href = url;
      const disposition = response.headers.get("content-disposition") ?? "";
      const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] ?? title;
      link.download = filename;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Download failed");
    }
  }

  async function runSearch(answerMode: boolean) {
    if (!authenticated || !selectedCollectionId || !query.trim()) return;
    setBusy(true);
    setError("");
    setSearchResult(null);
    setAnswerResult(null);
    try {
      if (answerMode) {
        const result = await api<AnswerResult>("/answers", {
          method: "POST",
          body: JSON.stringify({ query, collection_ids: [selectedCollectionId], limit: 10 }),
        });
        setAnswerResult(result);
        setConversations((items) => [{ id: result.conversation_id, title: query.slice(0, 80), message_count: 2, updated_at: new Date().toISOString() }, ...items.filter((item) => item.id !== result.conversation_id)]);
      } else {
        const result = await api<SearchResult>("/search", {
          method: "POST",
          body: JSON.stringify({ query, collection_ids: [selectedCollectionId], limit: 10 }),
        });
        setSearchResult(result);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Search failed");
    } finally {
      setBusy(false);
    }
  }

  async function addMember(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!authenticated) return;
    try {
      const member = await api<Member>("/members", {
        method: "POST",
        body: JSON.stringify({ email: newMemberEmail, role: newMemberRole }),
      });
      setMembers((items) => [...items, member]);
      setNewMemberEmail("");
      setNewMemberRole("member");
      setNotice("Existing user added to the organization.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not add member");
    }
  }

  async function removeMember(userId: string, memberEmail: string) {
    if (!authenticated || !window.confirm(`Remove ${memberEmail} from this organization?`)) return;
    try {
      await api<void>(`/members/${userId}`, { method: "DELETE" });
      setMembers((items) => items.filter((item) => item.user_id !== userId));
      if (memberEmail.toLowerCase() === email.toLowerCase()) {
        await fetch("/api/session/logout", { method: "POST", credentials: "same-origin" });
        setAuthenticated(false);
        setSelectedCollectionId("");
        setCollections([]);
        setDocuments([]);
        setConversations([]);
        setMembers([]);
        setAuditEvents([]);
        setActiveConversation(null);
        setNotice("Your organization membership was removed. Sign in again with another organization.");
      } else {
        setNotice("Organization membership removed.");
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not remove member");
    }
  }

  async function updateMemberRole(userId: string, role: string) {
    if (!authenticated) return;
    try {
      const updated = await api<Member>(`/members/${userId}`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
      });
      setMembers((items) => items.map((item) => item.user_id === userId ? updated : item));
      setNotice("Member role updated.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not update member role");
    }
  }

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!authenticated) return;
    setBusy(true);
    setError("");
    try {
      await api<void>("/auth/change-password", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
      });
      await fetch("/api/session/logout", { method: "POST", credentials: "same-origin" });
      setAuthenticated(false);
      setSelectedCollectionId("");
      setCollections([]);
      setDocuments([]);
      setConversations([]);
      setMembers([]);
      setAuditEvents([]);
      setActiveConversation(null);
      setSearchResult(null);
      setAnswerResult(null);
      setCurrentPassword("");
      setNewPassword("");
      setNotice("Password changed. All existing sessions were revoked; please sign in again.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Password change failed");
    } finally {
      setBusy(false);
    }
  }

  async function openConversation(id: string) {
    if (!authenticated) return;
    try {
      const detail = await api<{ title: string; messages: { role: string; content: string; citations?: Citation[] }[] }>(`/conversations/${id}`);
      setActiveConversation(detail);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load conversation");
    }
  }

  if (!authenticated) {
    return (
      <main className="auth-shell">
        <section className="auth-card">
          <div className="brand auth-brand"><div className="brand-mark">E</div><div><strong>EnterpriseRAG</strong><span>KNOWLEDGE WORKSPACE</span></div></div>
          <div className="eyebrow">SECURE ORGANIZATIONAL KNOWLEDGE</div>
          <h1>{registerMode ? "Create your workspace" : "Welcome back."}</h1>
          <p className="auth-intro">Access private documents, search authorized collections, and get evidence-linked answers.</p>
          <form onSubmit={submitAuth} className="form-stack">
            <label>Email<input type="email" required value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="email" /></label>
            <label>Password<input type="password" required minLength={registerMode ? 12 : 1} value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={registerMode ? "new-password" : "current-password"} /></label>
            {registerMode && <>
              <label>Your name<input required value={displayName} onChange={(event) => setDisplayName(event.target.value)} /></label>
              <label>Organization name<input required value={organizationName} onChange={(event) => setOrganizationName(event.target.value)} /></label>
            </>}
            <button className="primary-button full-button" disabled={busy}>{busy ? "Please wait…" : registerMode ? "Create account" : "Sign in"}</button>
          </form>
          <button className="text-button" type="button" onClick={() => { setRegisterMode(!registerMode); setError(""); }}>
            {registerMode ? "Already registered? Sign in" : "Create a new organization"}
          </button>
          {notice && <p className="success-notice" role="status">{notice}</p>}
          {error && <p className="error-message" role="alert">{error}</p>}
          <p className="session-note">The session uses an HttpOnly, SameSite cookie, is restored on refresh, and expires or ends on sign out.</p>
        </section>
      </main>
    );
  }

  return (
    <main className="workspace live-workspace">
      <aside className="sidebar">
        <div className="brand"><div className="brand-mark">E</div><div><strong>EnterpriseRAG</strong><span>KNOWLEDGE WORKSPACE</span></div></div>
        <div className="workspace-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          <a className="nav-item active" href="#overview"><span>▦</span> Overview</a>
          <a className="nav-item" href="#collections"><span>▤</span> Collections</a>
          <a className="nav-item" href="#documents"><span>▧</span> Documents</a>
          <a className="nav-item" href="#search"><span>⌕</span> Search & answers</a>
          <a className="nav-item" href="#history"><span>◷</span> History</a>
          <a className="nav-item" href="#administration"><span>⚙</span> Administration</a>
        </nav>
        <div className="sidebar-bottom">
          <div className="tenant-card"><span className="tenant-avatar">U</span><div><strong>{email}</strong><small>Authenticated workspace</small></div></div>
          <button className="signout-button" onClick={() => { void fetch("/api/session/logout", { method: "POST", credentials: "same-origin" }); setAuthenticated(false); setSelectedCollectionId(""); setCollections([]); setDocuments([]); setConversations([]); setMembers([]); setAuditEvents([]); setActiveConversation(null); setSearchResult(null); setAnswerResult(null); }}>Sign out</button>
        </div>
      </aside>

      <section className="main-panel" id="overview">
        <header className="topbar"><div className="breadcrumbs">Workspace <span>/</span> Overview</div><div className="topbar-actions"><span className="environment"><i className="live-dot" /> LIVE API</span><div className="user-avatar">U</div></div></header>
        <div className="content">
          <div className="eyebrow">KNOWLEDGE OPERATIONS</div>
          <div className="page-heading"><div><h1>Your knowledge, connected.</h1><p>Manage permission-aware collections and retrieve evidence from your documents.</p></div><label className="primary-button upload-button">＋ Add documents<input type="file" accept=".pdf,.docx,.xlsx,.txt,.md,.markdown,.json,.jsonl" onChange={uploadDocument} disabled={busy || !selectedCollectionId} /></label></div>
          {notice && <div className="success-notice" role="status">{notice}</div>}
          {error && <div className="error-notice" role="alert">{error}</div>}
          <div className="stats-grid">
            <article className="stat-card"><div className="stat-top"><span>Collections</span><span className="stat-icon">▤</span></div><strong>{collections.length}</strong><small>Visible to this account</small></article>
            <article className="stat-card"><div className="stat-top"><span>Documents</span><span className="stat-icon">▧</span></div><strong>{documents.length}</strong><small>In selected collection</small></article>
            <article className="stat-card"><div className="stat-top"><span>Conversations</span><span className="stat-icon">◷</span></div><strong>{conversations.length}</strong><small>Your saved history</small></article>
            <article className="stat-card"><div className="stat-top"><span>API session</span><span className="stat-icon">✓</span></div><strong>Active</strong><small>HttpOnly session cookie</small></article>
          </div>

          <div className="section-heading" id="collections"><div><h2>Knowledge collections</h2><p>Only collections authorized for your active organization are listed.</p></div></div>
          <div className="workspace-grid">
            <section className="panel-card">
              <div className="panel-heading"><div><h2>Collections</h2><p>Select a collection to manage its documents.</p></div></div>
              <label className="field-label">Active collection<select value={selectedCollectionId} onChange={(event) => setSelectedCollectionId(event.target.value)}><option value="">Select a collection</option>{collections.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
              <div className="collection-list">{collections.map((item) => <button key={item.id} className={selectedCollectionId === item.id ? "collection-row selected" : "collection-row"} onClick={() => setSelectedCollectionId(item.id)}><span className="collection-icon">▤</span><span><strong>{item.name}</strong><small>{item.slug}</small></span><span className="row-arrow">→</span></button>)}</div>
            </section>
            <section className="panel-card">
              <div className="panel-heading"><div><h2>Create collection</h2><p>Owner/admin permission is required by the API.</p></div></div>
              <form className="form-stack compact-form" onSubmit={createCollection}>
                <label>Collection name<input required maxLength={160} value={collectionName} onChange={(event) => setCollectionName(event.target.value)} /></label>
                <label>URL slug<input required pattern="[a-z0-9]+(?:-[a-z0-9]+)*" maxLength={80} value={collectionSlug} onChange={(event) => setCollectionSlug(event.target.value)} placeholder="company-policies" /></label>
                <button className="secondary-button" disabled={busy}>Create collection</button>
              </form>
            </section>
          </div>

          <section className="panel-card section-card" id="documents">
            <div className="panel-heading"><div><h2>Documents</h2><p>Upload PDF, DOCX, XLSX, TXT, Markdown, JSON or JSONL files and inspect ingestion state.</p></div><span className="muted-label">{documents.length} ITEMS</span></div>
            {uploadJob && <div className="job-status"><span>Latest ingestion: <strong>{uploadJob.status}</strong>{uploadJob.error_message ? ` — ${uploadJob.error_message}` : ""}</span><button className="secondary-button" onClick={refreshJob}>Refresh status</button></div>}
            {documents.length === 0 ? <div className="empty-state"><strong>No documents in this collection</strong><p>Select a collection and upload PDF, DOCX, XLSX, TXT, Markdown, JSON or JSONL.</p></div> : <div className="data-list">{documents.map((item) => <div className="data-row" key={item.id}><span className="document-glyph">▧</span><span className="data-main"><strong>{item.title}</strong><small>{item.id}</small></span><span className={item.status === "ready" ? "status-pill ready" : "status-pill"}>{item.status}</span><div className="document-actions"><button className="small-link" onClick={() => void previewDocument(item.id)}>Preview</button><button className="small-link" onClick={() => void downloadDocument(item.id, item.title)}>Download</button><button className="small-link danger-link" onClick={() => void deleteDocument(item.id, item.title)}>Delete</button></div></div>)}</div>}
          </section>

          <section className="panel-card section-card" id="search">
            <div className="panel-heading"><div><h2>Search and grounded answers</h2><p>Search uses your authorized collection scope. Answers require a configured generation provider.</p></div></div>
            <label className="field-label">Question<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="What is our document retention policy?" onKeyDown={(event) => { if (event.key === "Enter") void runSearch(false); }} /></label>
            <div className="action-row"><button className="secondary-button" disabled={busy || !selectedCollectionId} onClick={() => void runSearch(false)}>Search evidence</button><button className="primary-button" disabled={busy || !selectedCollectionId} onClick={() => void runSearch(true)}>Generate grounded answer</button></div>
            {searchResult && <div className="result-block"><div className="result-meta">Mode: {searchResult.mode} · {searchResult.results.length} results · {searchResult.diagnostics.total_ms.toFixed(1)} ms · Reranked: {String(searchResult.diagnostics.reranked)}</div>{searchResult.results.map((hit) => <article className="evidence-card" key={hit.chunk_id}><strong>{hit.document_title ?? hit.source_filename ?? "Source"}</strong><small>{hit.source_filename} · pages {hit.page_start ?? "—"}–{hit.page_end ?? "—"}</small><p>{hit.content}</p></article>)}</div>}
            {answerResult && <div className="answer-card"><div className="result-meta">{answerResult.abstained ? `Abstained: ${answerResult.reason ?? "insufficient evidence"}` : "Grounded answer"}</div><p>{answerResult.answer || (answerResult.abstained ? "No relevant evidence was found in the selected documents. Check document ingestion and search diagnostics." : "The answer service returned an empty response. Please retry.")}</p>{answerResult.citations.map((citation) => <div className="citation-row" key={citation.source_id}><strong>[{citation.source_id}]</strong> {citation.document_title ?? citation.source_filename} · pages {citation.page_start ?? "—"}–{citation.page_end ?? "—"}</div>)}</div>}
          </section>

          <section className="panel-card section-card" id="history">
            <div className="panel-heading"><div><h2>Conversation history</h2><p>Saved conversations are private to the authenticated user in this tenant.</p></div></div>
            <div className="history-layout"><div className="history-list">{conversations.map((item) => <button className="history-item" key={item.id} onClick={() => void openConversation(item.id)}><strong>{item.title}</strong><small>{item.message_count} messages</small></button>)}</div>{activeConversation && <div className="conversation-view"><h3>{activeConversation.title}</h3>{activeConversation.messages.map((message, index) => <article className="message-card" key={index}><strong>{message.role}</strong><p>{message.content || (message.role === "assistant" ? "No answer text was saved for this message." : "")}</p>{message.citations?.map((citation) => <small key={citation.source_id}>[{citation.source_id}] {citation.document_title ?? citation.source_filename}</small>)}</article>)}</div>}</div>
          </section>

          <section className="panel-card section-card" id="administration">
            <div className="panel-heading"><div><h2>Organization administration</h2><p>Role changes are enforced by the API; only owners/admins can modify membership roles.</p></div></div>
            <div className="admin-grid">
              <div><h3 className="subheading">Members</h3>{members.map((member) => <div className="member-row" key={member.user_id}><span><strong>{member.display_name}</strong><small>{member.email}</small></span><div className="member-actions"><select aria-label={`Role for ${member.email}`} value={member.role} onChange={(event) => void updateMemberRole(member.user_id, event.target.value)}><option value="owner">Owner</option><option value="admin">Admin</option><option value="member">Member</option></select><button className="small-link" onClick={() => void removeMember(member.user_id, member.email)}>Remove</button></div></div>)}</div>
              <div><h3 className="subheading">Add existing account</h3><form className="form-stack compact-form" onSubmit={addMember}><label>Registered user email<input type="email" required value={newMemberEmail} onChange={(event) => setNewMemberEmail(event.target.value)} /></label><label>Organization role<select value={newMemberRole} onChange={(event) => setNewMemberRole(event.target.value)}><option value="member">Member</option><option value="admin">Admin</option></select></label><button className="secondary-button">Add to organization</button></form><h3 className="subheading password-heading">Change password</h3><form className="form-stack compact-form" onSubmit={changePassword}><label>Current password<input type="password" required value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} autoComplete="current-password" /></label><label>New password (minimum 12 characters)<input type="password" required minLength={12} value={newPassword} onChange={(event) => setNewPassword(event.target.value)} autoComplete="new-password" /></label><button className="secondary-button" disabled={busy}>Change password and revoke sessions</button></form></div>
            </div>
            <div className="audit-section"><h3 className="subheading">Recent audit events</h3>{auditEvents.length === 0 ? <p className="muted-copy">No audit events available, or this account does not have administrator access.</p> : auditEvents.map((event) => <div className="audit-row" key={event.id}><strong>{event.action}</strong><small>{event.resource_type} · {new Date(event.created_at).toLocaleString()}</small></div>)}</div>
          </section>
          <footer className="footer"><span>EnterpriseRAG</span><span>Evidence first. Access controlled. Built for organizations.</span></footer>
        </div>
      </section>
    </main>
  );
}
