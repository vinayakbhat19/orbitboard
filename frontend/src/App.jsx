import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  LayoutGrid,
  Sparkles,
  GitBranch,
  Users,
  ShieldCheck,
  Plus,
  Search,
  LogOut,
  MessageSquare,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  RefreshCw,
} from 'lucide-react';
import { api, getToken, setToken } from './api';
import AuthView from './components/AuthView';
import { CreateWorkspaceModal, CreateTicketModal, TicketDrawer } from './components/Modals';
import IntegrationsView from './components/IntegrationsView';
import TeamView from './components/TeamView';
import PermissionsAuditView from './components/PermissionsAuditView';

const COLUMNS = [
  { id: 'todo', label: 'To Do' },
  { id: 'in_progress', label: 'In Progress' },
  { id: 'completed', label: 'Completed' },
];

const NAV = [
  { id: 'board', label: 'Kanban Board', icon: LayoutGrid },
  { id: 'agent', label: 'Agent Findings', icon: Sparkles },
  { id: 'integrations', label: 'Repos & IDEs', icon: GitBranch },
  { id: 'team', label: 'Team & Roles', icon: Users },
  { id: 'permissions', label: 'Permissions & Audit', icon: ShieldCheck },
];

const ACTION_LABELS = {
  create_ticket: 'Create Ticket',
  move_in_progress: 'Move to In Progress',
  move_completed: 'Mark Completed',
  notify_only: 'Acknowledge',
};

export default function App() {
  const [user, setUser] = useState(null);
  const [booting, setBooting] = useState(true);
  const [workspaces, setWorkspaces] = useState([]);
  const [activeWsId, setActiveWsId] = useState(null);
  const [tab, setTab] = useState('board');

  const [tickets, setTickets] = useState([]);
  const [members, setMembers] = useState([]);
  const [invites, setInvites] = useState([]);
  const [integrations, setIntegrations] = useState([]);
  const [events, setEvents] = useState([]);
  const [permissions, setPermissions] = useState(null);
  const [findings, setFindings] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);

  const [search, setSearch] = useState('');
  const [roleFilter, setRoleFilter] = useState('all');
  const [findingRoleFilter, setFindingRoleFilter] = useState('all');
  const [dragTicketId, setDragTicketId] = useState(null);
  const [dragOverCol, setDragOverCol] = useState(null);
  const [scanning, setScanning] = useState(false);

  const [showCreateWs, setShowCreateWs] = useState(false);
  const [showCreateTicket, setShowCreateTicket] = useState(false);
  const [defaultTicketCol, setDefaultTicketCol] = useState('todo');
  const [selectedTicket, setSelectedTicket] = useState(null);
  const [toast, setToast] = useState(null);

  const [liveStatus, setLiveStatus] = useState('connecting'); // connecting | connected | offline
  const [onlineMembers, setOnlineMembers] = useState([]);
  const [agentStatus, setAgentStatus] = useState({
    state: 'idle',
    message: 'Agent connected & listening for permitted repo/IDE events.',
    events_tracked: 0,
  });
  const wsRef = useRef(null);

  const notify = useCallback((message, isError = false) => {
    setToast({ message, isError });
    window.clearTimeout(window.__obToast);
    window.__obToast = window.setTimeout(() => setToast(null), 3800);
  }, []);

  const loadWorkspaces = useCallback(async (preferredId = null) => {
    const list = await api.listWorkspaces();
    setWorkspaces(list);
    if (list.length > 0) {
      const target = preferredId && list.some((w) => w.id === preferredId) ? preferredId : list[0].id;
      setActiveWsId(target);
    } else {
      setActiveWsId(null);
    }
  }, []);

  const loadWorkspaceData = useCallback(async (wsId) => {
    if (!wsId) return;
    const [t, m, inv, integ, ev, perm, f, aud] = await Promise.all([
      api.listTickets(wsId),
      api.listMembers(wsId),
      api.listInvites(wsId),
      api.listIntegrations(wsId),
      api.listEvents(wsId),
      api.getPermissions(wsId),
      api.listFindings(wsId, 'all', 'all'),
      api.listAudit(wsId),
    ]);
    setTickets(t);
    setMembers(m);
    setInvites(inv);
    setIntegrations(integ);
    setEvents(ev);
    setPermissions(perm);
    setFindings(f);
    setAuditLogs(aud);
  }, []);

  useEffect(() => {
    const token = getToken();
    if (!token) {
      setBooting(false);
      return;
    }
    api.me()
      .then(async (u) => {
        setUser(u);
        await loadWorkspaces();
      })
      .catch(() => setToken(null))
      .finally(() => setBooting(false));
  }, [loadWorkspaces]);

  useEffect(() => {
    if (user && activeWsId) {
      loadWorkspaceData(activeWsId).catch((err) => notify(err.message, true));
    }
  }, [user, activeWsId, loadWorkspaceData, notify]);

  // Real-time WebSocket connection per workspace with auto-reconnect
  useEffect(() => {
    if (!user || !activeWsId) {
      setLiveStatus('offline');
      setOnlineMembers([]);
      return undefined;
    }
    const token = getToken();
    if (!token) return undefined;

    let cancelled = false;
    let reconnectTimer = null;
    let pingTimer = null;

    function connect() {
      if (cancelled) return;
      setLiveStatus('connecting');
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      const url = `${proto}//${window.location.host}/api/ws/${activeWsId}?token=${encodeURIComponent(token)}`;
      const ws = new WebSocket(url);
      wsRef.current = ws;

      ws.onopen = () => {
        if (cancelled) { ws.close(); return; }
        setLiveStatus('connected');
        ws.send(JSON.stringify({ type: 'presence.view', view: tab }));
        pingTimer = window.setInterval(() => {
          if (ws.readyState === WebSocket.OPEN) {
            ws.send(JSON.stringify({ type: 'ping' }));
          }
        }, 25000);
      };

      ws.onmessage = (evt) => {
        try {
          const msg = JSON.parse(evt.data);
          if (msg.event === 'presence.update') {
            setOnlineMembers(msg.data?.online_members || []);
            if (msg.data?.agent) setAgentStatus(msg.data.agent);
          } else if (msg.event === 'agent.status' && msg.data) {
            setAgentStatus(msg.data);
          } else if (msg.event === 'integration.event') {
            notify(`Live event: ${msg.data?.summary || msg.data?.event_type}`);
            loadWorkspaceData(activeWsId).catch(() => {});
          } else if (msg.event === 'agent.scan_completed') {
            loadWorkspaceData(activeWsId).catch(() => {});
          } else if (msg.event === 'workspace.sync') {
            loadWorkspaceData(activeWsId).catch(() => {});
          }
        } catch {
          // ignore malformed frames
        }
      };

      ws.onclose = () => {
        window.clearInterval(pingTimer);
        if (!cancelled) {
          setLiveStatus('offline');
          reconnectTimer = window.setTimeout(connect, 2500);
        }
      };
      ws.onerror = () => {
        ws.close();
      };
    }

    connect();
    return () => {
      cancelled = true;
      window.clearTimeout(reconnectTimer);
      window.clearInterval(pingTimer);
      if (wsRef.current) {
        wsRef.current.close();
        wsRef.current = null;
      }
    };
  }, [user, activeWsId, loadWorkspaceData, notify]);

  // Report current tab / open ticket to workspace presence
  useEffect(() => {
    const ws = wsRef.current;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({
        type: 'presence.view',
        view: tab,
        ticket_key: selectedTicket?.key || null,
      }));
    }
  }, [tab, selectedTicket]);

  const activeWs = useMemo(
    () => workspaces.find((w) => w.id === activeWsId) || null,
    [workspaces, activeWsId]
  );

  const filteredTickets = useMemo(() => {
    const q = search.trim().toLowerCase();
    return tickets.filter((t) => {
      if (roleFilter === 'mine' && t.assignee_id !== user?.id) return false;
      if (roleFilter === 'agent' && !t.agent_generated) return false;
      if (q && !`${t.key} ${t.title} ${t.description} ${t.tags}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [tickets, search, roleFilter, user]);

  const openFindingsCount = useMemo(
    () => findings.filter((f) => f.status === 'open').length,
    [findings]
  );

  const pendingEventsCount = useMemo(
    () => events.filter((e) => !e.processed).length,
    [events]
  );

  const visibleFindings = useMemo(() => {
    return findings.filter((f) => {
      if (findingRoleFilter === 'all') return true;
      return f.target_role === findingRoleFilter || f.target_role === 'all';
    });
  }, [findings, findingRoleFilter]);

  async function handleAuth(authedUser) {
    setUser(authedUser);
    await loadWorkspaces();
  }

  function handleLogout() {
    setToken(null);
    setUser(null);
    setWorkspaces([]);
    setActiveWsId(null);
  }

  async function moveTicketToColumn(ticketId, newStatus) {
    const target = tickets.find((t) => t.id === ticketId);
    if (!target || target.status === newStatus) return;
    setTickets((prev) => prev.map((t) => (t.id === ticketId ? { ...t, status: newStatus } : t)));
    try {
      await api.updateTicket(activeWsId, ticketId, { status: newStatus });
      const aud = await api.listAudit(activeWsId);
      setAuditLogs(aud);
    } catch (err) {
      notify(err.message, true);
      loadWorkspaceData(activeWsId);
    }
  }

  async function handleAgentScan() {
    if (!activeWsId) return;
    setScanning(true);
    try {
      const res = await api.runScan(activeWsId);
      await loadWorkspaceData(activeWsId);
      if (res.skipped_reason) {
        notify(res.skipped_reason, true);
      } else {
        notify(
          `Scanned ${res.scanned_events} event(s) → ${res.created_findings} new finding(s)` +
          (res.auto_updated_tickets ? `, auto-updated ${res.auto_updated_tickets} ticket(s).` : '.')
        );
        setTab('agent');
      }
    } catch (err) {
      notify(err.message, true);
    } finally {
      setScanning(false);
    }
  }

  async function handleApplyFinding(findingId) {
    try {
      await api.applyFinding(activeWsId, findingId);
      await loadWorkspaceData(activeWsId);
      notify('Finding applied to the Kanban board.');
    } catch (err) {
      notify(err.message, true);
    }
  }

  async function handleDismissFinding(findingId) {
    try {
      await api.dismissFinding(activeWsId, findingId);
      await loadWorkspaceData(activeWsId);
      notify('Finding dismissed.');
    } catch (err) {
      notify(err.message, true);
    }
  }

  if (booting) {
    return <div style={{ padding: 48, textAlign: 'center', color: 'var(--ink-muted)' }}>Loading OrbitBoard...</div>;
  }

  if (!user) {
    return <AuthView onAuth={handleAuth} />;
  }

  const todoCount = tickets.filter((t) => t.status === 'todo').length;
  const progCount = tickets.filter((t) => t.status === 'in_progress').length;
  const doneCount = tickets.filter((t) => t.status === 'completed').length;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-logo">
          <span className="brand-mark">O</span>
          <span>OrbitBoard</span>
        </div>

        <div className="ws-switcher">
          <label htmlFor="ws-select">Workspace</label>
          <div className="ws-select-row">
            <select
              id="ws-select"
              className="select"
              style={{ padding: '6px 8px', fontSize: 13 }}
              value={activeWsId ?? ''}
              onChange={(e) => setActiveWsId(Number(e.target.value))}
            >
              {workspaces.length === 0 && <option value="">No workspace</option>}
              {workspaces.map((w) => (
                <option key={w.id} value={w.id}>{w.name}</option>
              ))}
            </select>
            <button
              type="button"
              className="btn btn-secondary btn-icon"
              title="Create workspace"
              onClick={() => setShowCreateWs(true)}
            >
              <Plus size={15} />
            </button>
          </div>
          {activeWs && (
            <div style={{ marginTop: 8, display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span className={`role-pill role-${activeWs.my_role}`}>{activeWs.my_role.replace('_', ' ')}</span>
              <span className="mono" style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{activeWs.key_prefix}</span>
            </div>
          )}
        </div>

        <nav className="nav-list">
          {NAV.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                id={`nav-${item.id}`}
                className={`nav-item ${tab === item.id ? 'active' : ''}`}
                onClick={() => setTab(item.id)}
              >
                <Icon size={17} />
                <span>{item.label}</span>
                {item.id === 'agent' && openFindingsCount > 0 && (
                  <span className="nav-count">{openFindingsCount}</span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <span className="avatar" style={{ background: user.avatar_color }}>{user.name.slice(0, 1)}</span>
          <div className="sidebar-user">
            <strong>{user.name}</strong>
            <span>{user.email}</span>
          </div>
          <button type="button" className="btn btn-ghost btn-icon" title="Sign out" onClick={handleLogout}>
            <LogOut size={16} />
          </button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-title">
            <h1>{activeWs ? activeWs.name : 'Create a Workspace'}</h1>
            <p>
              {activeWs
                ? activeWs.description || `${activeWs.member_count} members · ${integrations.length} integrations · ${pendingEventsCount} pending events`
                : 'Start by creating your startup workspace as the workspace lead.'}
            </p>
          </div>
          {activeWs && (
            <div className="topbar-actions">
              <span className={`live-pill ${liveStatus}`}>
                <span className="live-dot" />
                {liveStatus === 'connected' ? 'Live' : liveStatus === 'connecting' ? 'Connecting...' : 'Reconnecting'}
              </span>
              {onlineMembers.length > 0 && (
                <div className="presence-stack" title={onlineMembers.map((m) => `${m.name} (${m.role}) — ${m.ticket_key ? `viewing ${m.ticket_key}` : m.view}`).join('\n')}>
                  <div className="presence-avatars">
                    {onlineMembers.slice(0, 4).map((m) => (
                      <span
                        key={m.user_id}
                        className="avatar avatar-sm"
                        style={{ background: m.avatar_color }}
                        title={`${m.name} (${m.role.replace('_', ' ')}) · ${m.ticket_key ? m.ticket_key : m.view}`}
                      >
                        {m.name.slice(0, 1)}
                      </span>
                    ))}
                  </div>
                  <span className="presence-count">{onlineMembers.length} online</span>
                </div>
              )}
              <button type="button" className="btn btn-secondary" onClick={handleAgentScan} disabled={scanning}>
                <RefreshCw size={15} className={scanning ? 'spin' : ''} />
                <span>{scanning ? 'Scanning...' : `Run Agent Scan${pendingEventsCount ? ` (${pendingEventsCount})` : ''}`}</span>
              </button>
              <button
                type="button"
                id="btn-new-ticket"
                className="btn btn-primary"
                onClick={() => { setDefaultTicketCol('todo'); setShowCreateTicket(true); }}
              >
                <Plus size={15} />
                <span>New Ticket</span>
              </button>
            </div>
          )}
        </header>

        <div className="content">
          {activeWs && (
            <div className={`agent-strip ${agentStatus.state === 'permission_blocked' ? 'blocked' : ''}`}>
              <div className="agent-strip-main">
                <Sparkles size={15} className={agentStatus.state === 'scanning' ? 'spin' : ''} />
                <strong>Agent {agentStatus.state === 'scanning' ? 'Scanning' : agentStatus.state === 'permission_blocked' ? 'Blocked' : 'Live'}:</strong>
                <span>{agentStatus.message}</span>
              </div>
              <span className="mono" style={{ fontSize: 11.5 }}>
                {integrations.filter((i) => i.status === 'active').length} active source(s) · {agentStatus.events_tracked || 0} tracked
              </span>
            </div>
          )}
          {!activeWs ? (
            <div className="panel" style={{ maxWidth: 520, margin: '48px auto', textAlign: 'center', padding: 36 }}>
              <h2>Welcome to OrbitBoard</h2>
              <p style={{ color: 'var(--ink-secondary)', marginBottom: 20 }}>
                Create your first workspace to become its Lead, invite founders, IT admins, and developers, and connect your repos or IDEs.
              </p>
              <button type="button" className="btn btn-primary" onClick={() => setShowCreateWs(true)}>
                <Plus size={16} /> Create Startup Workspace
              </button>
            </div>
          ) : tab === 'board' ? (
            <>
              <div className="metrics-strip">
                <div className="metric-tile"><span>To Do</span><strong>{todoCount}</strong></div>
                <div className="metric-tile"><span>In Progress</span><strong>{progCount}</strong></div>
                <div className="metric-tile"><span>Completed</span><strong>{doneCount}</strong></div>
                <div className="metric-tile"><span>Open Agent Findings</span><strong>{openFindingsCount}</strong></div>
              </div>

              {permissions && !permissions.can_read_repos && !permissions.can_read_ide_events && (
                <div className="alert-bar warn">
                  <AlertTriangle size={16} />
                  <span>Agent read permissions are paused. Enable them in <strong>Permissions &amp; Audit</strong> before running a scan.</span>
                </div>
              )}

              <div className="filter-bar">
                <div className="search-box">
                  <Search size={15} />
                  <input
                    className="input"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search tickets by key, title, or tag..."
                  />
                </div>
                <button type="button" className={`btn btn-sm ${roleFilter === 'all' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setRoleFilter('all')}>
                  All Tickets
                </button>
                <button type="button" className={`btn btn-sm ${roleFilter === 'mine' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setRoleFilter('mine')}>
                  Assigned to Me
                </button>
                <button type="button" className={`btn btn-sm ${roleFilter === 'agent' ? 'btn-primary' : 'btn-secondary'}`} onClick={() => setRoleFilter('agent')}>
                  <Sparkles size={13} /> Agent Created
                </button>
              </div>

              <div className="board">
                {COLUMNS.map((col) => {
                  const colTickets = filteredTickets.filter((t) => t.status === col.id);
                  return (
                    <section
                      key={col.id}
                      className={`column ${dragOverCol === col.id ? 'drag-over' : ''}`}
                      onDragOver={(e) => { e.preventDefault(); setDragOverCol(col.id); }}
                      onDragLeave={() => setDragOverCol(null)}
                      onDrop={(e) => {
                        e.preventDefault();
                        setDragOverCol(null);
                        if (dragTicketId) moveTicketToColumn(dragTicketId, col.id);
                        setDragTicketId(null);
                      }}
                    >
                      <div className="column-header">
                        <div className="column-title">
                          <span className={`col-dot ${col.id}`} />
                          <span>{col.label}</span>
                          <span className="col-count">{colTickets.length}</span>
                        </div>
                        <button
                          type="button"
                          className="btn btn-ghost btn-icon"
                          title={`Add ticket to ${col.label}`}
                          onClick={() => { setDefaultTicketCol(col.id); setShowCreateTicket(true); }}
                        >
                          <Plus size={15} />
                        </button>
                      </div>

                      <div className="ticket-list">
                        {colTickets.length === 0 ? (
                          <div className="empty-col">Drop a ticket here or click + to raise one</div>
                        ) : (
                          colTickets.map((t) => (
                            <article
                              key={t.id}
                              draggable
                              onDragStart={() => setDragTicketId(t.id)}
                              onDragEnd={() => { setDragTicketId(null); setDragOverCol(null); }}
                              onClick={() => setSelectedTicket(t)}
                              className="ticket-card"
                            >
                              <div className="ticket-top">
                                <span className="ticket-key">{t.key}</span>
                                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5, fontSize: 11, color: 'var(--ink-muted)', textTransform: 'capitalize' }}>
                                  <span className={`prio-dot prio-${t.priority}`} />
                                  {t.priority}
                                </span>
                              </div>
                              <h3 className="ticket-title">{t.title}</h3>
                              <div className="ticket-meta">
                                <span className="ticket-chip">{t.ticket_type}</span>
                                {t.agent_generated && <span className="ticket-chip agent">Agent</span>}
                                {t.linked_branch && <span className="ticket-chip mono">{t.linked_branch}</span>}
                              </div>
                              <div className="ticket-footer">
                                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                  {t.assignee_name ? (
                                    <>
                                      <span className="avatar avatar-sm" style={{ background: t.assignee_color }}>
                                        {t.assignee_name.slice(0, 1)}
                                      </span>
                                      <span style={{ fontSize: 12, color: 'var(--ink-secondary)' }}>{t.assignee_name.split(' ')[0]}</span>
                                    </>
                                  ) : (
                                    <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>Unassigned</span>
                                  )}
                                </div>
                                <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, color: 'var(--ink-muted)' }}>
                                  <MessageSquare size={12} /> {t.comment_count}
                                </span>
                              </div>
                            </article>
                          ))
                        )}
                      </div>
                    </section>
                  );
                })}
              </div>
            </>
          ) : tab === 'agent' ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div className="panel">
                <div className="panel-header">
                  <div>
                    <h2>Permission-Scoped Agent Findings &amp; Suggestions</h2>
                    <p>
                      Based on active permissions (Repos: <strong>{permissions?.can_read_repos ? 'ON' : 'OFF'}</strong> · IDE Events: <strong>{permissions?.can_read_ide_events ? 'ON' : 'OFF'}</strong> · Auto-Move: <strong>{permissions?.can_auto_update_status ? 'ON' : 'OFF'}</strong>).
                    </p>
                  </div>
                  <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                    {['all', 'lead', 'founder', 'it_admin', 'developer'].map((r) => (
                      <button
                        key={r}
                        type="button"
                        className={`btn btn-sm ${findingRoleFilter === r ? 'btn-primary' : 'btn-secondary'}`}
                        onClick={() => setFindingRoleFilter(r)}
                      >
                        {r === 'all' ? 'All Roles' : r.replace('_', ' ').toUpperCase()}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="findings-list">
                  {visibleFindings.length === 0 ? (
                    <div className="empty-col">No findings for this role filter yet. Emit an event or click Run Agent Scan.</div>
                  ) : (
                    visibleFindings.map((f) => (
                      <div key={f.id} className={`finding-card ${f.status !== 'open' ? 'resolved' : ''}`}>
                        <div className="finding-body">
                          <div style={{ display: 'flex', alignItems: 'center', gap: 7, flexWrap: 'wrap' }}>
                            <span className={`badge badge-${f.category}`}>{f.category.replace('_', ' ')}</span>
                            <span className={`role-pill role-${f.target_role}`}>For {f.target_role.replace('_', ' ')}</span>
                            {f.ticket_key && <span className="ticket-key">{f.ticket_key}</span>}
                            <span style={{ fontSize: 11.5, color: 'var(--ink-muted)' }}>{Math.round(f.confidence * 100)}% confidence</span>
                          </div>
                          <h3>{f.title}</h3>
                          <p>{f.summary}</p>
                        </div>
                        <div className="finding-actions">
                          {f.status === 'open' ? (
                            <>
                              <button type="button" className="btn btn-primary btn-sm" onClick={() => handleApplyFinding(f.id)}>
                                <CheckCircle2 size={14} /> {ACTION_LABELS[f.suggested_action] || 'Apply'}
                              </button>
                              <button type="button" className="btn btn-ghost btn-sm" onClick={() => handleDismissFinding(f.id)}>
                                <XCircle size={14} /> Dismiss
                              </button>
                            </>
                          ) : (
                            <span className={`badge ${f.status === 'applied' ? 'badge-completed' : 'badge-todo'}`}>
                              {f.status}
                            </span>
                          )}
                        </div>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          ) : tab === 'integrations' ? (
            <IntegrationsView
              wsId={activeWsId}
              integrations={integrations}
              events={events}
              onRefresh={() => loadWorkspaceData(activeWsId)}
              notify={notify}
            />
          ) : tab === 'team' ? (
            <TeamView
              wsId={activeWsId}
              myRole={activeWs.my_role}
              members={members}
              invites={invites}
              onRefresh={() => loadWorkspaceData(activeWsId)}
              onJoinedWorkspace={async (ws) => { await loadWorkspaces(ws.id); }}
              notify={notify}
            />
          ) : (
            <PermissionsAuditView
              wsId={activeWsId}
              myRole={activeWs.my_role}
              permissions={permissions}
              auditLogs={auditLogs}
              onRefresh={() => loadWorkspaceData(activeWsId)}
              notify={notify}
            />
          )}
        </div>
      </main>

      {showCreateWs && (
        <CreateWorkspaceModal
          onClose={() => setShowCreateWs(false)}
          onCreated={async (ws) => {
            setShowCreateWs(false);
            await loadWorkspaces(ws.id);
            notify(`Workspace '${ws.name}' created. You are the Lead.`);
          }}
        />
      )}

      {showCreateTicket && activeWsId && (
        <CreateTicketModal
          wsId={activeWsId}
          members={members}
          integrations={integrations}
          defaultStatus={defaultTicketCol}
          onClose={() => setShowCreateTicket(false)}
          onCreated={async (t) => {
            setShowCreateTicket(false);
            await loadWorkspaceData(activeWsId);
            notify(`Ticket ${t.key} created${t.comment_count ? ' with an agent suggestion!' : '.'}`);
          }}
        />
      )}

      {selectedTicket && activeWsId && (
        <TicketDrawer
          wsId={activeWsId}
          ticket={selectedTicket}
          members={members}
          onClose={() => setSelectedTicket(null)}
          onUpdated={async (updated) => {
            setSelectedTicket(updated);
            await loadWorkspaceData(activeWsId);
          }}
          onDeleted={async () => {
            setSelectedTicket(null);
            await loadWorkspaceData(activeWsId);
            notify('Ticket deleted.');
          }}
        />
      )}

      {toast && (
        <div className={`toast ${toast.isError ? 'toast-error' : ''}`}>
          {toast.message}
        </div>
      )}
    </div>
  );
}
