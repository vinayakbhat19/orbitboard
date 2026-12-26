import os
import re
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from .agent import (
    ensure_permission_scope,
    log_audit,
    run_permission_scoped_scan,
    suggest_for_manual_ticket,
)
from .realtime import manager
from .database import Base, SessionLocal, engine, get_db
from .models import (
    AgentFinding,
    AuditLog,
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
from .schemas import (
    AcceptInviteRequest,
    AgentFindingOut,
    AgentScanResponse,
    AuditLogOut,
    AuthResponse,
    CommentCreate,
    CommentOut,
    IntegrationCreate,
    IntegrationEventCreate,
    IntegrationEventOut,
    IntegrationOut,
    InviteCreate,
    InviteOut,
    LoginRequest,
    MemberOut,
    MemberRoleUpdate,
    PermissionScopeOut,
    PermissionScopeUpdate,
    RegisterRequest,
    TicketCreate,
    TicketOut,
    TicketUpdate,
    UserOut,
    VALID_EVENT_TYPES,
    VALID_INTEGRATION_KINDS,
    VALID_PRIORITIES,
    VALID_ROLES,
    VALID_STATUSES,
    VALID_TICKET_TYPES,
    WorkspaceCreate,
    WorkspaceOut,
)
from .security import create_access_token, decode_access_token, hash_password, verify_password
from .seed import seed_demo_data

AVATAR_COLORS = ["#0F766E", "#B45309", "#1D4ED8", "#BE123C", "#047857", "#334155", "#C2410C"]


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="OrbitBoard API",
    description="Open-source startup Jira/Kanban ticket tracking with role-based workspaces, repo/IDE integrations, and permission-scoped AI agents.",
    version="0.1.0",
    lifespan=lifespan,
)

cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000").split(",")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in cors_origins if o.strip()] + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

WS_MUTATION_RE = re.compile(r"^/api/workspaces/(\d+)/([^/]+)")


@app.middleware("http")
async def realtime_sync_middleware(request, call_next):
    response = await call_next(request)
    if request.method in {"POST", "PATCH", "PUT", "DELETE"} and response.status_code < 400:
        m = WS_MUTATION_RE.match(request.url.path)
        if m:
            ws_id = int(m.group(1))
            resource = m.group(2)
            await manager.broadcast(
                ws_id,
                "workspace.sync",
                {
                    "resource": resource,
                    "method": request.method,
                    "path": request.url.path,
                },
            )
    return response



def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "workspace"


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing authentication token")
    token = authorization.split(" ", 1)[1].strip()
    payload = decode_access_token(token)
    if not payload or "sub" not in payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def require_membership(db: Session, workspace_id: int, user_id: int) -> tuple[Workspace, Membership]:
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    mem = (
        db.query(Membership)
        .filter(Membership.workspace_id == workspace_id, Membership.user_id == user_id)
        .first()
    )
    if not mem:
        raise HTTPException(status_code=403, detail="You are not a member of this workspace")
    return ws, mem


def require_admin_role(mem: Membership):
    if mem.role not in {"lead", "founder", "it_admin"}:
        raise HTTPException(status_code=403, detail="Requires lead, founder, or IT admin role")


def serialize_ticket(db: Session, t: Ticket, users_map: dict, mem_role_map: dict, integ_map: dict) -> TicketOut:
    creator = users_map.get(t.creator_id)
    assignee = users_map.get(t.assignee_id) if t.assignee_id else None
    integ = integ_map.get(t.linked_integration_id) if t.linked_integration_id else None
    comment_count = db.query(TicketComment).filter(TicketComment.ticket_id == t.id).count()
    return TicketOut(
        id=t.id,
        workspace_id=t.workspace_id,
        key=t.key,
        title=t.title,
        description=t.description,
        status=t.status,
        priority=t.priority,
        ticket_type=t.ticket_type,
        creator_id=t.creator_id,
        creator_name=creator.name if creator else "Unknown",
        assignee_id=t.assignee_id,
        assignee_name=assignee.name if assignee else None,
        assignee_color=assignee.avatar_color if assignee else None,
        assignee_role=mem_role_map.get(t.assignee_id) if t.assignee_id else None,
        linked_integration_id=t.linked_integration_id,
        linked_integration_name=integ.name if integ else None,
        linked_branch=t.linked_branch,
        agent_generated=t.agent_generated,
        agent_rationale=t.agent_rationale,
        tags=t.tags,
        position=t.position,
        comment_count=comment_count,
        created_at=t.created_at,
        updated_at=t.updated_at,
    )


def serialize_finding(db: Session, f: AgentFinding) -> AgentFindingOut:
    t_key = None
    if f.ticket_id:
        t = db.query(Ticket).filter(Ticket.id == f.ticket_id).first()
        t_key = t.key if t else None
    return AgentFindingOut(
        id=f.id,
        workspace_id=f.workspace_id,
        ticket_id=f.ticket_id,
        ticket_key=t_key,
        event_id=f.event_id,
        category=f.category,
        target_role=f.target_role,
        target_user_id=f.target_user_id,
        title=f.title,
        summary=f.summary,
        suggested_action=f.suggested_action,
        confidence=f.confidence,
        status=f.status,
        applied_at=f.applied_at,
        created_at=f.created_at,
    )


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "orbitboard", "version": "0.1.0"}


# --- Auth ---
@app.post("/api/auth/register", response_model=AuthResponse)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=400, detail="Email is already registered")
    user = User(
        name=payload.name.strip(),
        email=email,
        password_hash=hash_password(payload.password),
        avatar_color=AVATAR_COLORS[hash(email) % len(AVATAR_COLORS)],
    )
    db.add(user)
    db.flush()

    # Auto-accept any pending invites for this email
    pending = db.query(Invite).filter(Invite.email == email, Invite.status == "pending").all()
    for inv in pending:
        exists = (
            db.query(Membership)
            .filter(Membership.workspace_id == inv.workspace_id, Membership.user_id == user.id)
            .first()
        )
        if not exists:
            db.add(Membership(workspace_id=inv.workspace_id, user_id=user.id, role=inv.role))
        inv.status = "accepted"

    db.commit()
    db.refresh(user)
    token = create_access_token(user.id, user.email)
    return AuthResponse(token=token, user=UserOut.model_validate(user))


@app.post("/api/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(user.id, user.email)
    return AuthResponse(token=token, user=UserOut.model_validate(user))


@app.get("/api/auth/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return UserOut.model_validate(current_user)


# --- Workspaces ---
@app.get("/api/workspaces", response_model=list[WorkspaceOut])
def list_workspaces(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    memberships = db.query(Membership).filter(Membership.user_id == current_user.id).all()
    out = []
    for m in memberships:
        ws = db.query(Workspace).filter(Workspace.id == m.workspace_id).first()
        if not ws:
            continue
        out.append(
            WorkspaceOut(
                id=ws.id,
                name=ws.name,
                slug=ws.slug,
                description=ws.description,
                key_prefix=ws.key_prefix,
                my_role=m.role,
                member_count=db.query(Membership).filter(Membership.workspace_id == ws.id).count(),
                ticket_count=db.query(Ticket).filter(Ticket.workspace_id == ws.id).count(),
                open_findings_count=db.query(AgentFinding)
                .filter(AgentFinding.workspace_id == ws.id, AgentFinding.status == "open")
                .count(),
                created_at=ws.created_at,
            )
        )
    return out


@app.post("/api/workspaces", response_model=WorkspaceOut)
def create_workspace(
    payload: WorkspaceCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    base_slug = slugify(payload.name)
    slug = base_slug
    i = 1
    while db.query(Workspace).filter(Workspace.slug == slug).first():
        i += 1
        slug = f"{base_slug}-{i}"
    prefix = re.sub(r"[^A-Za-z0-9]", "", payload.key_prefix.upper())[:8] or "OB"
    ws = Workspace(
        name=payload.name.strip(),
        slug=slug,
        description=payload.description.strip(),
        key_prefix=prefix,
        ticket_counter=0,
        created_by_id=current_user.id,
    )
    db.add(ws)
    db.flush()
    # Creator automatically becomes the workspace lead
    db.add(Membership(workspace_id=ws.id, user_id=current_user.id, role="lead"))
    db.add(PermissionScope(workspace_id=ws.id, updated_by_id=current_user.id))
    log_audit(
        db,
        ws.id,
        "workspace.created",
        "workspace",
        ws.id,
        f"Created workspace '{ws.name}' with prefix {prefix}.",
        current_user.id,
        current_user.name,
    )
    db.commit()
    db.refresh(ws)
    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        key_prefix=ws.key_prefix,
        my_role="lead",
        member_count=1,
        ticket_count=0,
        open_findings_count=0,
        created_at=ws.created_at,
    )


# --- Members & Invites ---
@app.get("/api/workspaces/{workspace_id}/members", response_model=list[MemberOut])
def list_members(workspace_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_membership(db, workspace_id, current_user.id)
    mems = db.query(Membership).filter(Membership.workspace_id == workspace_id).all()
    out = []
    for m in mems:
        u = db.query(User).filter(User.id == m.user_id).first()
        if u:
            out.append(
                MemberOut(
                    id=m.id,
                    user_id=u.id,
                    name=u.name,
                    email=u.email,
                    avatar_color=u.avatar_color,
                    role=m.role,
                    joined_at=m.joined_at,
                )
            )
    return out


@app.patch("/api/workspaces/{workspace_id}/members/{member_id}", response_model=MemberOut)
def update_member_role(
    workspace_id: int,
    member_id: int,
    payload: MemberRoleUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, my_mem = require_membership(db, workspace_id, current_user.id)
    require_admin_role(my_mem)
    if payload.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Choose from: {sorted(VALID_ROLES)}")
    target = (
        db.query(Membership)
        .filter(Membership.id == member_id, Membership.workspace_id == workspace_id)
        .first()
    )
    if not target:
        raise HTTPException(status_code=404, detail="Member not found")
    old_role = target.role
    target.role = payload.role
    u = db.query(User).filter(User.id == target.user_id).first()
    log_audit(
        db,
        workspace_id,
        "member.role_updated",
        "membership",
        target.id,
        f"Changed {u.name if u else 'member'} role from {old_role} to {payload.role}.",
        current_user.id,
        current_user.name,
    )
    db.commit()
    db.refresh(target)
    return MemberOut(
        id=target.id,
        user_id=u.id,
        name=u.name,
        email=u.email,
        avatar_color=u.avatar_color,
        role=target.role,
        joined_at=target.joined_at,
    )


@app.get("/api/workspaces/{workspace_id}/invites", response_model=list[InviteOut])
def list_invites(workspace_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_membership(db, workspace_id, current_user.id)
    invs = (
        db.query(Invite)
        .filter(Invite.workspace_id == workspace_id)
        .order_by(Invite.created_at.desc())
        .all()
    )
    return [
        InviteOut(
            id=i.id,
            workspace_id=i.workspace_id,
            email=i.email,
            role=i.role,
            token=i.token,
            status=i.status,
            created_at=i.created_at,
        )
        for i in invs
    ]


@app.post("/api/workspaces/{workspace_id}/invites", response_model=InviteOut)
def create_invite(
    workspace_id: int,
    payload: InviteCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, my_mem = require_membership(db, workspace_id, current_user.id)
    require_admin_role(my_mem)
    if payload.role not in VALID_ROLES:
        raise HTTPException(status_code=400, detail=f"Invalid role. Choose from: {sorted(VALID_ROLES)}")

    email = payload.email.strip().lower()
    existing_user = db.query(User).filter(User.email == email).first()
    token = secrets.token_urlsafe(18)

    if existing_user:
        already_member = (
            db.query(Membership)
            .filter(Membership.workspace_id == workspace_id, Membership.user_id == existing_user.id)
            .first()
        )
        if not already_member:
            db.add(Membership(workspace_id=workspace_id, user_id=existing_user.id, role=payload.role))
        inv_status = "accepted"
    elif payload.name and payload.name.strip():
        # Optional quick-add flow for teams setting up immediately
        new_user = User(
            name=payload.name.strip(),
            email=email,
            password_hash=hash_password("demo1234"),
            avatar_color=AVATAR_COLORS[hash(email) % len(AVATAR_COLORS)],
        )
        db.add(new_user)
        db.flush()
        db.add(Membership(workspace_id=workspace_id, user_id=new_user.id, role=payload.role))
        inv_status = "accepted"
    else:
        inv_status = "pending"

    inv = Invite(
        workspace_id=workspace_id,
        email=email,
        role=payload.role,
        token=token,
        invited_by_id=current_user.id,
        status=inv_status,
    )
    db.add(inv)
    log_audit(
        db,
        workspace_id,
        "member.invited",
        "invite",
        None,
        f"Invited {email} as {payload.role} ({inv_status}).",
        current_user.id,
        current_user.name,
    )
    db.commit()
    db.refresh(inv)
    return InviteOut(
        id=inv.id,
        workspace_id=inv.workspace_id,
        email=inv.email,
        role=inv.role,
        token=inv.token,
        status=inv.status,
        created_at=inv.created_at,
    )


@app.post("/api/invites/accept", response_model=WorkspaceOut)
def accept_invite(
    payload: AcceptInviteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    inv = db.query(Invite).filter(Invite.token == payload.token.strip()).first()
    if not inv:
        raise HTTPException(status_code=404, detail="Invite token not found")
    ws = db.query(Workspace).filter(Workspace.id == inv.workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    mem = (
        db.query(Membership)
        .filter(Membership.workspace_id == ws.id, Membership.user_id == current_user.id)
        .first()
    )
    if not mem:
        mem = Membership(workspace_id=ws.id, user_id=current_user.id, role=inv.role)
        db.add(mem)
    inv.status = "accepted"
    log_audit(
        db,
        ws.id,
        "member.joined",
        "membership",
        None,
        f"{current_user.name} accepted invite and joined as {mem.role}.",
        current_user.id,
        current_user.name,
    )
    db.commit()
    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        key_prefix=ws.key_prefix,
        my_role=mem.role,
        member_count=db.query(Membership).filter(Membership.workspace_id == ws.id).count(),
        ticket_count=db.query(Ticket).filter(Ticket.workspace_id == ws.id).count(),
        open_findings_count=db.query(AgentFinding)
        .filter(AgentFinding.workspace_id == ws.id, AgentFinding.status == "open")
        .count(),
        created_at=ws.created_at,
    )


# --- Permissions ---
@app.get("/api/workspaces/{workspace_id}/permissions", response_model=PermissionScopeOut)
def get_permissions(workspace_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_membership(db, workspace_id, current_user.id)
    scope = ensure_permission_scope(db, workspace_id)
    return PermissionScopeOut(
        can_read_repos=scope.can_read_repos,
        can_read_ide_events=scope.can_read_ide_events,
        can_suggest_tickets=scope.can_suggest_tickets,
        can_auto_update_status=scope.can_auto_update_status,
        can_notify_lead=scope.can_notify_lead,
        updated_at=scope.updated_at,
    )


@app.patch("/api/workspaces/{workspace_id}/permissions", response_model=PermissionScopeOut)
def update_permissions(
    workspace_id: int,
    payload: PermissionScopeUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _, my_mem = require_membership(db, workspace_id, current_user.id)
    require_admin_role(my_mem)
    scope = ensure_permission_scope(db, workspace_id)
    changes = []
    for field in (
        "can_read_repos",
        "can_read_ide_events",
        "can_suggest_tickets",
        "can_auto_update_status",
        "can_notify_lead",
    ):
        val = getattr(payload, field)
        if val is not None:
            setattr(scope, field, val)
            changes.append(f"{field}={val}")
    scope.updated_by_id = current_user.id
    log_audit(
        db,
        workspace_id,
        "permissions.updated",
        "permission_scope",
        scope.id,
        f"Updated agent permissions: {', '.join(changes)}",
        current_user.id,
        current_user.name,
    )
    db.commit()
    db.refresh(scope)
    return PermissionScopeOut(
        can_read_repos=scope.can_read_repos,
        can_read_ide_events=scope.can_read_ide_events,
        can_suggest_tickets=scope.can_suggest_tickets,
        can_auto_update_status=scope.can_auto_update_status,
        can_notify_lead=scope.can_notify_lead,
        updated_at=scope.updated_at,
    )


# --- Integrations ---
@app.get("/api/workspaces/{workspace_id}/integrations", response_model=list[IntegrationOut])
def list_integrations(workspace_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_membership(db, workspace_id, current_user.id)
    integs = (
        db.query(Integration)
        .filter(Integration.workspace_id == workspace_id)
        .order_by(Integration.created_at.desc())
        .all()
    )
    return [
        IntegrationOut(
            id=i.id,
            workspace_id=i.workspace_id,
            kind=i.kind,
            name=i.name,
            target_url=i.target_url,
            branch=i.branch,
            webhook_secret=i.webhook_secret,
            status=i.status,
            last_synced_at=i.last_synced_at,
            event_count=db.query(IntegrationEvent).filter(IntegrationEvent.integration_id == i.id).count(),
            created_at=i.created_at,
        )
        for i in integs
    ]


@app.post("/api/workspaces/{workspace_id}/integrations", response_model=IntegrationOut)
def create_integration(
    workspace_id: int,
    payload: IntegrationCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    if payload.kind not in VALID_INTEGRATION_KINDS:
        raise HTTPException(status_code=400, detail=f"Invalid integration kind: {payload.kind}")
    integ = Integration(
        workspace_id=workspace_id,
        kind=payload.kind,
        name=payload.name.strip(),
        target_url=payload.target_url.strip(),
        branch=payload.branch.strip() or "main",
        webhook_secret=secrets.token_hex(16),
        connected_by_id=current_user.id,
        status="active",
    )
    db.add(integ)
    db.flush()
    log_audit(
        db,
        workspace_id,
        "integration.connected",
        "integration",
        integ.id,
        f"Connected {integ.kind}: {integ.name} (branch {integ.branch}).",
        current_user.id,
        current_user.name,
    )
    db.commit()
    db.refresh(integ)
    return IntegrationOut(
        id=integ.id,
        workspace_id=integ.workspace_id,
        kind=integ.kind,
        name=integ.name,
        target_url=integ.target_url,
        branch=integ.branch,
        webhook_secret=integ.webhook_secret,
        status=integ.status,
        last_synced_at=integ.last_synced_at,
        event_count=0,
        created_at=integ.created_at,
    )


@app.patch("/api/workspaces/{workspace_id}/integrations/{integration_id}/toggle", response_model=IntegrationOut)
def toggle_integration(
    workspace_id: int,
    integration_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    integ = (
        db.query(Integration)
        .filter(Integration.id == integration_id, Integration.workspace_id == workspace_id)
        .first()
    )
    if not integ:
        raise HTTPException(status_code=404, detail="Integration not found")
    integ.status = "paused" if integ.status == "active" else "active"
    log_audit(
        db,
        workspace_id,
        "integration.toggled",
        "integration",
        integ.id,
        f"Integration {integ.name} is now {integ.status}.",
        current_user.id,
        current_user.name,
    )
    db.commit()
    db.refresh(integ)
    return IntegrationOut(
        id=integ.id,
        workspace_id=integ.workspace_id,
        kind=integ.kind,
        name=integ.name,
        target_url=integ.target_url,
        branch=integ.branch,
        webhook_secret=integ.webhook_secret,
        status=integ.status,
        last_synced_at=integ.last_synced_at,
        event_count=db.query(IntegrationEvent).filter(IntegrationEvent.integration_id == integ.id).count(),
        created_at=integ.created_at,
    )


@app.post("/api/workspaces/{workspace_id}/integrations/{integration_id}/events", response_model=IntegrationEventOut)
async def ingest_integration_event(
    workspace_id: int,
    integration_id: int,
    payload: IntegrationEventCreate,
    auto_scan: bool = Query(default=True),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws, _ = require_membership(db, workspace_id, current_user.id)
    integ = (
        db.query(Integration)
        .filter(Integration.id == integration_id, Integration.workspace_id == workspace_id)
        .first()
    )
    if not integ:
        raise HTTPException(status_code=404, detail="Integration not found")
    if payload.event_type not in VALID_EVENT_TYPES:
        raise HTTPException(status_code=400, detail=f"Invalid event_type. Choose from: {sorted(VALID_EVENT_TYPES)}")
    ev = IntegrationEvent(
        workspace_id=workspace_id,
        integration_id=integ.id,
        event_type=payload.event_type,
        summary=payload.summary.strip(),
        details=payload.details.strip(),
        branch=payload.branch.strip() or integ.branch,
        author_name=payload.author_name.strip() or current_user.name,
        payload_json=payload.payload_json,
        processed=False,
    )
    integ.last_synced_at = utcnow()
    db.add(ev)
    log_audit(
        db,
        workspace_id,
        "integration.event_received",
        "integration_event",
        None,
        f"{integ.name} emitted {ev.event_type}: {ev.summary}",
        current_user.id,
        current_user.name,
    )
    db.commit()
    db.refresh(ev)

    await manager.broadcast(
        workspace_id,
        "integration.event",
        {
            "integration_id": integ.id,
            "integration_name": integ.name,
            "event_type": ev.event_type,
            "summary": ev.summary,
            "branch": ev.branch,
            "author_name": ev.author_name,
        },
    )

    if auto_scan:
        scope = ensure_permission_scope(db, workspace_id)
        can_read = (
            (ev.event_type in {"push", "pull_request", "ci_passed", "security_alert"} and scope.can_read_repos)
            or (ev.event_type in {"ide_todo", "test_failure"} and scope.can_read_ide_events)
        )
        if can_read and integ.status == "active":
            await manager.set_agent_status(
                workspace_id,
                "scanning",
                f"Tracking {ev.event_type} on {integ.name} ({ev.branch})...",
            )
            scanned, created, auto_updated, _reason = run_permission_scoped_scan(
                db, ws, actor_id=None, actor_name="Orbit Agent (Live)"
            )
            db.refresh(ev)
            prev_total = manager.get_agent_status(workspace_id).get("events_tracked", 0)
            await manager.set_agent_status(
                workspace_id,
                "tracking",
                f"Tracked {ev.event_type} on {ev.branch} → {len(created)} finding(s), {auto_updated} ticket(s) moved.",
                events_tracked=prev_total + scanned,
                last_scan_at=utcnow().isoformat(),
            )
            await manager.broadcast(
                workspace_id,
                "agent.scan_completed",
                {
                    "scanned_events": scanned,
                    "created_findings": len(created),
                    "auto_updated_tickets": auto_updated,
                    "trigger": "realtime_event",
                },
            )
        elif not can_read:
            await manager.set_agent_status(
                workspace_id,
                "permission_blocked",
                f"Event received on {integ.name} ({ev.event_type}), skipped because read permission is OFF.",
            )

    return IntegrationEventOut(
        id=ev.id,
        integration_id=ev.integration_id,
        integration_name=integ.name,
        event_type=ev.event_type,
        summary=ev.summary,
        details=ev.details,
        branch=ev.branch,
        author_name=ev.author_name,
        processed=ev.processed,
        created_at=ev.created_at,
    )


@app.get("/api/workspaces/{workspace_id}/events", response_model=list[IntegrationEventOut])
def list_events(workspace_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_membership(db, workspace_id, current_user.id)
    integ_map = {
        i.id: i.name for i in db.query(Integration).filter(Integration.workspace_id == workspace_id).all()
    }
    evs = (
        db.query(IntegrationEvent)
        .filter(IntegrationEvent.workspace_id == workspace_id)
        .order_by(IntegrationEvent.created_at.desc())
        .limit(50)
        .all()
    )
    return [
        IntegrationEventOut(
            id=e.id,
            integration_id=e.integration_id,
            integration_name=integ_map.get(e.integration_id, "Integration"),
            event_type=e.event_type,
            summary=e.summary,
            details=e.details,
            branch=e.branch,
            author_name=e.author_name,
            processed=e.processed,
            created_at=e.created_at,
        )
        for e in evs
    ]


# --- Tickets ---
@app.get("/api/workspaces/{workspace_id}/tickets", response_model=list[TicketOut])
def list_tickets(
    workspace_id: int,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    assignee_id: Optional[int] = Query(default=None),
    search: Optional[str] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    q = db.query(Ticket).filter(Ticket.workspace_id == workspace_id)
    if status_filter and status_filter in VALID_STATUSES:
        q = q.filter(Ticket.status == status_filter)
    if assignee_id:
        q = q.filter(Ticket.assignee_id == assignee_id)
    tickets = q.order_by(Ticket.position.asc(), Ticket.created_at.desc()).all()
    if search:
        s = search.lower().strip()
        tickets = [
            t for t in tickets if s in t.title.lower() or s in t.key.lower() or s in t.description.lower() or s in t.tags.lower()
        ]
    users_map = {u.id: u for u in db.query(User).all()}
    mem_role_map = {
        m.user_id: m.role for m in db.query(Membership).filter(Membership.workspace_id == workspace_id).all()
    }
    integ_map = {
        i.id: i for i in db.query(Integration).filter(Integration.workspace_id == workspace_id).all()
    }
    return [serialize_ticket(db, t, users_map, mem_role_map, integ_map) for t in tickets]


@app.post("/api/workspaces/{workspace_id}/tickets", response_model=TicketOut)
def create_ticket(
    workspace_id: int,
    payload: TicketCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws, _ = require_membership(db, workspace_id, current_user.id)
    if payload.status not in VALID_STATUSES:
        raise HTTPException(status_code=400, detail="Invalid ticket status")
    if payload.priority not in VALID_PRIORITIES:
        raise HTTPException(status_code=400, detail="Invalid ticket priority")
    if payload.ticket_type not in VALID_TICKET_TYPES:
        raise HTTPException(status_code=400, detail="Invalid ticket type")

    ws.ticket_counter += 1
    key = f"{ws.key_prefix}-{ws.ticket_counter}"
    pos = db.query(Ticket).filter(Ticket.workspace_id == workspace_id, Ticket.status == payload.status).count()

    t = Ticket(
        workspace_id=workspace_id,
        key=key,
        title=payload.title.strip(),
        description=payload.description.strip(),
        status=payload.status,
        priority=payload.priority,
        ticket_type=payload.ticket_type,
        creator_id=current_user.id,
        assignee_id=payload.assignee_id,
        linked_integration_id=payload.linked_integration_id,
        linked_branch=payload.linked_branch.strip(),
        agent_generated=False,
        tags=payload.tags.strip(),
        position=pos,
    )
    db.add(t)
    db.flush()
    log_audit(
        db,
        workspace_id,
        "ticket.created",
        "ticket",
        t.id,
        f"Manually raised ticket {t.key}: {t.title}",
        current_user.id,
        current_user.name,
    )
    db.commit()
    db.refresh(t)

    if payload.request_agent_suggestion:
        suggest_for_manual_ticket(db, workspace_id, t)

    users_map = {u.id: u for u in db.query(User).all()}
    mem_role_map = {
        m.user_id: m.role for m in db.query(Membership).filter(Membership.workspace_id == workspace_id).all()
    }
    integ_map = {
        i.id: i for i in db.query(Integration).filter(Integration.workspace_id == workspace_id).all()
    }
    return serialize_ticket(db, t, users_map, mem_role_map, integ_map)


@app.patch("/api/workspaces/{workspace_id}/tickets/{ticket_id}", response_model=TicketOut)
def update_ticket(
    workspace_id: int,
    ticket_id: int,
    payload: TicketUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    t = db.query(Ticket).filter(Ticket.id == ticket_id, Ticket.workspace_id == workspace_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")

    if payload.title is not None:
        t.title = payload.title.strip()
    if payload.description is not None:
        t.description = payload.description.strip()
    if payload.status is not None:
        if payload.status not in VALID_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid status")
        if t.status != payload.status:
            log_audit(
                db,
                workspace_id,
                "ticket.status_changed",
                "ticket",
                t.id,
                f"Moved {t.key} from {t.status} to {payload.status}.",
                current_user.id,
                current_user.name,
            )
        t.status = payload.status
    if payload.priority is not None and payload.priority in VALID_PRIORITIES:
        t.priority = payload.priority
    if payload.ticket_type is not None and payload.ticket_type in VALID_TICKET_TYPES:
        t.ticket_type = payload.ticket_type
    if "assignee_id" in payload.model_fields_set:
        t.assignee_id = payload.assignee_id
    if payload.linked_branch is not None:
        t.linked_branch = payload.linked_branch.strip()
    if payload.tags is not None:
        t.tags = payload.tags.strip()
    if payload.position is not None:
        t.position = payload.position

    db.commit()
    db.refresh(t)
    users_map = {u.id: u for u in db.query(User).all()}
    mem_role_map = {
        m.user_id: m.role for m in db.query(Membership).filter(Membership.workspace_id == workspace_id).all()
    }
    integ_map = {
        i.id: i for i in db.query(Integration).filter(Integration.workspace_id == workspace_id).all()
    }
    return serialize_ticket(db, t, users_map, mem_role_map, integ_map)


@app.delete("/api/workspaces/{workspace_id}/tickets/{ticket_id}")
def delete_ticket(
    workspace_id: int,
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    t = db.query(Ticket).filter(Ticket.id == ticket_id, Ticket.workspace_id == workspace_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    key = t.key
    db.delete(t)
    log_audit(db, workspace_id, "ticket.deleted", "ticket", ticket_id, f"Deleted ticket {key}.", current_user.id, current_user.name)
    db.commit()
    return {"deleted": True, "key": key}


@app.get("/api/workspaces/{workspace_id}/tickets/{ticket_id}/comments", response_model=list[CommentOut])
def list_comments(
    workspace_id: int,
    ticket_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    t = db.query(Ticket).filter(Ticket.id == ticket_id, Ticket.workspace_id == workspace_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    users_map = {u.id: u for u in db.query(User).all()}
    comments = (
        db.query(TicketComment)
        .filter(TicketComment.ticket_id == ticket_id)
        .order_by(TicketComment.created_at.asc())
        .all()
    )
    out = []
    for c in comments:
        u = users_map.get(c.author_id) if c.author_id else None
        out.append(
            CommentOut(
                id=c.id,
                ticket_id=c.ticket_id,
                author_id=c.author_id,
                author_name="Orbit Agent" if c.is_agent else (u.name if u else "Member"),
                author_color="#0F766E" if c.is_agent else (u.avatar_color if u else "#64748B"),
                body=c.body,
                is_agent=c.is_agent,
                created_at=c.created_at,
            )
        )
    return out


@app.post("/api/workspaces/{workspace_id}/tickets/{ticket_id}/comments", response_model=CommentOut)
def add_comment(
    workspace_id: int,
    ticket_id: int,
    payload: CommentCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    t = db.query(Ticket).filter(Ticket.id == ticket_id, Ticket.workspace_id == workspace_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Ticket not found")
    c = TicketComment(ticket_id=t.id, author_id=current_user.id, body=payload.body.strip(), is_agent=False)
    db.add(c)
    db.commit()
    db.refresh(c)
    return CommentOut(
        id=c.id,
        ticket_id=c.ticket_id,
        author_id=current_user.id,
        author_name=current_user.name,
        author_color=current_user.avatar_color,
        body=c.body,
        is_agent=False,
        created_at=c.created_at,
    )


# --- Agent Findings ---
@app.get("/api/workspaces/{workspace_id}/agent/findings", response_model=list[AgentFindingOut])
def list_findings(
    workspace_id: int,
    role: Optional[str] = Query(default=None),
    status_filter: Optional[str] = Query(default=None, alias="status"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    q = db.query(AgentFinding).filter(AgentFinding.workspace_id == workspace_id)
    if role and role != "all":
        q = q.filter(AgentFinding.target_role.in_([role, "all"]))
    if status_filter and status_filter != "all":
        q = q.filter(AgentFinding.status == status_filter)
    findings = q.order_by(AgentFinding.created_at.desc()).all()
    return [serialize_finding(db, f) for f in findings]


@app.post("/api/workspaces/{workspace_id}/agent/scan", response_model=AgentScanResponse)
def scan_workspace_agent(
    workspace_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws, _ = require_membership(db, workspace_id, current_user.id)
    scanned, created, auto_updated, reason = run_permission_scoped_scan(
        db, ws, actor_id=current_user.id, actor_name=current_user.name
    )
    return AgentScanResponse(
        scanned_events=scanned,
        created_findings=len(created),
        skipped_reason=reason,
        auto_updated_tickets=auto_updated,
        findings=[serialize_finding(db, f) for f in created],
    )


@app.post("/api/workspaces/{workspace_id}/agent/findings/{finding_id}/apply", response_model=AgentFindingOut)
def apply_finding(
    workspace_id: int,
    finding_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ws, _ = require_membership(db, workspace_id, current_user.id)
    f = (
        db.query(AgentFinding)
        .filter(AgentFinding.id == finding_id, AgentFinding.workspace_id == workspace_id)
        .first()
    )
    if not f:
        raise HTTPException(status_code=404, detail="Finding not found")

    if f.suggested_action == "create_ticket":
        ws.ticket_counter += 1
        key = f"{ws.key_prefix}-{ws.ticket_counter}"
        t_type = "bug" if f.category == "blocker" else "task"
        prio = "urgent" if f.category == "blocker" else "medium"
        t = Ticket(
            workspace_id=workspace_id,
            key=key,
            title=f.title,
            description=f.summary,
            status="todo",
            priority=prio,
            ticket_type=t_type,
            creator_id=current_user.id,
            assignee_id=f.target_user_id,
            agent_generated=True,
            agent_rationale=f.summary,
            tags="agent-finding",
            position=0,
        )
        db.add(t)
        db.flush()
        f.ticket_id = t.id
        log_audit(
            db,
            workspace_id,
            "agent.finding_created_ticket",
            "ticket",
            t.id,
            f"Applied finding to create {t.key}.",
            current_user.id,
            current_user.name,
        )
    elif f.suggested_action == "move_in_progress" and f.ticket_id:
        t = db.query(Ticket).filter(Ticket.id == f.ticket_id).first()
        if t:
            t.status = "in_progress"
            log_audit(
                db,
                workspace_id,
                "agent.finding_moved_ticket",
                "ticket",
                t.id,
                f"Applied finding to move {t.key} to in_progress.",
                current_user.id,
                current_user.name,
            )
    elif f.suggested_action == "move_completed" and f.ticket_id:
        t = db.query(Ticket).filter(Ticket.id == f.ticket_id).first()
        if t:
            t.status = "completed"
            log_audit(
                db,
                workspace_id,
                "agent.finding_moved_ticket",
                "ticket",
                t.id,
                f"Applied finding to move {t.key} to completed.",
                current_user.id,
                current_user.name,
            )
    else:
        log_audit(
            db,
            workspace_id,
            "agent.finding_acknowledged",
            "agent_finding",
            f.id,
            f"Acknowledged finding: {f.title}",
            current_user.id,
            current_user.name,
        )

    f.status = "applied"
    f.applied_at = utcnow()
    db.commit()
    db.refresh(f)
    return serialize_finding(db, f)


@app.post("/api/workspaces/{workspace_id}/agent/findings/{finding_id}/dismiss", response_model=AgentFindingOut)
def dismiss_finding(
    workspace_id: int,
    finding_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_membership(db, workspace_id, current_user.id)
    f = (
        db.query(AgentFinding)
        .filter(AgentFinding.id == finding_id, AgentFinding.workspace_id == workspace_id)
        .first()
    )
    if not f:
        raise HTTPException(status_code=404, detail="Finding not found")
    f.status = "dismissed"
    db.commit()
    db.refresh(f)
    return serialize_finding(db, f)


# --- Audit Log ---
@app.get("/api/workspaces/{workspace_id}/audit", response_model=list[AuditLogOut])
def list_audit(workspace_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_membership(db, workspace_id, current_user.id)
    rows = (
        db.query(AuditLog)
        .filter(AuditLog.workspace_id == workspace_id)
        .order_by(AuditLog.created_at.desc())
        .limit(60)
        .all()
    )
    return [
        AuditLogOut(
            id=r.id,
            actor_name=r.actor_name,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            details=r.details,
            created_at=r.created_at,
        )
        for r in rows
    ]


# --- Real-Time Presence & WebSocket Channel ---
@app.get("/api/workspaces/{workspace_id}/presence")
def get_presence(workspace_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_membership(db, workspace_id, current_user.id)
    online = manager.get_online_members(workspace_id)
    return {
        "online_members": online,
        "online_count": len(online),
        "agent": manager.get_agent_status(workspace_id),
    }


@app.websocket("/api/ws/{workspace_id}")
async def workspace_websocket(
    websocket: WebSocket,
    workspace_id: int,
    token: Optional[str] = Query(default=None),
):
    payload = decode_access_token(token or "")
    if not payload or "sub" not in payload:
        await websocket.close(code=4401)
        return

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == int(payload["sub"])).first()
        if not user:
            await websocket.close(code=4401)
            return
        mem = (
            db.query(Membership)
            .filter(Membership.workspace_id == workspace_id, Membership.user_id == user.id)
            .first()
        )
        if not mem:
            await websocket.close(code=4403)
            return
        user_info = {
            "user_id": user.id,
            "name": user.name,
            "email": user.email,
            "role": mem.role,
            "avatar_color": user.avatar_color,
        }
    finally:
        db.close()

    await manager.connect(workspace_id, websocket, user_info)
    try:
        while True:
            msg = await websocket.receive_json()
            msg_type = msg.get("type")
            if msg_type == "ping":
                await websocket.send_json({"event": "pong", "timestamp": utcnow().isoformat()})
            elif msg_type == "presence.view":
                await manager.update_view(
                    workspace_id,
                    websocket,
                    str(msg.get("view") or "board"),
                    msg.get("ticket_key"),
                )
    except WebSocketDisconnect:
        await manager.disconnect(workspace_id, websocket)
    except Exception:
        await manager.disconnect(workspace_id, websocket)


# --- Serve built React frontend in production / Cloud Run ---
STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
if STATIC_DIR.is_dir():
    assets_dir = STATIC_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str):
        candidate = STATIC_DIR / full_path
        if full_path and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(STATIC_DIR / "index.html"))

