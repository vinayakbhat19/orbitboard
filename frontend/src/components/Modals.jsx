import { useEffect, useState } from 'react';
import { X, Sparkles, Trash2, GitBranch, Send } from 'lucide-react';
import { api } from '../api';

export function CreateWorkspaceModal({ onClose, onCreated }) {
  const [name, setName] = useState('');
  const [keyPrefix, setKeyPrefix] = useState('ST');
  const [description, setDescription] = useState('');
  const [saving, setSaving] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    try {
      const ws = await api.createWorkspace({ name, key_prefix: keyPrefix, description });
      onCreated(ws);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Create Startup Workspace</h2>
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose}><X size={18} /></button>
        </div>
        <form className="form-stack" onSubmit={submit}>
          <div className="field">
            <label htmlFor="ws-name">Workspace Name</label>
            <input id="ws-name" className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder="Acme Labs" required />
          </div>
          <div className="field">
            <label htmlFor="ws-prefix">Ticket Key Prefix</label>
            <input id="ws-prefix" className="input mono" value={keyPrefix} maxLength={6} onChange={(e) => setKeyPrefix(e.target.value.toUpperCase())} required />
          </div>
          <div className="field">
            <label htmlFor="ws-desc">Description</label>
            <textarea id="ws-desc" className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Engineering, founder roadmap, and IT operations." />
          </div>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? 'Creating...' : 'Create as Lead'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function CreateTicketModal({ wsId, members, integrations, defaultStatus = 'todo', onClose, onCreated }) {
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [status, setStatus] = useState(defaultStatus);
  const [priority, setPriority] = useState('medium');
  const [ticketType, setTicketType] = useState('task');
  const [assigneeId, setAssigneeId] = useState('');
  const [integId, setIntegId] = useState('');
  const [branch, setBranch] = useState('');
  const [tags, setTags] = useState('');
  const [requestAgent, setRequestAgent] = useState(true);
  const [saving, setSaving] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setSaving(true);
    try {
      const t = await api.createTicket(wsId, {
        title,
        description,
        status,
        priority,
        ticket_type: ticketType,
        assignee_id: assigneeId ? Number(assigneeId) : null,
        linked_integration_id: integId ? Number(integId) : null,
        linked_branch: branch,
        tags,
        request_agent_suggestion: requestAgent,
      });
      onCreated(t);
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="backdrop" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h2>Raise New Ticket</h2>
          <button type="button" className="btn btn-ghost btn-icon" onClick={onClose}><X size={18} /></button>
        </div>
        <form className="form-stack" onSubmit={submit}>
          <div className="field">
            <label htmlFor="t-title">Title</label>
            <input id="t-title" className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Fix webhook retry delay on billing API" required />
          </div>
          <div className="field">
            <label htmlFor="t-desc">Description</label>
            <textarea id="t-desc" className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} placeholder="Context, reproduction steps, or acceptance criteria..." />
          </div>
          <div className="grid-2">
            <div className="field">
              <label htmlFor="t-status">Column</label>
              <select id="t-status" className="select" value={status} onChange={(e) => setStatus(e.target.value)}>
                <option value="todo">To Do</option>
                <option value="in_progress">In Progress</option>
                <option value="completed">Completed</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="t-priority">Priority</label>
              <select id="t-priority" className="select" value={priority} onChange={(e) => setPriority(e.target.value)}>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="urgent">Urgent</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="t-type">Type</label>
              <select id="t-type" className="select" value={ticketType} onChange={(e) => setTicketType(e.target.value)}>
                <option value="task">Task</option>
                <option value="feature">Feature</option>
                <option value="bug">Bug</option>
                <option value="ops">IT / Ops</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="t-assignee">Assign To</label>
              <select id="t-assignee" className="select" value={assigneeId} onChange={(e) => setAssigneeId(e.target.value)}>
                <option value="">Unassigned</option>
                {members.map((m) => (
                  <option key={m.user_id} value={m.user_id}>{m.name} ({m.role.replace('_', ' ')})</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="t-integ">Linked Repo / IDE</label>
              <select id="t-integ" className="select" value={integId} onChange={(e) => setIntegId(e.target.value)}>
                <option value="">None</option>
                {integrations.map((i) => (
                  <option key={i.id} value={i.id}>{i.name}</option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="t-branch">Branch Name</label>
              <input id="t-branch" className="input mono" value={branch} onChange={(e) => setBranch(e.target.value)} placeholder="feat/ob-12-fix" />
            </div>
          </div>
          <div className="field">
            <label htmlFor="t-tags">Tags (comma-separated)</label>
            <input id="t-tags" className="input" value={tags} onChange={(e) => setTags(e.target.value)} placeholder="auth, backend, q1" />
          </div>
          <label style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: 'pointer' }}>
            <input type="checkbox" checked={requestAgent} onChange={(e) => setRequestAgent(e.target.checked)} />
            <Sparkles size={14} style={{ color: 'var(--accent)' }} />
            <span>Ask Orbit Agent to post a role-tailored suggestion for the assignee / lead</span>
          </label>
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 6 }}>
            <button type="button" className="btn btn-secondary" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? 'Creating...' : 'Create Ticket'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

export function TicketDrawer({ wsId, ticket, members, onClose, onUpdated, onDeleted }) {
  const [comments, setComments] = useState([]);
  const [commentBody, setCommentBody] = useState('');
  const [loadingComments, setLoadingComments] = useState(true);

  useEffect(() => {
    let active = true;
    setLoadingComments(true);
    api.listComments(wsId, ticket.id)
      .then((data) => { if (active) setComments(data); })
      .finally(() => { if (active) setLoadingComments(false); });
    return () => { active = false; };
  }, [wsId, ticket.id]);

  async function patch(fields) {
    const updated = await api.updateTicket(wsId, ticket.id, fields);
    onUpdated(updated);
  }

  async function handleComment(e) {
    e.preventDefault();
    if (!commentBody.trim()) return;
    const c = await api.addComment(wsId, ticket.id, commentBody);
    setComments((prev) => [...prev, c]);
    setCommentBody('');
  }

  async function handleDelete() {
    await api.deleteTicket(wsId, ticket.id);
    onDeleted(ticket.id);
  }

  return (
    <div className="drawer-backdrop" onClick={onClose}>
      <div className="drawer" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <span className="ticket-key" style={{ fontSize: 13 }}>{ticket.key}</span>
            {ticket.agent_generated && <span className="badge badge-suggestion"><Sparkles size={11} /> Agent</span>}
          </div>
          <div style={{ display: 'flex', gap: 4 }}>
            <button type="button" className="btn btn-ghost btn-icon" title="Delete ticket" onClick={handleDelete}>
              <Trash2 size={16} />
            </button>
            <button type="button" className="btn btn-ghost btn-icon" onClick={onClose}><X size={18} /></button>
          </div>
        </div>

        <div>
          <h2 style={{ margin: '0 0 8px 0', fontSize: 19, lineHeight: 1.3 }}>{ticket.title}</h2>
          <p style={{ margin: 0, color: 'var(--ink-secondary)', fontSize: 13.5 }}>
            {ticket.description || 'No description provided.'}
          </p>
        </div>

        <div className="grid-2" style={{ gap: 10 }}>
          <div className="field">
            <label>Status</label>
            <select className="select" value={ticket.status} onChange={(e) => patch({ status: e.target.value })}>
              <option value="todo">To Do</option>
              <option value="in_progress">In Progress</option>
              <option value="completed">Completed</option>
            </select>
          </div>
          <div className="field">
            <label>Priority</label>
            <select className="select" value={ticket.priority} onChange={(e) => patch({ priority: e.target.value })}>
              <option value="low">Low</option>
              <option value="medium">Medium</option>
              <option value="high">High</option>
              <option value="urgent">Urgent</option>
            </select>
          </div>
          <div className="field">
            <label>Assignee</label>
            <select
              className="select"
              value={ticket.assignee_id ?? ''}
              onChange={(e) => patch({ assignee_id: e.target.value ? Number(e.target.value) : null })}
            >
              <option value="">Unassigned</option>
              {members.map((m) => (
                <option key={m.user_id} value={m.user_id}>{m.name} ({m.role.replace('_', ' ')})</option>
              ))}
            </select>
          </div>
          <div className="field">
            <label>Branch</label>
            <div className="code-pill" style={{ display: 'flex', alignItems: 'center', gap: 6, height: 37 }}>
              <GitBranch size={13} />
              <span>{ticket.linked_branch || 'Unlinked'}</span>
            </div>
          </div>
        </div>

        {ticket.agent_rationale && (
          <div className="alert-bar ok" style={{ marginBottom: 0 }}>
            <Sparkles size={16} style={{ flexShrink: 0 }} />
            <div><strong>Agent Rationale:</strong> {ticket.agent_rationale}</div>
          </div>
        )}

        <div style={{ borderTop: '1px solid var(--border)', paddingTop: 14, display: 'flex', flexDirection: 'column', gap: 10 }}>
          <strong style={{ fontSize: 13 }}>Activity & Agent Suggestions ({comments.length})</strong>
          {loadingComments ? (
            <span style={{ color: 'var(--ink-muted)', fontSize: 13 }}>Loading comments...</span>
          ) : comments.length === 0 ? (
            <span style={{ color: 'var(--ink-muted)', fontSize: 13 }}>No comments yet.</span>
          ) : (
            comments.map((c) => (
              <div key={c.id} className={`comment-item ${c.is_agent ? 'agent' : ''}`}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 7, marginBottom: 4 }}>
                  <span className="avatar avatar-sm" style={{ background: c.author_color }}>
                    {c.is_agent ? 'AI' : c.author_name.slice(0, 1)}
                  </span>
                  <strong style={{ fontSize: 12.5 }}>{c.author_name}</strong>
                  {c.is_agent && <span className="badge badge-suggestion">Agent</span>}
                </div>
                <div style={{ fontSize: 13, color: 'var(--ink-primary)' }}>{c.body}</div>
              </div>
            ))
          )}
          <form onSubmit={handleComment} style={{ display: 'flex', gap: 8, marginTop: 4 }}>
            <input
              className="input"
              value={commentBody}
              onChange={(e) => setCommentBody(e.target.value)}
              placeholder="Add an update or note for the team..."
            />
            <button type="submit" className="btn btn-primary btn-sm"><Send size={14} /></button>
          </form>
        </div>
      </div>
    </div>
  );
}
