import { ShieldCheck, History } from 'lucide-react';
import { api } from '../api';

const PERM_ITEMS = [
  {
    key: 'can_read_repos',
    title: 'Read Connected Repositories',
    desc: 'Allows the agent to inspect push commits, pull requests, CI checks, and security alerts from connected repos.',
  },
  {
    key: 'can_read_ide_events',
    title: 'Read IDE & Coding Space Events',
    desc: 'Allows the agent to process TODO comments and test failures streamed from VS Code, Cursor, or cloud coding spaces.',
  },
  {
    key: 'can_suggest_tickets',
    title: 'Suggest New Tickets & Action Plans',
    desc: 'Enables the agent to propose new Kanban tickets from findings and post role-tailored advice on manual tickets.',
  },
  {
    key: 'can_auto_update_status',
    title: 'Auto-Move Tickets (In Progress / Completed)',
    desc: 'Off by default (human-in-the-loop). When on, matching pushes move To Do → In Progress and green CI moves tickets → Completed.',
  },
  {
    key: 'can_notify_lead',
    title: 'Alert Lead & Founder on Blockers',
    desc: 'Flags unassigned high/urgent priority tickets and stalled work directly in the Lead and Founder findings feed.',
  },
];

export default function PermissionsAuditView({ wsId, myRole, permissions, auditLogs, onRefresh, notify }) {
  const canManage = ['lead', 'founder', 'it_admin'].includes(myRole);

  async function toggle(key, nextValue) {
    try {
      await api.updatePermissions(wsId, { [key]: nextValue });
      await onRefresh();
      notify(`Permission updated: ${key} is now ${nextValue ? 'enabled' : 'disabled'}.`);
    } catch (err) {
      notify(err.message, true);
    }
  }

  return (
    <div className="grid-2" style={{ alignItems: 'start' }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2>Agent Permission Scopes</h2>
            <p>Nothing is scanned without explicit workspace permission. {canManage ? 'Toggle scopes below.' : 'Managed by Lead, Founder, or IT Admin.'}</p>
          </div>
          <ShieldCheck size={20} style={{ color: 'var(--accent)' }} />
        </div>
        {permissions && PERM_ITEMS.map((item) => (
          <div key={item.key} className="perm-row">
            <div>
              <strong>{item.title}</strong>
              <span>{item.desc}</span>
            </div>
            <label className="switch">
              <input
                type="checkbox"
                checked={Boolean(permissions[item.key])}
                disabled={!canManage}
                onChange={(e) => toggle(item.key, e.target.checked)}
              />
              <span className="slider" />
            </label>
          </div>
        ))}
      </div>

      <div className="panel">
        <div className="panel-header">
          <div>
            <h2>Workspace Audit Log</h2>
            <p>Chronological record of agent scans, permission edits, role changes, and ticket moves.</p>
          </div>
          <History size={20} style={{ color: 'var(--ink-muted)' }} />
        </div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 10, maxHeight: 520, overflowY: 'auto' }}>
          {auditLogs.length === 0 ? (
            <span style={{ color: 'var(--ink-muted)', fontSize: 13 }}>No audit events yet.</span>
          ) : (
            auditLogs.map((log) => (
              <div key={log.id} style={{ padding: '10px 12px', border: '1px solid var(--border)', borderRadius: 8, background: 'var(--bg-canvas)' }}>
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8 }}>
                  <span className="mono" style={{ fontSize: 11.5, fontWeight: 600, color: 'var(--accent-ink)' }}>{log.action}</span>
                  <span style={{ fontSize: 11, color: 'var(--ink-muted)' }}>{log.actor_name}</span>
                </div>
                <div style={{ fontSize: 12.5, color: 'var(--ink-secondary)', marginTop: 3 }}>{log.details}</div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
