from datetime import datetime, timezone
from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    avatar_color = Column(String(20), nullable=False, default="#0F766E")
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    memberships = relationship("Membership", back_populates="user", cascade="all, delete-orphan")


class Workspace(Base):
    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    slug = Column(String(120), unique=True, index=True, nullable=False)
    description = Column(Text, default="", nullable=False)
    key_prefix = Column(String(10), nullable=False, default="OB")
    ticket_counter = Column(Integer, nullable=False, default=0)
    created_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    memberships = relationship("Membership", back_populates="workspace", cascade="all, delete-orphan")
    invites = relationship("Invite", back_populates="workspace", cascade="all, delete-orphan")
    integrations = relationship("Integration", back_populates="workspace", cascade="all, delete-orphan")
    tickets = relationship("Ticket", back_populates="workspace", cascade="all, delete-orphan")
    findings = relationship("AgentFinding", back_populates="workspace", cascade="all, delete-orphan")
    permission_scope = relationship("PermissionScope", back_populates="workspace", uselist=False, cascade="all, delete-orphan")


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_user"),)

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(32), nullable=False, default="developer")  # lead, founder, it_admin, developer, member
    joined_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    workspace = relationship("Workspace", back_populates="memberships")
    user = relationship("User", back_populates="memberships")


class Invite(Base):
    __tablename__ = "invites"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    email = Column(String(255), nullable=False, index=True)
    role = Column(String(32), nullable=False, default="developer")
    token = Column(String(64), unique=True, index=True, nullable=False)
    invited_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String(20), nullable=False, default="pending")  # pending, accepted
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    workspace = relationship("Workspace", back_populates="invites")


class PermissionScope(Base):
    __tablename__ = "permission_scopes"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), unique=True, nullable=False)
    can_read_repos = Column(Boolean, default=True, nullable=False)
    can_read_ide_events = Column(Boolean, default=True, nullable=False)
    can_suggest_tickets = Column(Boolean, default=True, nullable=False)
    can_auto_update_status = Column(Boolean, default=False, nullable=False)
    can_notify_lead = Column(Boolean, default=True, nullable=False)
    updated_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    workspace = relationship("Workspace", back_populates="permission_scope")


class Integration(Base):
    __tablename__ = "integrations"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    kind = Column(String(32), nullable=False)  # github_repo, vscode_ide, cursor_ide, codespace, git_webhook
    name = Column(String(140), nullable=False)
    target_url = Column(String(500), nullable=False, default="")
    branch = Column(String(120), nullable=False, default="main")
    webhook_secret = Column(String(64), nullable=False)
    connected_by_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(String(20), nullable=False, default="active")  # active, paused
    last_synced_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    workspace = relationship("Workspace", back_populates="integrations")
    events = relationship("IntegrationEvent", back_populates="integration", cascade="all, delete-orphan")


class IntegrationEvent(Base):
    __tablename__ = "integration_events"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    integration_id = Column(Integer, ForeignKey("integrations.id", ondelete="CASCADE"), nullable=False, index=True)
    event_type = Column(String(40), nullable=False)  # push, pull_request, ide_todo, test_failure, ci_passed, security_alert
    summary = Column(String(300), nullable=False)
    details = Column(Text, default="", nullable=False)
    branch = Column(String(120), default="main", nullable=False)
    author_name = Column(String(120), default="system", nullable=False)
    payload_json = Column(Text, default="{}", nullable=False)
    processed = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    integration = relationship("Integration", back_populates="events")


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(24), nullable=False, index=True)
    title = Column(String(220), nullable=False)
    description = Column(Text, default="", nullable=False)
    status = Column(String(24), nullable=False, default="todo")  # todo, in_progress, completed
    priority = Column(String(16), nullable=False, default="medium")  # low, medium, high, urgent
    ticket_type = Column(String(24), nullable=False, default="task")  # feature, bug, ops, task
    creator_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    assignee_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    linked_integration_id = Column(Integer, ForeignKey("integrations.id", ondelete="SET NULL"), nullable=True)
    linked_branch = Column(String(120), default="", nullable=False)
    agent_generated = Column(Boolean, default=False, nullable=False)
    agent_rationale = Column(Text, default="", nullable=False)
    tags = Column(String(255), default="", nullable=False)  # comma-separated
    position = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    workspace = relationship("Workspace", back_populates="tickets")
    comments = relationship("TicketComment", back_populates="ticket", cascade="all, delete-orphan")


class TicketComment(Base):
    __tablename__ = "ticket_comments"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    body = Column(Text, nullable=False)
    is_agent = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    ticket = relationship("Ticket", back_populates="comments")


class AgentFinding(Base):
    __tablename__ = "agent_findings"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id", ondelete="SET NULL"), nullable=True)
    event_id = Column(Integer, ForeignKey("integration_events.id", ondelete="SET NULL"), nullable=True)
    category = Column(String(24), nullable=False)  # todo, in_progress, completed, blocker, suggestion
    target_role = Column(String(24), nullable=False, default="all")  # all, lead, founder, it_admin, developer
    target_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    title = Column(String(240), nullable=False)
    summary = Column(Text, nullable=False)
    suggested_action = Column(String(40), nullable=False, default="create_ticket")  # create_ticket, move_in_progress, move_completed, notify_only
    confidence = Column(Float, nullable=False, default=0.85)
    status = Column(String(20), nullable=False, default="open")  # open, applied, dismissed
    applied_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    workspace = relationship("Workspace", back_populates="findings")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor_name = Column(String(120), nullable=False, default="Orbit Agent")
    action = Column(String(80), nullable=False)
    entity_type = Column(String(40), nullable=False)
    entity_id = Column(Integer, nullable=True)
    details = Column(Text, default="", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
