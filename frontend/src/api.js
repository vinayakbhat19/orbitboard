const TOKEN_KEY = 'orbitboard_token';

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = {
    'Content-Type': 'application/json',
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(options.headers || {}),
  };
  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data.detail) msg = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
    } catch {
      // ignore json parse error
    }
    throw new Error(msg);
  }
  return res.json();
}

export const api = {
  // Auth
  login: (email, password) => request('/api/auth/login', { method: 'POST', body: JSON.stringify({ email, password }) }),
  register: (name, email, password) =>
    request('/api/auth/register', { method: 'POST', body: JSON.stringify({ name, email, password }) }),
  me: () => request('/api/auth/me'),

  // Workspaces
  listWorkspaces: () => request('/api/workspaces'),
  createWorkspace: (payload) => request('/api/workspaces', { method: 'POST', body: JSON.stringify(payload) }),
  acceptInvite: (token) => request('/api/invites/accept', { method: 'POST', body: JSON.stringify({ token }) }),

  // Members & Invites
  listMembers: (wsId) => request(`/api/workspaces/${wsId}/members`),
  updateMemberRole: (wsId, memberId, role) =>
    request(`/api/workspaces/${wsId}/members/${memberId}`, { method: 'PATCH', body: JSON.stringify({ role }) }),
  listInvites: (wsId) => request(`/api/workspaces/${wsId}/invites`),
  createInvite: (wsId, payload) =>
    request(`/api/workspaces/${wsId}/invites`, { method: 'POST', body: JSON.stringify(payload) }),

  // Tickets
  listTickets: (wsId, params = {}) => {
    const qs = new URLSearchParams();
    if (params.search) qs.set('search', params.search);
    if (params.assignee_id) qs.set('assignee_id', String(params.assignee_id));
    const qStr = qs.toString();
    return request(`/api/workspaces/${wsId}/tickets${qStr ? `?${qStr}` : ''}`);
  },
  createTicket: (wsId, payload) =>
    request(`/api/workspaces/${wsId}/tickets`, { method: 'POST', body: JSON.stringify(payload) }),
  updateTicket: (wsId, ticketId, payload) =>
    request(`/api/workspaces/${wsId}/tickets/${ticketId}`, { method: 'PATCH', body: JSON.stringify(payload) }),
  deleteTicket: (wsId, ticketId) =>
    request(`/api/workspaces/${wsId}/tickets/${ticketId}`, { method: 'DELETE' }),
  listComments: (wsId, ticketId) => request(`/api/workspaces/${wsId}/tickets/${ticketId}/comments`),
  addComment: (wsId, ticketId, body) =>
    request(`/api/workspaces/${wsId}/tickets/${ticketId}/comments`, { method: 'POST', body: JSON.stringify({ body }) }),

  // Integrations & Events
  listIntegrations: (wsId) => request(`/api/workspaces/${wsId}/integrations`),
  createIntegration: (wsId, payload) =>
    request(`/api/workspaces/${wsId}/integrations`, { method: 'POST', body: JSON.stringify(payload) }),
  toggleIntegration: (wsId, integId) =>
    request(`/api/workspaces/${wsId}/integrations/${integId}/toggle`, { method: 'PATCH' }),
  emitEvent: (wsId, integId, payload) =>
    request(`/api/workspaces/${wsId}/integrations/${integId}/events`, { method: 'POST', body: JSON.stringify(payload) }),
  listEvents: (wsId) => request(`/api/workspaces/${wsId}/events`),

  // Permissions & Audit
  getPermissions: (wsId) => request(`/api/workspaces/${wsId}/permissions`),
  updatePermissions: (wsId, payload) =>
    request(`/api/workspaces/${wsId}/permissions`, { method: 'PATCH', body: JSON.stringify(payload) }),
  listAudit: (wsId) => request(`/api/workspaces/${wsId}/audit`),

  // Agent
  listFindings: (wsId, role = 'all', status = 'all') =>
    request(`/api/workspaces/${wsId}/agent/findings?role=${encodeURIComponent(role)}&status=${encodeURIComponent(status)}`),
  runScan: (wsId) => request(`/api/workspaces/${wsId}/agent/scan`, { method: 'POST' }),
  applyFinding: (wsId, findingId) =>
    request(`/api/workspaces/${wsId}/agent/findings/${findingId}/apply`, { method: 'POST' }),
  dismissFinding: (wsId, findingId) =>
    request(`/api/workspaces/${wsId}/agent/findings/${findingId}/dismiss`, { method: 'POST' }),
};
