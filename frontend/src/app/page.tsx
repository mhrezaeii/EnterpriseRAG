const collections = [
  { name: "Company Policies", detail: "Policies, procedures, and internal guidance", documents: "—", state: "Setup required" },
  { name: "Supplier Contracts", detail: "Commercial agreements and supplier records", documents: "—", state: "Setup required" },
  { name: "Engineering Knowledge", detail: "Runbooks, architecture notes, and technical docs", documents: "—", state: "Setup required" },
];

export default function HomePage() {
  return (
    <main className="workspace">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">E</div>
          <div><strong>EnterpriseRAG</strong><span>KNOWLEDGE WORKSPACE</span></div>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <nav aria-label="Main navigation">
          <a className="nav-item active" href="#overview"><span>▦</span> Overview</a>
          <a className="nav-item" href="#collections"><span>▤</span> Collections</a>
          <a className="nav-item" href="#documents"><span>▧</span> Documents</a>
          <a className="nav-item" href="#search"><span>⌕</span> Search</a>
        </nav>
        <div className="sidebar-bottom">
          <div className="tenant-card"><span className="tenant-avatar">D</span><div><strong>Demo organization</strong><small>Local workspace</small></div><span className="chevron">⌄</span></div>
          <div className="sidebar-foot">Independent open-source project<br />Version 0.1 · Early access</div>
        </div>
      </aside>

      <section className="main-panel" id="overview">
        <header className="topbar">
          <div className="breadcrumbs">Workspace <span>/</span> Overview</div>
          <div className="topbar-actions"><span className="environment"><i /> LOCAL ENVIRONMENT</span><div className="user-avatar">U</div></div>
        </header>

        <div className="content">
          <div className="eyebrow">KNOWLEDGE OPERATIONS</div>
          <div className="page-heading">
            <div><h1>Your knowledge, connected.</h1><p>Bring organizational documents together and make trusted information easier to find.</p></div>
            <button className="primary-button" type="button" disabled title="Available when API integration is enabled">＋ Add documents</button>
          </div>

          <div className="notice"><span className="notice-icon">i</span><div><strong>Workspace foundation preview</strong><p>The web application shell is ready. Authentication, live collection data, document upload, and search will be connected in the next implementation steps.</p></div><span className="preview-tag">PREVIEW</span></div>

          <div className="section-heading"><div><h2>Workspace overview</h2><p>A quick view of your knowledge base.</p></div><span className="period-label">LOCAL DEMO</span></div>
          <div className="stats-grid">
            <article className="stat-card"><div className="stat-top"><span>Collections</span><span className="stat-icon">▤</span></div><strong>—</strong><small>Not connected yet</small></article>
            <article className="stat-card"><div className="stat-top"><span>Documents indexed</span><span className="stat-icon">▧</span></div><strong>—</strong><small>Waiting for API integration</small></article>
            <article className="stat-card"><div className="stat-top"><span>Processing jobs</span><span className="stat-icon">◷</span></div><strong>—</strong><small>Live status coming next</small></article>
            <article className="stat-card"><div className="stat-top"><span>Search requests</span><span className="stat-icon">⌕</span></div><strong>—</strong><small>Search UI not connected</small></article>
          </div>

          <div className="section-heading collections-heading" id="collections"><div><h2>Knowledge collections</h2><p>Organize source material into permission-aware spaces.</p></div><button className="secondary-button" type="button" disabled>View all collections <span>→</span></button></div>
          <div className="collection-grid">
            {collections.map((collection, index) => (
              <article className="collection-card" key={collection.name}>
                <div className="collection-card-top"><div className={`collection-icon icon-${index + 1}`}>{index === 0 ? "§" : index === 1 ? "▱" : "⌘"}</div><span className="more">···</span></div>
                <h3>{collection.name}</h3><p>{collection.detail}</p>
                <div className="collection-meta"><span>{collection.documents} documents</span><span className="setup-state"><i />{collection.state}</span></div>
              </article>
            ))}
          </div>

          <div className="bottom-grid">
            <section className="activity-panel" id="documents"><div className="panel-heading"><div><h2>Recent activity</h2><p>Ingestion and workspace events</p></div><span className="muted-label">NO LIVE DATA</span></div><div className="empty-state"><div className="empty-icon">◷</div><strong>Nothing to show yet</strong><p>Activity will appear here when documents are uploaded and processed.</p></div></section>
            <section className="search-panel" id="search"><div className="panel-heading"><div><h2>Search your knowledge</h2><p>Find answers across authorized sources.</p></div></div><div className="search-placeholder"><span>⌕</span><span>Search documents and knowledge...</span><kbd>⌘ K</kbd></div><div className="search-hint">Search will be enabled after authentication and API integration.</div></section>
          </div>
          <footer className="footer"><span>EnterpriseRAG</span><span>Evidence first. Access controlled. Built for organizations.</span></footer>
        </div>
      </section>
    </main>
  );
}
