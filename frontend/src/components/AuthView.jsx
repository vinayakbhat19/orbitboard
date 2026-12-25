import { useState } from 'react';
import { ShieldCheck, GitBranch, Sparkles, Users } from 'lucide-react';
import { api, setToken } from '../api';

const DEMO_ACCOUNTS = [
  { label: 'Lead', name: 'Aarav Mehta', email: 'lead@orbitboard.dev' },
  { label: 'Founder', name: 'Priya Nair', email: 'founder@orbitboard.dev' },
  { label: 'IT Admin', name: 'Rohan Kulkarni', email: 'it@orbitboard.dev' },
  { label: 'Developer', name: 'Maya Chen', email: 'dev@orbitboard.dev' },
];

export default function AuthView({ onAuth }) {
  const [mode, setMode] = useState('login');
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  async function handleSubmit(e) {
    e.preventDefault();
    setError('');
    setLoading(true);
    try {
      const res = mode === 'login'
        ? await api.login(email, password)
        : await api.register(name, email, password);
      setToken(res.token);
      onAuth(res.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function loginDemo(demoEmail) {
    setError('');
    setLoading(true);
    try {
      const res = await api.login(demoEmail, 'demo1234');
      setToken(res.token);
      onAuth(res.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="auth-shell">
      <section className="auth-hero">
        <div className="auth-brand">
          <span className="brand-mark">O</span>
          <span>OrbitBoard</span>
        </div>
        <div>
          <h1>Startup Kanban powered by permission-scoped agents.</h1>
          <p>
            An open-source, self-hosted ticket tracker built for fast-moving startups.
            Create a workspace, assign roles across founders, leads, IT, and developers,
            connect repos and IDEs, and let agents surface what is To Do, In Progress, or Completed.
          </p>
          <div className="auth-points">
            <div className="auth-point">
              <Users size={18} />
              <span>Lead creates the workspace and invites founders, IT admins, and devs with direct roles.</span>
            </div>
            <div className="auth-point">
              <GitBranch size={18} />
              <span>Connect GitHub repos, VS Code, Cursor, or Codespaces via webhooks.</span>
            </div>
            <div className="auth-point">
              <ShieldCheck size={18} />
              <span>Agents strictly respect workspace permission toggles before scanning activity.</span>
            </div>
            <div className="auth-point">
              <Sparkles size={18} />
              <span>Raise tickets manually and receive role-tailored findings and next steps.</span>
            </div>
          </div>
        </div>
        <div style={{ fontSize: 12.5, color: '#94A3B8' }}>
          Open source · Python FastAPI + React · SQLite self-hosted
        </div>
      </section>

      <section className="auth-panel">
        <div className="auth-card">
          <div className="auth-tabs" role="tablist">
            <button
              type="button"
              id="tab-login"
              className={`auth-tab ${mode === 'login' ? 'active' : ''}`}
              onClick={() => { setMode('login'); setError(''); }}
            >
              Sign In
            </button>
            <button
              type="button"
              id="tab-register"
              className={`auth-tab ${mode === 'register' ? 'active' : ''}`}
              onClick={() => { setMode('register'); setError(''); }}
            >
              Create Account
            </button>
          </div>

          <form className="form-stack" onSubmit={handleSubmit}>
            {mode === 'register' && (
              <div className="field">
                <label htmlFor="auth-name">Full Name</label>
                <input
                  id="auth-name"
                  className="input"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="Alex Sharma"
                  required
                />
              </div>
            )}
            <div className="field">
              <label htmlFor="auth-email">Work Email</label>
              <input
                id="auth-email"
                type="email"
                className="input"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@startup.dev"
                required
              />
            </div>
            <div className="field">
              <label htmlFor="auth-password">Password</label>
              <input
                id="auth-password"
                type="password"
                className="input"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                required
              />
            </div>
            {error && <div style={{ color: '#991B1B', fontSize: 13 }}>{error}</div>}
            <button id="auth-submit" className="btn btn-primary" type="submit" disabled={loading}>
              {loading ? 'Signing in...' : mode === 'login' ? 'Sign In' : 'Create Account'}
            </button>
          </form>

          <div style={{ marginTop: 22, paddingTop: 18, borderTop: '1px solid var(--border)' }}>
            <div style={{ fontSize: 12, fontWeight: 600, color: 'var(--ink-muted)' }}>
              Quick demo personas (NovaPay Startup · password: <span className="mono">demo1234</span>)
            </div>
            <div className="demo-grid">
              {DEMO_ACCOUNTS.map((acct) => (
                <button
                  key={acct.email}
                  type="button"
                  className="demo-btn"
                  disabled={loading}
                  onClick={() => loginDemo(acct.email)}
                >
                  <strong>{acct.label}</strong>
                  <span>{acct.name}</span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}
