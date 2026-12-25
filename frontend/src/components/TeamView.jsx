import { useState } from 'react';
import { UserPlus, Copy, KeyRound } from 'lucide-react';
import { api } from '../api';

const ROLES = [
  { value: 'lead', label: 'Lead' },
  { value: 'founder', label: 'Founder' },
  { value: 'it_admin', label: 'IT Admin' },
  { value: 'developer', label: 'Developer' },
  { value: 'member', label: 'Member' },
];

export default function TeamView({ wsId, myRole, members, invites, onRefresh, onJoinedWorkspace, notify }) {
  const canManage = ['lead', 'founder', 'it_admin'].includes(myRole);
  const [email, setEmail] = useState('');
  const [name, setName] = useState('');
  const [role, setRole] = useState('developer');
  const [joinToken, setJoinToken] = useState('');

  async function handleInvite(e) {
    e.preventDefault();
    try {
      const inv = await api.createInvite(wsId, { email, role, name: name.trim() || undefined });
      setEmail(''); setName('');
      await onRefresh();
      notify(inv.status === 'accepted'
        ? `Added ${inv.email} as ${inv.role.replace('_', ' ')}!`
        : `Invite link generated for ${inv.email}.`);
    } catch (err) {
      notify(err.message, true);
    }
  }

  async function handleRoleChange(memberId, newRole) {
    try {
      await api.updateMemberRole(wsId, memberId, newRole);
      await onRefresh();
      notify('Member role updated.');
    } catch (err) {
      notify(err.message, true);
    }
  }

  async function handleJoin(e) {
    e.preventDefault();
    try {
      const ws = await api.acceptInvite(joinToken.trim());
      setJoinToken('');
      onJoinedWorkspace(ws);
      notify(`Joined workspace ${ws.name} as ${ws.my_role}!`);
    } catch (err) {
      notify(err.message, true);
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2>Team Members & Roles</h2>
            <p>Founders, leads, IT admins, and developers receive role-tailored views and agent findings.</p>
          </div>
        </div>
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Member</th>
                <th>Email</th>
                <th>Role</th>
              </tr>
            </thead>
            <tbody>
              {members.map((m) => (
                <tr key={m.id}>
                  <td>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 9 }}>
                      <span className="avatar" style={{ background: m.avatar_color }}>{m.name.slice(0, 1)}</span>
                      <strong>{m.name}</strong>
                    </div>
                  </td>
                  <td style={{ color: 'var(--ink-secondary)' }}>{m.email}</td>
                  <td>
                    {canManage ? (
                      <select
                        className="select"
                        style={{ maxWidth: 160, padding: '5px 8px' }}
                        value={m.role}
                        onChange={(e) => handleRoleChange(m.id, e.target.value)}
                      >
                        {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                      </select>
                    ) : (
                      <span className={`role-pill role-${m.role}`}>{m.role.replace('_', ' ')}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>Invite Team Member</h2>
              <p>{canManage ? 'Send a role-scoped invite or quickly add a teammate.' : 'Only Lead, Founder, or IT Admin can send invites.'}</p>
            </div>
            <UserPlus size={18} style={{ color: 'var(--accent)' }} />
          </div>
          <form className="form-stack" onSubmit={handleInvite}>
            <div className="field">
              <label>Email Address</label>
              <input type="email" className="input" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="teammate@startup.dev" disabled={!canManage} required />
            </div>
            <div className="grid-2">
              <div className="field">
                <label>Assigned Role</label>
                <select className="select" value={role} onChange={(e) => setRole(e.target.value)} disabled={!canManage}>
                  {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                </select>
              </div>
              <div className="field">
                <label>Quick-Add Name (optional)</label>
                <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Adds immediately" disabled={!canManage} />
              </div>
            </div>
            <button type="submit" className="btn btn-primary" disabled={!canManage}>
              Send Role Invite
            </button>
          </form>
        </div>

        <div className="panel">
          <div className="panel-header">
            <div>
              <h2>Join Workspace via Token</h2>
              <p>Have an invite token from another startup lead? Paste it below.</p>
            </div>
            <KeyRound size={18} style={{ color: 'var(--ink-muted)' }} />
          </div>
          <form className="form-stack" onSubmit={handleJoin}>
            <div className="field">
              <label>Invite Token</label>
              <input className="input mono" value={joinToken} onChange={(e) => setJoinToken(e.target.value)} placeholder="demo-invite-token-novapay" required />
            </div>
            <button type="submit" className="btn btn-secondary">Accept Invite</button>
          </form>

          {invites.length > 0 && (
            <div style={{ marginTop: 18, paddingTop: 14, borderTop: '1px solid var(--border)', display: 'flex', flexDirection: 'column', gap: 8 }}>
              <strong style={{ fontSize: 12.5 }}>Recent Invites</strong>
              {invites.slice(0, 5).map((inv) => (
                <div key={inv.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, fontSize: 12.5 }}>
                  <div>
                    <strong>{inv.email}</strong> <span className={`role-pill role-${inv.role}`}>{inv.role.replace('_', ' ')}</span>
                  </div>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                    <span className={`badge ${inv.status === 'accepted' ? 'badge-completed' : 'badge-in_progress'}`}>{inv.status}</span>
                    {inv.status === 'pending' && (
                      <button
                        type="button"
                        className="btn btn-ghost btn-sm"
                        onClick={() => { navigator.clipboard?.writeText(inv.token); notify('Invite token copied.'); }}
                      >
                        <Copy size={12} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
