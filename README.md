# OrbitBoard

An open-source, self-hosted **Jira / Kanban ticket and tracking system for startups**, built with **Python (FastAPI + SQLAlchemy)** and **React (Vite)**.

A **Lead** creates a workspace, invites **Founders**, **IT Admins**, **Developers**, and **Members** with direct role assignments, connects GitHub repos / IDEs / coding spaces via webhooks, and lets **permission-scoped AI agents** inspect activity to report what is **To Do**, **In Progress**, or **Completed**—while still letting anyone raise tickets manually and get role-tailored suggestions.

## Features

- **Workspaces & RBAC:** Lead creates a workspace and invites teammates with `lead`, `founder`, `it_admin`, `developer`, or `member` roles (via shareable invite token or direct add).
- **Kanban Board:** Drag-and-drop columns (`To Do`, `In Progress`, `Completed`), priorities, types, branch links, search/role filters, and slide-over ticket details with comments.
- **Manual Ticket Raising + Agent Suggestions:** Any member can raise a ticket and optionally receive an automatic, role-tailored recommendation posted directly to the ticket.
- **Repo, IDE & Coding Space Integrations:** Connect GitHub repos, VS Code, Cursor, or cloud coding spaces. Ingest real events via webhook (`POST /api/workspaces/{id}/integrations/{integ_id}/events`) or use the built-in event simulator.
- **Permission-Scoped Agent Engine:** Explicit workspace permission toggles (`can_read_repos`, `can_read_ide_events`, `can_suggest_tickets`, `can_auto_update_status`, `can_notify_lead`). Nothing is scanned unless permitted.
- **Audit Log:** Every permission change, role update, agent scan, and ticket status move is recorded chronologically.

## Quick Start (Local)

### 1. Backend (Python FastAPI)

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

API docs are available at `http://localhost:8000/docs`.

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

### Demo Accounts (Seeded Automatically)

Password for all demo personas: `demo1234`

| Role | Email |
| :--- | :--- |
| Lead | `lead@orbitboard.dev` |
| Founder | `founder@orbitboard.dev` |
| IT Admin | `it@orbitboard.dev` |
| Developer | `dev@orbitboard.dev` |

## Docker Compose

```bash
docker compose up --build
```

## Run Tests

```bash
cd backend
PYTHONPATH=. .venv/bin/pytest -v
```

## License

MIT — free to self-host, fork, and customize for your startup.
