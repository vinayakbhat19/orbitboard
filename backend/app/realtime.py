import asyncio
from datetime import datetime, timezone
from typing import Any
from fastapi import WebSocket


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConnectionManager:
    """Tracks live WebSocket connections, member presence, and agent status per workspace."""

    def __init__(self) -> None:
        # workspace_id -> list of connection records: {ws, user_id, name, email, role, avatar_color, view, connected_at}
        self._rooms: dict[int, list[dict[str, Any]]] = {}
        self._agent_status: dict[int, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def connect(
        self,
        workspace_id: int,
        websocket: WebSocket,
        user_info: dict[str, Any],
    ) -> None:
        await websocket.accept()
        rec = {
            "ws": websocket,
            "user_id": user_info["user_id"],
            "name": user_info["name"],
            "email": user_info["email"],
            "role": user_info["role"],
            "avatar_color": user_info["avatar_color"],
            "view": "board",
            "ticket_key": None,
            "connected_at": _now_iso(),
        }
        async with self._lock:
            self._rooms.setdefault(workspace_id, []).append(rec)
        await self.broadcast_presence(workspace_id)

    async def disconnect(self, workspace_id: int, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._rooms.get(workspace_id, [])
            self._rooms[workspace_id] = [c for c in conns if c["ws"] is not websocket]
            if not self._rooms[workspace_id]:
                self._rooms.pop(workspace_id, None)
        await self.broadcast_presence(workspace_id)

    async def update_view(
        self,
        workspace_id: int,
        websocket: WebSocket,
        view: str,
        ticket_key: str | None = None,
    ) -> None:
        async with self._lock:
            for c in self._rooms.get(workspace_id, []):
                if c["ws"] is websocket:
                    c["view"] = (view or "board")[:40]
                    c["ticket_key"] = ticket_key[:24] if ticket_key else None
                    break
        await self.broadcast_presence(workspace_id)

    def get_online_members(self, workspace_id: int) -> list[dict[str, Any]]:
        seen: dict[int, dict[str, Any]] = {}
        for c in self._rooms.get(workspace_id, []):
            uid = c["user_id"]
            seen[uid] = {
                "user_id": uid,
                "name": c["name"],
                "email": c["email"],
                "role": c["role"],
                "avatar_color": c["avatar_color"],
                "view": c["view"],
                "ticket_key": c["ticket_key"],
                "connected_at": c["connected_at"],
            }
        return list(seen.values())

    def get_agent_status(self, workspace_id: int) -> dict[str, Any]:
        return self._agent_status.get(
            workspace_id,
            {
                "state": "idle",
                "message": "Agent connected & listening for permitted repo/IDE events.",
                "last_scan_at": None,
                "events_tracked": 0,
            },
        )

    async def set_agent_status(
        self,
        workspace_id: int,
        state: str,
        message: str,
        events_tracked: int | None = None,
        last_scan_at: str | None = None,
    ) -> None:
        current = self.get_agent_status(workspace_id)
        updated = {
            "state": state,
            "message": message,
            "last_scan_at": last_scan_at if last_scan_at is not None else current.get("last_scan_at"),
            "events_tracked": events_tracked if events_tracked is not None else current.get("events_tracked", 0),
        }
        self._agent_status[workspace_id] = updated
        await self.broadcast(workspace_id, "agent.status", updated)

    async def broadcast_presence(self, workspace_id: int) -> None:
        await self.broadcast(
            workspace_id,
            "presence.update",
            {
                "online_members": self.get_online_members(workspace_id),
                "online_count": len(self.get_online_members(workspace_id)),
                "agent": self.get_agent_status(workspace_id),
            },
        )

    async def broadcast(self, workspace_id: int, event: str, data: dict[str, Any] | None = None) -> None:
        payload = {
            "event": event,
            "workspace_id": workspace_id,
            "timestamp": _now_iso(),
            "data": data or {},
        }
        conns = list(self._rooms.get(workspace_id, []))
        dead: list[WebSocket] = []
        for c in conns:
            ws: WebSocket = c["ws"]
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                self._rooms[workspace_id] = [c for c in self._rooms.get(workspace_id, []) if c["ws"] not in dead]


manager = ConnectionManager()
