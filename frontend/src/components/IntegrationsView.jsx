import { useState } from 'react';
import { GitBranch, Laptop, Plus, Play, Pause, Radio, Copy } from 'lucide-react';
import { api } from '../api';

const KIND_LABELS = {
  github_repo: 'GitHub Repo',
  vscode_ide: 'VS Code IDE',
  cursor_ide: 'Cursor IDE',
  codespace: 'Coding Space',
  git_webhook: 'Git Webhook',
};

export default function IntegrationsView({ wsId, integrations, events, onRefresh, notify }) {
  const [kind, setKind] = useState('github_repo');
  const [name, setName] = useState('');
  const [targetUrl, setTargetUrl] = useState('');
  const [branch, setBranch] = useState('main');
  const [showAdd, setShowAdd] = useState(false);

  const [evIntegId, setEvIntegId] = useState('');
  const [evType, setEvType] = useState('ide_todo');
  const [evSummary, setEvSummary] = useState('');
  const [evBranch, setEvBranch] = useState('feat/demo-sync');

  async function handleAdd(e) {
    e.preventDefault();
    try {
      await api.createIntegration(wsId, { kind, name, target_url: targetUrl, branch });
      setName(''); setTargetUrl(''); setBranch('main'); setShowAdd(false);
      await onRefresh();
      notify('Integration connected successfully.');
    } catch (err) {
      notify(err.message, true);
    }
  }

  async function handleToggle(integId) {
    try {
      await api.toggleIntegration(wsId, integId);
      await onRefresh();
      notify('Integration status updated.');
    } catch (err) {
      notify(err.message, true);
    }
  }

  async function handleEmit(e) {
    e.preventDefault();
    const id = Number(evIntegId || integrations[0]?.id);
    if (!id) return;
    try {
      await api.emitEvent(wsId, id, {
        event_type: evType,
        summary: evSummary,
        branch: evBranch,
        author_name: 'IDE Extension',
      });
      setEvSummary('');
      await onRefresh();
      notify('Event received! Run Agent Scan to generate findings.');
    } catch (err) {
      notify(err.message, true);
    }
  }

  function copyWebhook(integ) {
    const url = `${window.location.origin}/api/workspaces/${wsId}/integrations/${integ.id}/events`;
    navigator.clipboard?.writeText(url);
    notify('Webhook endpoint copied to clipboard.');
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2>Connected Repos, IDEs & Coding Spaces</h2>
            <p>Connect repositories or editor extensions so the permission-scoped agent can track work.</p>
          </div>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowAdd((v) => !v)}>
            <Plus size={15} /> Connect Source
          </button>
        </div>

        {showAdd && (
          <form
            onSubmit={handleAdd}
            style={{ background: 'var(--bg-canvas)', border: '1px solid var(--border)', borderRadius: 10, padding: 16, marginBottom: 18 }}
          >
            <div className="grid-2">
              <div className="field">
                <label>Type</label>
                <select className="select" value={kind} onChange={(e) => setKind(e.target.value)}>
                  <option value="github_repo">GitHub Repository</option>
                  <option value="vscode_ide">VS Code IDE</option>
                  <option value="cursor_ide">Cursor IDE</option>
                  <option value="codespace">Cloud Coding Space</option>
                  <option value="git_webhook">Generic Git Webhook</option>
                </select>
              </div>
              <div className="field">
                <label>Display Name</label>
                <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="org/web-app or Alice's Cursor" required />
              </div>
              <div className="field">
                <label>Repo URL or IDE Link</label>
                <input className="input" value={targetUrl} onChange={(e) => setTargetUrl(e.target.value)} placeholder="https://github.com/org/web-app" />
              </div>
              <div className="field">
                <label>Default Branch</label>
                <input className="input mono" value={branch} onChange={(e) => setBranch(e.target.value)} placeholder="main" />
              </div>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 12 }}>
              <button type="button" className="btn btn-secondary btn-sm" onClick={() => setShowAdd(false)}>Cancel</button>
              <button type="submit" className="btn btn-primary btn-sm">Save Integration</button>
            </div>
          </form>
        )}

        <div className="integ-grid">
          {integrations.map((integ) => (
            <div key={integ.id} className="integ-card">
              <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 10 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
                  {integ.kind.includes('repo') || integ.kind.includes('git') ? (
                    <GitBranch size={18} style={{ color: 'var(--accent)' }} />
                  ) : (
                    <Laptop size={18} style={{ color: '#1D4ED8' }} />
                  )}
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 14 }}>{integ.name}</div>
                    <div style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>{KIND_LABELS[integ.kind] || integ.kind} · <span className="mono">{integ.branch}</span></div>
                  </div>
                </div>
                <span className={`badge ${integ.status === 'active' ? 'badge-completed' : 'badge-todo'}`}>
                  {integ.status}
                </span>
              </div>
              <div className="code-pill">POST /api/workspaces/{wsId}/integrations/{integ.id}/events</div>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginTop: 'auto' }}>
                <span style={{ fontSize: 12, color: 'var(--ink-muted)' }}>{integ.event_count} events ingested</span>
                <div style={{ display: 'flex', gap: 6 }}>
                  <button type="button" className="btn btn-ghost btn-sm" onClick={() => copyWebhook(integ)}>
                    <Copy size={13} /> URL
                  </button>
                  <button type="button" className="btn btn-secondary btn-sm" onClick={() => handleToggle(integ.id)}>
                    {integ.status === 'active' ? <><Pause size={13} /> Pause</> : <><Play size={13} /> Resume</>}
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>

        {integrations.length > 0 && (
          <div style={{ marginTop: 14, padding: '14px 16px', background: 'var(--accent-soft)', border: '1px solid #99F6E4', borderRadius: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap', marginBottom: 8 }}>
              <div>
                <strong style={{ fontSize: 13.5, color: 'var(--accent-ink)' }}>Connect Live Code &amp; IDE Agent</strong>
                <div style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>
                  Run this watcher inside your local git repo, VS Code terminal, or Codespace to stream commits, branches, and TODOs in real time.
                </div>
              </div>
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => {
                  const token = localStorage.getItem('orbitboard_token') || '<YOUR_JWT_TOKEN>';
                  const cmd = `python3 scripts/orbit_agent.py --server ${window.location.origin} --workspace-id ${wsId} --integration-id ${integrations[0].id} --token ${token} --repo .`;
                  navigator.clipboard?.writeText(cmd);
                  notify('Live agent command copied!');
                }}
              >
                <Copy size={13} /> Copy Command
              </button>
            </div>
            <div className="code-pill" style={{ background: '#FFFFFF' }}>
              python3 scripts/orbit_agent.py --server {window.location.origin} --workspace-id {wsId} --integration-id {integrations[0].id} --token &lt;YOUR_JWT_TOKEN&gt; --repo .
            </div>
          </div>
        )}
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>Simulate Repo / IDE Event</h2>
              <p>Test how the agent classifies commits, PRs, TODOs, CI checks, and security alerts.</p>
            </div>
            <Radio size={18} style={{ color: 'var(--accent)' }} />
          </div>
          <form className="form-stack" onSubmit={handleEmit}>
            <div className="field">
              <label>Source Integration</label>
              <select className="select" value={evIntegId || integrations[0]?.id || ''} onChange={(e) => setEvIntegId(e.target.value)}>
                {integrations.map((i) => <option key={i.id} value={i.id}>{i.name}</option>)}
              </select>
            </div>
            <div className="grid-2">
              <div className="field">
                <label>Event Type</label>
                <select className="select" value={evType} onChange={(e) => setEvType(e.target.value)}>
                  <option value="push">Git Push</option>
                  <option value="pull_request">Pull Request</option>
                  <option value="ci_passed">CI Passed</option>
                  <option value="ide_todo">IDE TODO Comment</option>
                  <option value="test_failure">Test Failure</option>
                  <option value="security_alert">Security Alert</option>
                </select>
              </div>
              <div className="field">
                <label>Branch</label>
                <input className="input mono" value={evBranch} onChange={(e) => setEvBranch(e.target.value)} />
              </div>
            </div>
            <div className="field">
              <label>Event Summary</label>
              <input className="input" value={evSummary} onChange={(e) => setEvSummary(e.target.value)} placeholder="e.g., TODO: add rate limit fallback for NP-3" required />
            </div>
            <button type="submit" className="btn btn-primary" disabled={integrations.length === 0}>
              Send Event to Queue
            </button>
          </form>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>Recent Event Stream</h2>
              <p>Unprocessed events wait for your next permission-scoped agent scan.</p>
            </div>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxHeight: 330, overflowY: 'auto' }}>
            {events.length === 0 ? (
              <span style={{ color: 'var(--ink-muted)', fontSize: 13 }}>No events ingested yet.</span>
            ) : (
              events.map((ev) => (
                <div key={ev.id} style={{ padding: '10px 12px', border: '1px solid var(--border)', borderRadius: 8, background: 'var(--bg-canvas)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 8, marginBottom: 4 }}>
                    <span className="badge badge-info">{ev.event_type.replace('_', ' ')}</span>
                    <span className={`badge ${ev.processed ? 'badge-completed' : 'badge-in_progress'}`}>
                      {ev.processed ? 'Scanned' : 'Pending'}
                    </span>
                  </div>
                  <div style={{ fontWeight: 600, fontSize: 13 }}>{ev.summary}</div>
                  <div style={{ fontSize: 11.5, color: 'var(--ink-muted)', marginTop: 2 }}>
                    {ev.integration_name} · <span className="mono">{ev.branch}</span> · {ev.author_name}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
