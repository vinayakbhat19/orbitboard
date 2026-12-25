from datetime import datetime, timezone
from sqlalchemy.orm import Session

from .models import (
    AgentFinding,
    AuditLog,
    Integration,
    IntegrationEvent,
    Membership,
    PermissionScope,
    Ticket,
    TicketComment,
    Workspace,
)

REPO_EVENT_TYPES = {"push", "pull_request", "ci_passed", "security_alert"}
IDE_EVENT_TYPES = {"ide_todo", "test_failure"}


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def log_audit(
    db: Session,
    workspace_id: int,
    action: str,
    entity_type: str,
    entity_id: int | None,
    details: str,
    actor_id: int | None = None,
    actor_name: str = "Orbit Agent",
):
    db.add(
        AuditLog(
            workspace_id=workspace_id,
            actor_id=actor_id,
            actor_name=actor_name,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            details=details,
        )
    )


def ensure_permission_scope(db: Session, workspace_id: int) -> PermissionScope:
    scope = db.query(PermissionScope).filter(PermissionScope.workspace_id == workspace_id).first()
    if not scope:
        scope = PermissionScope(workspace_id=workspace_id)
        db.add(scope)
        db.commit()
        db.refresh(scope)
    return scope


def _match_ticket_by_branch_or_text(tickets: list[Ticket], branch: str, summary: str) -> Ticket | None:
    branch_l = (branch or "").lower().strip()
    summary_l = (summary or "").lower()
    for t in tickets:
        if t.key.lower() in summary_l:
            return t
    if branch_l and branch_l not in {"main", "master", "develop"}:
        for t in tickets:
            if t.linked_branch and t.linked_branch.lower() == branch_l:
                return t
            key_token = t.key.lower().replace("-", "")
            if key_token in branch_l.replace("-", "") or t.key.lower() in branch_l:
                return t
    return None


def run_permission_scoped_scan(
    db: Session,
    workspace: Workspace,
    actor_id: int | None = None,
    actor_name: str = "Orbit Agent",
) -> tuple[int, list[AgentFinding], int, str | None]:
    """
    Inspect unprocessed integration events and ticket health strictly within
    the workspace's active PermissionScope.
    """
    scope = ensure_permission_scope(db, workspace.id)

    if not scope.can_read_repos and not scope.can_read_ide_events:
        reason = "Agent has no read permissions enabled. Enable 'Read Connected Repos' or 'Read IDE & Coding Space Events' in Permissions."
        log_audit(db, workspace.id, "agent.scan_blocked", "permission_scope", scope.id, reason, actor_id, actor_name)
        db.commit()
        return 0, [], 0, reason

    events = (
        db.query(IntegrationEvent)
        .filter(IntegrationEvent.workspace_id == workspace.id, IntegrationEvent.processed.is_(False))
        .order_by(IntegrationEvent.created_at.asc())
        .all()
    )
    tickets = db.query(Ticket).filter(Ticket.workspace_id == workspace.id).all()
    integrations = {
        i.id: i for i in db.query(Integration).filter(Integration.workspace_id == workspace.id).all()
    }

    created_findings: list[AgentFinding] = []
    scanned_count = 0
    auto_updated = 0

    for ev in events:
        if ev.event_type in REPO_EVENT_TYPES and not scope.can_read_repos:
            continue
        if ev.event_type in IDE_EVENT_TYPES and not scope.can_read_ide_events:
            continue

        integ = integrations.get(ev.integration_id)
        if integ and integ.status != "active":
            continue

        scanned_count += 1
        matched_ticket = _match_ticket_by_branch_or_text(tickets, ev.branch, ev.summary)
        integ_label = integ.name if integ else "Integration"

        if ev.event_type == "ci_passed":
            if matched_ticket and matched_ticket.status != "completed":
                category = "completed"
                role = "lead"
                action = "move_completed"
                title = f"Ready to complete {matched_ticket.key}: CI passed"
                summary = (
                    f"{integ_label} reported passing checks on branch '{ev.branch}' "
                    f"({ev.summary}). Suggest moving {matched_ticket.key} to Completed."
                )
                confidence = 0.91
                if scope.can_auto_update_status:
                    matched_ticket.status = "completed"
                    auto_updated += 1
                    log_audit(
                        db,
                        workspace.id,
                        "ticket.auto_completed",
                        "ticket",
                        matched_ticket.id,
                        f"Agent moved {matched_ticket.key} to completed after CI passed on {ev.branch}",
                    )
            else:
                category = "completed"
                role = "founder"
                action = "notify_only"
                title = f"Release green on {ev.branch}"
                summary = f"CI passed on {integ_label} ({ev.summary}). No open linked ticket needed status change."
                confidence = 0.84

        elif ev.event_type == "pull_request":
            if matched_ticket:
                category = "in_progress"
                role = "lead"
                action = "move_in_progress" if matched_ticket.status == "todo" else "notify_only"
                title = f"PR activity detected for {matched_ticket.key}"
                summary = (
                    f"{ev.author_name} opened/updated a PR on '{ev.branch}': {ev.summary}. "
                    f"Current ticket status is '{matched_ticket.status}'."
                )
                confidence = 0.88
                if scope.can_auto_update_status and matched_ticket.status == "todo":
                    matched_ticket.status = "in_progress"
                    auto_updated += 1
            else:
                category = "in_progress"
                role = "developer"
                action = "create_ticket" if scope.can_suggest_tickets else "notify_only"
                title = f"Untracked PR on {ev.branch}"
                summary = (
                    f"{ev.author_name} has active PR work in {integ_label}: '{ev.summary}'. "
                    f"No Kanban ticket links to branch '{ev.branch}'."
                )
                confidence = 0.82

        elif ev.event_type == "push":
            if matched_ticket and matched_ticket.status == "todo":
                category = "in_progress"
                role = "lead"
                action = "move_in_progress"
                title = f"Code pushed for To Do ticket {matched_ticket.key}"
                summary = (
                    f"Commit by {ev.author_name} on '{ev.branch}': {ev.summary}. "
                    f"Work appears underway—move {matched_ticket.key} to In Progress."
                )
                confidence = 0.86
                if scope.can_auto_update_status:
                    matched_ticket.status = "in_progress"
                    auto_updated += 1
            else:
                category = "in_progress"
                role = "developer"
                action = "notify_only"
                title = f"Active commit on {ev.branch}"
                summary = f"{ev.author_name} pushed to {integ_label}: {ev.summary}."
                confidence = 0.78

        elif ev.event_type == "ide_todo":
            category = "todo"
            role = "developer"
            action = "create_ticket" if scope.can_suggest_tickets else "notify_only"
            title = f"IDE TODO detected: {ev.summary[:140]}"
            summary = (
                f"Coding space '{integ_label}' flagged an un-ticketed TODO on '{ev.branch}' "
                f"by {ev.author_name}. {ev.details or 'Consider tracking this on the board.'}"
            )
            confidence = 0.80

        elif ev.event_type == "test_failure":
            category = "blocker"
            role = "developer"
            action = "create_ticket" if scope.can_suggest_tickets else "notify_only"
            title = f"Failing tests on {ev.branch}"
            summary = (
                f"{integ_label} reported a test failure: {ev.summary}. "
                f"{ev.details or 'Assign to the branch owner to unblock sprint progress.'}"
            )
            confidence = 0.93

        elif ev.event_type == "security_alert":
            category = "blocker"
            role = "it_admin"
            action = "create_ticket" if scope.can_suggest_tickets else "notify_only"
            title = f"Security/IT alert: {ev.summary[:140]}"
            summary = (
                f"{integ_label} raised a security finding on '{ev.branch}'. "
                f"{ev.details or 'IT Admin review recommended before next deploy.'}"
            )
            confidence = 0.95

        else:
            ev.processed = True
            continue

        finding = AgentFinding(
            workspace_id=workspace.id,
            ticket_id=matched_ticket.id if matched_ticket else None,
            event_id=ev.id,
            category=category,
            target_role=role,
            target_user_id=matched_ticket.assignee_id if matched_ticket else None,
            title=title,
            summary=summary,
            suggested_action=action,
            confidence=confidence,
            status="open",
        )
        db.add(finding)
        created_findings.append(finding)
        ev.processed = True

    # Also check ticket hygiene if lead notifications are allowed
    if scope.can_notify_lead:
        unassigned_urgent = [
            t
            for t in tickets
            if t.status == "todo" and t.priority in {"high", "urgent"} and t.assignee_id is None
        ]
        for t in unassigned_urgent:
            exists = (
                db.query(AgentFinding)
                .filter(
                    AgentFinding.workspace_id == workspace.id,
                    AgentFinding.ticket_id == t.id,
                    AgentFinding.category == "suggestion",
                    AgentFinding.status == "open",
                )
                .first()
            )
            if not exists:
                f = AgentFinding(
                    workspace_id=workspace.id,
                    ticket_id=t.id,
                    category="suggestion",
                    target_role="lead",
                    title=f"Unassigned {t.priority} priority ticket: {t.key}",
                    summary=(
                        f"{t.key} ('{t.title}') is sitting in To Do with no assignee. "
                        f"As Lead/Founder, assign an owner or connect a branch to track progress."
                    ),
                    suggested_action="notify_only",
                    confidence=0.89,
                    status="open",
                )
                db.add(f)
                created_findings.append(f)

    log_audit(
        db,
        workspace.id,
        "agent.scan_completed",
        "workspace",
        workspace.id,
        f"Scanned {scanned_count} permitted events; generated {len(created_findings)} findings; auto-updated {auto_updated} tickets.",
        actor_id,
        actor_name,
    )
    db.commit()
    for f in created_findings:
        db.refresh(f)

    return scanned_count, created_findings, auto_updated, None


def suggest_for_manual_ticket(db: Session, workspace_id: int, ticket: Ticket) -> AgentFinding | None:
    """
    When a user manually raises a ticket, the agent checks its permission scope
    and generates a concise role-tailored recommendation for the assignee/lead.
    """
    scope = ensure_permission_scope(db, workspace_id)
    if not scope.can_suggest_tickets:
        return None

    target_role = "lead"
    assignee_role = None
    if ticket.assignee_id:
        mem = (
            db.query(Membership)
            .filter(Membership.workspace_id == workspace_id, Membership.user_id == ticket.assignee_id)
            .first()
        )
        if mem:
            assignee_role = mem.role
            target_role = mem.role

    text = f"{ticket.title} {ticket.description} {ticket.tags}".lower()
    tips = []
    if ticket.ticket_type == "bug" or any(w in text for w in ("error", "crash", "fail", "bug", "broken")):
        tips.append("Attach failing test output or branch logs so the developer can reproduce quickly.")
        target_role = assignee_role or "developer"
    if any(w in text for w in ("auth", "security", "secret", "ssl", "infra", "deploy", "docker", "vpc", "role")):
        tips.append("Loop in IT Admin to verify permissions, environment secrets, and webhook signing.")
        target_role = "it_admin"
    if ticket.priority in {"high", "urgent"}:
        tips.append("Flagged high priority — consider assigning a dedicated owner and linking a tracking branch.")
    if not ticket.linked_branch:
        tips.append(f"Tip: name your branch including '{ticket.key.lower()}' so the agent tracks PRs and CI automatically.")

    summary = " ".join(tips) if tips else (
        f"Ticket {ticket.key} logged cleanly. Connect a branch matching '{ticket.key.lower()}' "
        "to receive automated In Progress / Completed suggestions from repo and IDE events."
    )

    comment = TicketComment(
        ticket_id=ticket.id,
        author_id=None,
        body=f"Agent suggestion ({target_role.replace('_', ' ').title()}): {summary}",
        is_agent=True,
    )
    db.add(comment)

    finding = AgentFinding(
        workspace_id=workspace_id,
        ticket_id=ticket.id,
        category="suggestion",
        target_role=target_role,
        target_user_id=ticket.assignee_id,
        title=f"Action plan for {ticket.key}: {ticket.title[:100]}",
        summary=summary,
        suggested_action="notify_only",
        confidence=0.83,
        status="open",
    )
    db.add(finding)
    db.commit()
    db.refresh(finding)
    return finding
