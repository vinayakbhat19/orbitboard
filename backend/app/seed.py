import secrets
from sqlalchemy.orm import Session

from .agent import log_audit
from .models import (
    AgentFinding,
    Integration,
    IntegrationEvent,
    Invite,
    Membership,
    PermissionScope,
    Ticket,
    TicketComment,
    User,
    Workspace,
)
from .security import hash_password


DEMO_USERS = [
    ("Aarav Mehta", "lead@orbitboard.dev", "lead", "#0F766E"),
    ("Priya Nair", "founder@orbitboard.dev", "founder", "#B45309"),
    ("Rohan Kulkarni", "it@orbitboard.dev", "it_admin", "#1D4ED8"),
    ("Maya Chen", "dev@orbitboard.dev", "developer", "#BE123C"),
]


def seed_demo_data(db: Session):
    """Idempotently seed a realistic startup workspace if the DB is empty."""
    if db.query(User).first() is not None:
        return

    users_by_role: dict[str, User] = {}
    pw = hash_password("demo1234")
    for name, email, role, color in DEMO_USERS:
        u = User(name=name, email=email, password_hash=pw, avatar_color=color)
        db.add(u)
        db.flush()
        users_by_role[role] = u

    lead = users_by_role["lead"]
    founder = users_by_role["founder"]
    it_admin = users_by_role["it_admin"]
    dev = users_by_role["developer"]

    ws = Workspace(
        name="NovaPay Startup",
        slug="novapay-startup",
        description="Core fintech API, merchant dashboard, and self-hosted IT infrastructure.",
        key_prefix="NP",
        ticket_counter=6,
        created_by_id=lead.id,
    )
    db.add(ws)
    db.flush()

    for role, u in users_by_role.items():
        db.add(Membership(workspace_id=ws.id, user_id=u.id, role=role))

    db.add(
        PermissionScope(
            workspace_id=ws.id,
            can_read_repos=True,
            can_read_ide_events=True,
            can_suggest_tickets=True,
            can_auto_update_status=False,
            can_notify_lead=True,
            updated_by_id=lead.id,
        )
    )

    gh = Integration(
        workspace_id=ws.id,
        kind="github_repo",
        name="novapay-hq/core-api",
        target_url="https://github.com/novapay-hq/core-api",
        branch="main",
        webhook_secret=secrets.token_hex(16),
        connected_by_id=lead.id,
        status="active",
    )
    vscode = Integration(
        workspace_id=ws.id,
        kind="vscode_ide",
        name="Maya's VS Code Space",
        target_url="vscode://novapay/core-api",
        branch="feat/np-2-webhook-retry",
        webhook_secret=secrets.token_hex(16),
        connected_by_id=dev.id,
        status="active",
    )
    codespace = Integration(
        workspace_id=ws.id,
        kind="codespace",
        name="IT Staging Codespace",
        target_url="https://codespaces.new/novapay-hq/infra",
        branch="ops/np-5-sso",
        webhook_secret=secrets.token_hex(16),
        connected_by_id=it_admin.id,
        status="active",
    )
    db.add_all([gh, vscode, codespace])
    db.flush()

    t1 = Ticket(
        workspace_id=ws.id,
        key="NP-1",
        title="Add role-based invite links for onboarding founders",
        description="Allow workspace leads to generate single-use invite links with pre-assigned roles (founder, IT admin, developer).",
        status="completed",
        priority="high",
        ticket_type="feature",
        creator_id=founder.id,
        assignee_id=lead.id,
        linked_integration_id=gh.id,
        linked_branch="feat/np-1-rbac-invites",
        tags="rbac,onboarding",
        position=0,
    )
    t2 = Ticket(
        workspace_id=ws.id,
        key="NP-2",
        title="Implement exponential backoff for payment webhook retries",
        description="Failed partner webhooks should retry 5 times with jitter and alert IT if dead-letter queue grows.",
        status="in_progress",
        priority="urgent",
        ticket_type="feature",
        creator_id=lead.id,
        assignee_id=dev.id,
        linked_integration_id=gh.id,
        linked_branch="feat/np-2-webhook-retry",
        tags="payments,backend",
        position=0,
    )
    t3 = Ticket(
        workspace_id=ws.id,
        key="NP-3",
        title="Fix OAuth callback timeout in staging IDE preview",
        description="Developers running VS Code port-forward hit a 30s timeout when signing in locally.",
        status="in_progress",
        priority="high",
        ticket_type="bug",
        creator_id=dev.id,
        assignee_id=dev.id,
        linked_integration_id=vscode.id,
        linked_branch="fix/np-3-oauth-timeout",
        tags="auth,ide",
        position=1,
    )
    t4 = Ticket(
        workspace_id=ws.id,
        key="NP-4",
        title="Prepare Q1 investor velocity snapshot from board metrics",
        description="Summarize completed sprint tickets, blockers, and deployment reliability for Friday founder sync.",
        status="todo",
        priority="medium",
        ticket_type="task",
        creator_id=founder.id,
        assignee_id=founder.id,
        tags="founder,metrics",
        position=0,
    )
    t5 = Ticket(
        workspace_id=ws.id,
        key="NP-5",
        title="Rotate webhook signing secrets across staging & prod",
        description="Ensure all connected repos verify HMAC signatures before accepting push/PR payloads.",
        status="todo",
        priority="urgent",
        ticket_type="ops",
        creator_id=it_admin.id,
        assignee_id=it_admin.id,
        linked_integration_id=codespace.id,
        linked_branch="ops/np-5-sso",
        tags="security,it",
        position=1,
    )
    t6 = Ticket(
        workspace_id=ws.id,
        key="NP-6",
        title="Audit rate limiter headers for public API endpoints",
        description="Unassigned high-priority item raised manually from customer feedback.",
        status="todo",
        priority="high",
        ticket_type="ops",
        creator_id=lead.id,
        assignee_id=None,
        tags="api,performance",
        position=2,
    )
    db.add_all([t1, t2, t3, t4, t5, t6])
    db.flush()

    db.add(
        TicketComment(
            ticket_id=t2.id,
            author_id=dev.id,
            body="Core retry worker is pushed to feat/np-2-webhook-retry. Adding dead-letter metrics next.",
            is_agent=False,
        )
    )
    db.add(
        TicketComment(
            ticket_id=t2.id,
            author_id=None,
            body="Agent observation: 3 commits detected on feat/np-2-webhook-retry in the last 24h. Test suite green.",
            is_agent=True,
        )
    )

    ev1 = IntegrationEvent(
        workspace_id=ws.id,
        integration_id=gh.id,
        event_type="ci_passed",
        summary="CI green for feat/np-2-webhook-retry (42/42 tests passed)",
        details="All webhook retry backoff unit & integration tests passed in 18s.",
        branch="feat/np-2-webhook-retry",
        author_name="Maya Chen",
        processed=True,
    )
    ev2 = IntegrationEvent(
        workspace_id=ws.id,
        integration_id=vscode.id,
        event_type="ide_todo",
        summary="TODO(security): validate webhook timestamp window to prevent replay attacks",
        details="Detected in webhooks/verifier.py:84 inside Maya's VS Code Space.",
        branch="feat/np-2-webhook-retry",
        author_name="Maya Chen",
        processed=True,
    )
    ev3 = IntegrationEvent(
        workspace_id=ws.id,
        integration_id=codespace.id,
        event_type="security_alert",
        summary="Staging webhook secret older than 90 days",
        details="Recommended rotation before public beta launch.",
        branch="ops/np-5-sso",
        author_name="Security Bot",
        processed=True,
    )
    ev4 = IntegrationEvent(
        workspace_id=ws.id,
        integration_id=gh.id,
        event_type="push",
        summary="Unprocessed push: refined OAuth timeout retry on fix/np-3-oauth-timeout",
        details="Ready for the next permission-scoped agent scan.",
        branch="fix/np-3-oauth-timeout",
        author_name="Maya Chen",
        processed=False,
    )
    db.add_all([ev1, ev2, ev3, ev4])
    db.flush()

    findings = [
        AgentFinding(
            workspace_id=ws.id,
            ticket_id=t2.id,
            event_id=ev1.id,
            category="completed",
            target_role="lead",
            target_user_id=lead.id,
            title="Ready to complete NP-2: CI checks passed",
            summary="novapay-hq/core-api reported 42/42 passing tests on 'feat/np-2-webhook-retry'. Approve moving NP-2 to Completed.",
            suggested_action="move_completed",
            confidence=0.92,
            status="open",
        ),
        AgentFinding(
            workspace_id=ws.id,
            ticket_id=None,
            event_id=ev2.id,
            category="todo",
            target_role="developer",
            target_user_id=dev.id,
            title="IDE TODO: Add webhook replay timestamp check",
            summary="Maya's VS Code Space surfaced a TODO comment in webhooks/verifier.py:84. Convert this into a tracked To Do ticket.",
            suggested_action="create_ticket",
            confidence=0.84,
            status="open",
        ),
        AgentFinding(
            workspace_id=ws.id,
            ticket_id=t5.id,
            event_id=ev3.id,
            category="blocker",
            target_role="it_admin",
            target_user_id=it_admin.id,
            title="IT Alert: Rotate staging webhook signing secret",
            summary="IT Staging Codespace detected a signing secret older than 90 days. Coordinate rotation with NP-5 before launch.",
            suggested_action="notify_only",
            confidence=0.95,
            status="open",
        ),
        AgentFinding(
            workspace_id=ws.id,
            ticket_id=t6.id,
            event_id=None,
            category="suggestion",
            target_role="founder",
            target_user_id=founder.id,
            title="Unassigned high-priority ticket: NP-6",
            summary="NP-6 ('Audit rate limiter headers for public API endpoints') has no owner. Assign a developer or IT admin to keep sprint velocity healthy.",
            suggested_action="notify_only",
            confidence=0.89,
            status="open",
        ),
    ]
    db.add_all(findings)

    db.add(
        Invite(
            workspace_id=ws.id,
            email="new-dev@novapay.dev",
            role="developer",
            token="demo-invite-token-novapay",
            invited_by_id=lead.id,
            status="pending",
        )
    )

    log_audit(
        db,
        ws.id,
        "workspace.created",
        "workspace",
        ws.id,
        "Workspace NovaPay Startup initialized with lead, founder, IT admin, and developer roles.",
        lead.id,
        lead.name,
    )
    log_audit(
        db,
        ws.id,
        "integration.connected",
        "integration",
        gh.id,
        "Connected GitHub repository novapay-hq/core-api (branch: main).",
        lead.id,
        lead.name,
    )
    log_audit(
        db,
        ws.id,
        "agent.scan_completed",
        "workspace",
        ws.id,
        "Initial permission-scoped scan generated 4 role-tailored findings.",
    )
    db.commit()
