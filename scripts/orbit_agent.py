#!/usr/bin/env python3
"""
OrbitBoard Real-Time Code & IDE Watcher Agent (zero external dependencies).

Run inside any local git repository, VS Code terminal, Cursor, or Codespace:
    python3 scripts/orbit_agent.py \
        --server http://localhost:8000 \
        --workspace-id 1 \
        --integration-id 1 \
        --token <YOUR_JWT_TOKEN> \
        --repo .

What it tracks in real time (and streams to OrbitBoard):
  1. Branch switches
  2. New git commits (push events)
  3. New TODO / FIXME comments in source files (ide_todo events)
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

TODO_PATTERN = re.compile(r"(TODO|FIXME)(?:\(([^)]+)\))?:\s*(.+)")
IGNORE_DIRS = {".git", "node_modules", ".venv", "venv", "dist", "build", "__pycache__", "vendor"}
TEXT_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".go", ".rs", ".java", ".md", ".css", ".html"}


def run_git(repo: Path, *args: str) -> str:
    try:
        out = subprocess.check_output(["git", *args], cwd=str(repo), stderr=subprocess.DEVNULL)
        return out.decode("utf-8", errors="ignore").strip()
    except Exception:
        return ""


def scan_todos(repo: Path, max_files: int = 200) -> set[tuple[str, int, str]]:
    found: set[tuple[str, int, str]] = set()
    checked = 0
    for root, dirs, files in os.walk(repo):
        dirs[:] = [d for d in dirs if d not in IGNORE_DIRS]
        for name in files:
            if checked >= max_files:
                return found
            p = Path(root) / name
            if p.suffix.lower() not in TEXT_EXTS:
                continue
            checked += 1
            try:
                rel = str(p.relative_to(repo))
                for idx, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), start=1):
                    m = TODO_PATTERN.search(line)
                    if m:
                        found.add((rel, idx, m.group(0).strip()[:160]))
            except Exception:
                continue
    return found


def emit_event(server: str, ws_id: int, integ_id: int, token: str, payload: dict) -> bool:
    url = f"{server.rstrip('/')}/api/workspaces/{ws_id}/integrations/{integ_id}/events?auto_scan=true"
    body = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status < 300
    except urllib.error.HTTPError as e:
        print(f"[orbit-agent] HTTP {e.code}: {e.read().decode('utf-8', errors='ignore')[:200]}", file=sys.stderr)
    except Exception as e:
        print(f"[orbit-agent] Failed to send event: {e}", file=sys.stderr)
    return False


def main() -> None:
    parser = argparse.ArgumentParser(description="OrbitBoard real-time repo/IDE agent watcher")
    parser.add_argument("--server", default="http://localhost:8000", help="OrbitBoard server URL")
    parser.add_argument("--workspace-id", type=int, required=True, help="Workspace ID")
    parser.add_argument("--integration-id", type=int, required=True, help="Integration ID")
    parser.add_argument("--token", required=True, help="User JWT token from OrbitBoard")
    parser.add_argument("--repo", default=".", help="Path to local git repository")
    parser.add_argument("--interval", type=int, default=5, help="Poll interval in seconds")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    last_branch = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD") or "main"
    last_commit = run_git(repo, "rev-parse", "HEAD")
    seen_todos = scan_todos(repo)

    print(f"[orbit-agent] Connected! Watching {repo} (branch: {last_branch}) every {args.interval}s -> {args.server}")

    while True:
        try:
            branch = run_git(repo, "rev-parse", "--abbrev-ref", "HEAD") or last_branch
            if branch != last_branch:
                emit_event(
                    args.server,
                    args.workspace_id,
                    args.integration_id,
                    args.token,
                    {
                        "event_type": "push",
                        "summary": f"Switched branch from {last_branch} to {branch}",
                        "branch": branch,
                        "author_name": run_git(repo, "config", "user.name") or "local-dev",
                    },
                )
                print(f"[orbit-agent] Branch switch reported: {branch}")
                last_branch = branch

            commit = run_git(repo, "rev-parse", "HEAD")
            if commit and commit != last_commit:
                msg = run_git(repo, "log", "-1", "--pretty=%s") or "New commit"
                author = run_git(repo, "log", "-1", "--pretty=%an") or "local-dev"
                emit_event(
                    args.server,
                    args.workspace_id,
                    args.integration_id,
                    args.token,
                    {
                        "event_type": "push",
                        "summary": f"Commit {commit[:7]}: {msg}",
                        "details": f"Detected by OrbitBoard local agent in {repo.name}",
                        "branch": branch,
                        "author_name": author,
                    },
                )
                print(f"[orbit-agent] Commit reported: {commit[:7]} {msg}")
                last_commit = commit

            current_todos = scan_todos(repo)
            new_todos = current_todos - seen_todos
            for rel, line_no, text in sorted(new_todos)[:5]:
                emit_event(
                    args.server,
                    args.workspace_id,
                    args.integration_id,
                    args.token,
                    {
                        "event_type": "ide_todo",
                        "summary": f"{text} ({rel}:{line_no})",
                        "details": f"New code annotation detected in {rel} at line {line_no}.",
                        "branch": branch,
                        "author_name": run_git(repo, "config", "user.name") or "local-dev",
                    },
                )
                print(f"[orbit-agent] TODO reported: {rel}:{line_no}")
            seen_todos = current_todos

            time.sleep(args.interval)
        except KeyboardInterrupt:
            print("\n[orbit-agent] Stopped.")
            break


if __name__ == "__main__":
    main()
