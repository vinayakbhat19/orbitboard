import os
import tempfile
import pytest
from fastapi.testclient import TestClient

# Use a fresh temporary SQLite DB for tests
tmp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
tmp_db.close()
os.environ["DATABASE_URL"] = f"sqlite:///{tmp_db.name}"

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c
    if os.path.exists(tmp_db.name):
        os.unlink(tmp_db.name)


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_demo_seed_login_and_workspace_flow(client):
    r = client.post("/api/auth/login", json={"email": "lead@orbitboard.dev", "password": "demo1234"})
    assert r.status_code == 200
    token = r.json()["token"]

    ws_res = client.get("/api/workspaces", headers=auth_headers(token))
    assert ws_res.status_code == 200
    workspaces = ws_res.json()
    assert len(workspaces) >= 1
    assert workspaces[0]["name"] == "NovaPay Startup"
    assert workspaces[0]["my_role"] == "lead"


def test_full_startup_lifecycle(client):
    # 1. Lead registers & creates workspace
    reg = client.post(
        "/api/auth/register",
        json={"name": "Lead User", "email": "newlead@startup.io", "password": "password123"},
    )
    assert reg.status_code == 200
    lead_token = reg.json()["token"]

    ws_r = client.post(
        "/api/workspaces",
        json={"name": "Acme AI", "description": "Startup workspace", "key_prefix": "AC"},
        headers=auth_headers(lead_token),
    )
    assert ws_r.status_code == 200
    ws_id = ws_r.json()["id"]
    assert ws_r.json()["my_role"] == "lead"

    # 2. Invite founder & IT admin
    inv = client.post(
        f"/api/workspaces/{ws_id}/invites",
        json={"email": "founder@startup.io", "role": "founder", "name": "Founder Jane"},
        headers=auth_headers(lead_token),
    )
    assert inv.status_code == 200
    assert inv.json()["role"] == "founder"

    members = client.get(f"/api/workspaces/{ws_id}/members", headers=auth_headers(lead_token)).json()
    assert len(members) == 2

    # 3. Raise manual ticket & verify agent comment suggestion
    t_r = client.post(
        f"/api/workspaces/{ws_id}/tickets",
        json={
            "title": "Fix auth secret rotation error",
            "description": "Production deploy fails when rotating secret.",
            "priority": "urgent",
            "ticket_type": "bug",
            "request_agent_suggestion": True,
        },
        headers=auth_headers(lead_token),
    )
    assert t_r.status_code == 200
    ticket = t_r.json()
    assert ticket["key"] == "AC-1"
    assert ticket["comment_count"] == 1  # agent suggestion comment

    # 4. Connect GitHub repo & emit CI passed event
    int_r = client.post(
        f"/api/workspaces/{ws_id}/integrations",
        json={"kind": "github_repo", "name": "acme/backend", "target_url": "https://github.com/acme/backend", "branch": "main"},
        headers=auth_headers(lead_token),
    )
    assert int_r.status_code == 200
    integ_id = int_r.json()["id"]

    ev_r = client.post(
        f"/api/workspaces/{ws_id}/integrations/{integ_id}/events?auto_scan=false",
        json={
            "event_type": "ci_passed",
            "summary": "All tests passed for AC-1",
            "branch": "fix/ac-1-auth",
            "author_name": "dev",
        },
        headers=auth_headers(lead_token),
    )
    assert ev_r.status_code == 200

    # 5. Disable read permissions and verify agent refuses to scan
    client.patch(
        f"/api/workspaces/{ws_id}/permissions",
        json={"can_read_repos": False, "can_read_ide_events": False},
        headers=auth_headers(lead_token),
    )
    blocked = client.post(f"/api/workspaces/{ws_id}/agent/scan", headers=auth_headers(lead_token)).json()
    assert blocked["scanned_events"] == 0
    assert blocked["skipped_reason"] is not None

    # 6. Re-enable permissions, scan, and apply finding to move AC-1 to completed
    client.patch(
        f"/api/workspaces/{ws_id}/permissions",
        json={"can_read_repos": True, "can_read_ide_events": True},
        headers=auth_headers(lead_token),
    )
    scan = client.post(f"/api/workspaces/{ws_id}/agent/scan", headers=auth_headers(lead_token)).json()
    assert scan["scanned_events"] == 1
    assert scan["created_findings"] >= 1
    move_finding = next(f for f in scan["findings"] if f["suggested_action"] == "move_completed")

    app_r = client.post(
        f"/api/workspaces/{ws_id}/agent/findings/{move_finding['id']}/apply",
        headers=auth_headers(lead_token),
    )
    assert app_r.status_code == 200
    assert app_r.json()["status"] == "applied"

    tickets = client.get(f"/api/workspaces/{ws_id}/tickets", headers=auth_headers(lead_token)).json()
    ac1 = next(t for t in tickets if t["key"] == "AC-1")
    assert ac1["status"] == "completed"


def test_websocket_realtime_presence_and_live_agent(client):
    r = client.post("/api/auth/login", json={"email": "lead@orbitboard.dev", "password": "demo1234"})
    assert r.status_code == 200
    token = r.json()["token"]
    ws_id = client.get("/api/workspaces", headers=auth_headers(token)).json()[0]["id"]

    with client.websocket_connect(f"/api/ws/{ws_id}?token={token}") as ws:
        msg = ws.receive_json()
        assert msg["event"] == "presence.update"
        assert msg["data"]["online_count"] >= 1
        assert msg["data"]["online_members"][0]["role"] == "lead"

        ws.send_json({"type": "presence.view", "view": "agent", "ticket_key": "NP-2"})
        updated = ws.receive_json()
        assert updated["event"] == "presence.update"
        assert updated["data"]["online_members"][0]["view"] == "agent"
        assert updated["data"]["online_members"][0]["ticket_key"] == "NP-2"

        ws.send_json({"type": "ping"})
        pong = ws.receive_json()
        assert pong["event"] == "pong"

