from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field


VALID_ROLES = {"lead", "founder", "it_admin", "developer", "member"}
VALID_STATUSES = {"todo", "in_progress", "completed"}
VALID_PRIORITIES = {"low", "medium", "high", "urgent"}
VALID_TICKET_TYPES = {"feature", "bug", "ops", "task"}
VALID_INTEGRATION_KINDS = {"github_repo", "vscode_ide", "cursor_ide", "codespace", "git_webhook"}
VALID_EVENT_TYPES = {"push", "pull_request", "ide_todo", "test_failure", "ci_passed", "security_alert"}


# --- Auth ---
class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=4, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    avatar_color: str
    created_at: datetime

    class Config:
        from_attributes = True


class AuthResponse(BaseModel):
    token: str
    user: UserOut


# --- Workspace & RBAC ---
class WorkspaceCreate(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str = ""
    key_prefix: str = Field(default="OB", min_length=1, max_length=8)


class WorkspaceOut(BaseModel):
    id: int
    name: str
    slug: str
    description: str
    key_prefix: str
    my_role: str
    member_count: int
    ticket_count: int
    open_findings_count: int
    created_at: datetime


class InviteCreate(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    role: str = "developer"
    name: Optional[str] = None  # optional direct name to auto-provision demo teammate


class InviteOut(BaseModel):
    id: int
    workspace_id: int
    email: str
    role: str
    token: str
    status: str
    created_at: datetime


class MemberOut(BaseModel):
    id: int
    user_id: int
    name: str
    email: str
    avatar_color: str
    role: str
    joined_at: datetime


class MemberRoleUpdate(BaseModel):
    role: str


class AcceptInviteRequest(BaseModel):
    token: str


# --- Permissions ---
class PermissionScopeOut(BaseModel):
    can_read_repos: bool
    can_read_ide_events: bool
    can_suggest_tickets: bool
    can_auto_update_status: bool
    can_notify_lead: bool
    updated_at: datetime


class PermissionScopeUpdate(BaseModel):
    can_read_repos: Optional[bool] = None
    can_read_ide_events: Optional[bool] = None
    can_suggest_tickets: Optional[bool] = None
    can_auto_update_status: Optional[bool] = None
    can_notify_lead: Optional[bool] = None


# --- Integrations ---
class IntegrationCreate(BaseModel):
    kind: str = "github_repo"
    name: str = Field(..., min_length=2, max_length=140)
    target_url: str = ""
    branch: str = "main"


class IntegrationOut(BaseModel):
    id: int
    workspace_id: int
    kind: str
    name: str
    target_url: str
    branch: str
    webhook_secret: str
    status: str
    last_synced_at: Optional[datetime]
    event_count: int
    created_at: datetime


class IntegrationEventCreate(BaseModel):
    event_type: str = "push"
    summary: str = Field(..., min_length=2, max_length=300)
    details: str = ""
    branch: str = "main"
    author_name: str = "developer"
    payload_json: str = "{}"


class IntegrationEventOut(BaseModel):
    id: int
    integration_id: int
    integration_name: str
    event_type: str
    summary: str
    details: str
    branch: str
    author_name: str
    processed: bool
    created_at: datetime


# --- Tickets ---
class TicketCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=220)
    description: str = ""
    status: str = "todo"
    priority: str = "medium"
    ticket_type: str = "task"
    assignee_id: Optional[int] = None
    linked_integration_id: Optional[int] = None
    linked_branch: str = ""
    tags: str = ""
    request_agent_suggestion: bool = True


class TicketUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    ticket_type: Optional[str] = None
    assignee_id: Optional[int] = None
    linked_branch: Optional[str] = None
    tags: Optional[str] = None
    position: Optional[int] = None


class CommentCreate(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)


class CommentOut(BaseModel):
    id: int
    ticket_id: int
    author_id: Optional[int]
    author_name: str
    author_color: str
    body: str
    is_agent: bool
    created_at: datetime


class TicketOut(BaseModel):
    id: int
    workspace_id: int
    key: str
    title: str
    description: str
    status: str
    priority: str
    ticket_type: str
    creator_id: int
    creator_name: str
    assignee_id: Optional[int]
    assignee_name: Optional[str]
    assignee_color: Optional[str]
    assignee_role: Optional[str]
    linked_integration_id: Optional[int]
    linked_integration_name: Optional[str]
    linked_branch: str
    agent_generated: bool
    agent_rationale: str
    tags: str
    position: int
    comment_count: int
    created_at: datetime
    updated_at: datetime


# --- Agent Findings ---
class AgentFindingOut(BaseModel):
    id: int
    workspace_id: int
    ticket_id: Optional[int]
    ticket_key: Optional[str]
    event_id: Optional[int]
    category: str
    target_role: str
    target_user_id: Optional[int]
    title: str
    summary: str
    suggested_action: str
    confidence: float
    status: str
    applied_at: Optional[datetime]
    created_at: datetime


class AgentScanResponse(BaseModel):
    scanned_events: int
    created_findings: int
    skipped_reason: Optional[str] = None
    auto_updated_tickets: int = 0
    findings: list[AgentFindingOut]


class AuditLogOut(BaseModel):
    id: int
    actor_name: str
    action: str
    entity_type: str
    entity_id: Optional[int]
    details: str
    created_at: datetime
