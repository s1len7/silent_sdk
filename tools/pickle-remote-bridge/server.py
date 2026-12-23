#!/usr/bin/env python3
"""Minimal, fail-closed allowlisted remote command bridge.

Designed to bind on 127.0.0.1 behind an HTTPS (443) reverse proxy or tunnel.
Only explicitly configured actions in config.json can run (no shell=True, no arbitrary commands).
"""

from __future__ import annotations

import hmac
import json
import os
import subprocess
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


def load_config(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data.get("actions"), dict):
        raise ValueError("config.actions must be an object")
    for name, spec in data["actions"].items():
        if not isinstance(spec, dict) or not isinstance(spec.get("cmd"), list) or not spec["cmd"]:
            raise ValueError(f"action '{name}' must define a non-empty cmd array")
        if not all(isinstance(part, str) for part in spec["cmd"]):
            raise ValueError(f"action '{name}' cmd entries must be strings")
    return data


def _truncate(text: str, limit: int) -> str:
    raw = text.encode("utf-8", errors="replace")
    if len(raw) <= limit:
        return text
    return raw[:limit].decode("utf-8", errors="ignore") + "\n...[truncated]"


def append_audit(log_path: Path | None, entry: dict[str, Any]) -> None:
    if not log_path:
        return
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def make_handler(config: dict[str, Any], token: str, audit_path: Path | None):
    actions: dict[str, dict[str, Any]] = config["actions"]
    timeout_sec = int(config.get("timeout_sec", 30))
    max_output_bytes = int(config.get("max_output_bytes", 16384))

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, code: int, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _check_auth(self) -> bool:
            header = self.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return False
            supplied = header[7:].strip()
            return bool(supplied) and hmac.compare_digest(supplied, token)

        def _client_ip(self) -> str:
            forwarded = self.headers.get("X-Forwarded-For", "").strip()
            if forwarded:
                return forwarded.split(",", 1)[0].strip()
            return self.client_address[0] if self.client_address else ""

        def do_GET(self) -> None:  # noqa: N802
            route = urlsplit(self.path).path
            if route == "/health":
                self._send_json(
                    200,
                    {"ok": True, "actions": sorted(actions.keys())},
                )
                return
            self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            route = urlsplit(self.path).path
            if route != "/run":
                self._send_json(404, {"ok": False, "error": "not_found"})
                return
            if not self._check_auth():
                append_audit(
                    audit_path,
                    {
                        "ts": time.time(),
                        "event": "auth_denied",
                        "path": route,
                        "client_ip": self._client_ip(),
                    },
                )
                self._send_json(401, {"ok": False, "error": "unauthorized"})
                return

            length = int(self.headers.get("Content-Length", "0") or 0)
            if length <= 0 or length > 65536:
                self._send_json(400, {"ok": False, "error": "invalid_content_length"})
                return

            try:
                req = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"ok": False, "error": "invalid_json"})
                return

            action_name = req.get("action")
            if not isinstance(action_name, str) or action_name not in actions:
                append_audit(
                    audit_path,
                    {
                        "ts": time.time(),
                        "event": "action_denied",
                        "action": action_name,
                        "client_ip": self._client_ip(),
                    },
                )
                self._send_json(403, {"ok": False, "error": "action_not_allowed"})
                return

            spec = actions[action_name]
            cmd = list(spec["cmd"])
            cwd = spec.get("cwd") or None
            start = time.monotonic()

            try:
                run_kwargs: dict[str, Any] = {}
                if os.name == "nt":
                    run_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                proc = subprocess.run(  # noqa: S603
                    cmd,
                    cwd=cwd,
                    shell=False,
                    capture_output=True,
                    text=True,
                    timeout=int(spec.get("timeout_sec", timeout_sec)),
                    check=False,
                    **run_kwargs,
                )
                elapsed_ms = int((time.monotonic() - start) * 1000)
                result = {
                    "ok": proc.returncode == 0,
                    "action": action_name,
                    "exit_code": proc.returncode,
                    "elapsed_ms": elapsed_ms,
                    "stdout": _truncate(proc.stdout or "", max_output_bytes),
                    "stderr": _truncate(proc.stderr or "", max_output_bytes),
                }
                append_audit(
                    audit_path,
                    {
                        "ts": time.time(),
                        "event": "run",
                        "action": action_name,
                        "exit_code": proc.returncode,
                        "elapsed_ms": elapsed_ms,
                        "client_ip": self._client_ip(),
                    },
                )
                self._send_json(200, result)
            except subprocess.TimeoutExpired:
                elapsed_ms = int((time.monotonic() - start) * 1000)
                append_audit(
                    audit_path,
                    {
                        "ts": time.time(),
                        "event": "timeout",
                        "action": action_name,
                        "elapsed_ms": elapsed_ms,
                    },
                )
                self._send_json(
                    504,
                    {"ok": False, "action": action_name, "error": "timeout", "elapsed_ms": elapsed_ms},
                )

    return Handler


def main() -> int:
    cfg_path = Path(os.environ.get("REMOTE_BRIDGE_CONFIG", "config.json"))
    if not cfg_path.exists():
        print(f"ERROR: config file not found: {cfg_path}", file=sys.stderr)
        return 1
    config = load_config(cfg_path)
    token_env = config.get("token_env", "REMOTE_BRIDGE_TOKEN")
    token = os.environ.get(token_env, "").strip()
    if not token:
        print(f"ERROR: {token_env} is not set (fail closed).", file=sys.stderr)
        return 1

    host = str(config.get("host", "127.0.0.1"))
    port = int(config.get("port", 8790))
    audit_file = config.get("audit_log")
    audit_path = Path(audit_file) if audit_file else None
    class ExclusiveHTTPServer(ThreadingHTTPServer):
        # Prevent multiple server.py instances from binding the same port on Windows.
        allow_reuse_address = False

    server = ExclusiveHTTPServer((host, port), make_handler(config, token, audit_path))
    print(f"pickle-remote-bridge listening on http://{host}:{port} (actions={len(config['actions'])})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
