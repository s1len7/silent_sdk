#!/usr/bin/env python3
"""Minimal, fail-closed allowlisted remote command bridge.

Designed to bind on 127.0.0.1 behind an HTTPS (443) reverse proxy or tunnel.
Only explicitly configured actions in config.json can run (no shell=True, no arbitrary commands).
"""

from __future__ import annotations

import hmac
import json
import locale
import os
import subprocess
import threading
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "silent-log"))
import silent_log  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import health_contract  # noqa: E402

silent_log.configure(module="remote-mcp", file="")

SERVICE_NAME = "remote-mcp"
SERVICE_VERSION = "1.0.0"
STARTED_AT = time.monotonic()

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chat_session  # noqa: E402
import hermes_session  # noqa: E402
import mcp_caption  # noqa: E402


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


def _decode_subprocess_output(raw: bytes | None) -> str:
    """Decode child process output.

    muse-cli·Python 도구는 UTF-8로 출력한다. Windows PowerShell 5.1처럼 파이프에
    콘솔 코드페이지(cp949)로 출력하는 명령도 있으므로, UTF-8이 아니면 시스템
    기본 인코딩으로 대체 디코딩한다.
    """
    if not raw:
        return ""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        fallback = locale.getpreferredencoding(False) or "utf-8"
        return raw.decode(fallback, errors="replace")


def _truncate(text: str, limit: int) -> str:
    raw = text.encode("utf-8", errors="replace")
    if len(raw) <= limit:
        return text
    return raw[:limit].decode("utf-8", errors="ignore") + "\n...[truncated]"


def _secure_equals(given: Any, expected: Any) -> bool:
    """두 문자열을 UTF-8 바이트로 상수 시간 비교한다(비ASCII 입력은 TypeError 없이 False)."""
    if not isinstance(given, str) or not isinstance(expected, str):
        return False
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def append_audit(log_path: Path | None, entry: dict[str, Any]) -> None:
    if not log_path:
        return
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def make_handler(
    config: dict[str, Any],
    token: str,
    audit_path: Path | None,
    config_path: Path | None = None,
    chat_state_path: Path | None = None,
    hermes_state_path: Path | None = None,
    caption_base_dir: Path | str | None = None,
    caption_spawn=None,
    caption_enabled: bool | None = None,
):
    chat_manager = chat_session.ChatSessionManager(
        state_path=chat_state_path or chat_session.DEFAULT_STATE_PATH,
        sender_prefix=config.get(
            "sender_prefix", chat_session.DEFAULT_SENDER_PREFIX
        ),
    )
    hermes_manager_box: dict[str, Any] = {}
    hermes_manager_lock = threading.Lock()

    def _hermes_manager() -> hermes_session.HermesSessionManager:
        # 첫 도구 호출 때 만든다. 서버가 포트 바인딩에 실패하는 두 번째
        # 인스턴스가 살아 있는 pending 턴을 unknown으로 뒤집지 못하게 한다.
        # 동시 첫 호출에도 매니저는 하나만 만든다.
        manager = hermes_manager_box.get("manager")
        if manager is None:
            with hermes_manager_lock:
                manager = hermes_manager_box.get("manager")
                if manager is None:
                    manager = hermes_session.HermesSessionManager(
                        state_path=hermes_state_path
                        or hermes_session.DEFAULT_STATE_PATH,
                        bridge_config_path=config_path,
                    )
                    hermes_manager_box["manager"] = manager
        return manager

    def _agent_chat_enabled() -> bool:
        # true이거나 항목이 없을 때만 켠다. 문자열 "false" 같은 오타는 끈 것으로 본다.
        # agent_chat_enabled가 없으면 옛 hermes_chat_enabled를 따른다.
        cfg = state["config"]
        if "agent_chat_enabled" in cfg:
            return cfg.get("agent_chat_enabled") is True
        return cfg.get("hermes_chat_enabled", True) is True
    def _caption_enabled(cfg: dict[str, Any]) -> bool:
        # caption_enabled가 없으면 켬. 문자열 "false" 같은 오타는 끈 것으로 본다.
        if "caption_enabled" in cfg:
            return cfg.get("caption_enabled") is True
        return True

    caption = mcp_caption.McpCaption(
        enabled=_caption_enabled(config) if caption_enabled is None else bool(caption_enabled),
        base_dir=caption_base_dir,
        spawn_window=caption_spawn,
    )
    clients = mcp_caption.ClientRegistry()
    state: dict[str, Any] = {
        "config": config,
        "actions": config["actions"],
        "timeout_sec": int(config.get("timeout_sec", 30)),
        "max_output_bytes": int(config.get("max_output_bytes", 16384)),
        "mtime": config_path.stat().st_mtime if (config_path and config_path.exists()) else None,
    }

    def _reload_if_changed() -> None:
        if not config_path or not config_path.exists():
            return
        try:
            mtime = config_path.stat().st_mtime
            if state["mtime"] == mtime:
                return
            fresh = load_config(config_path)
            new_timeout = int(fresh.get("timeout_sec", 30))
            new_max_output = int(fresh.get("max_output_bytes", 16384))
            state["config"] = fresh
            state["actions"] = fresh["actions"]
            state["timeout_sec"] = new_timeout
            state["max_output_bytes"] = new_max_output
            state["mtime"] = mtime
            if caption_enabled is None:
                caption.enabled = _caption_enabled(fresh)
            silent_log.log("info", f"config reloaded ({len(fresh['actions'])} actions)")
        except Exception as err:
            silent_log.log("warn", f"config reload skipped: {err}")

    def _build_input_schema(spec: dict[str, Any]) -> dict[str, Any]:
        arg_defs = spec.get("args")
        if not isinstance(arg_defs, dict) or not arg_defs:
            return {"type": "object", "properties": {}, "additionalProperties": False}
        props: dict[str, Any] = {}
        required: list[str] = []
        for key, meta in arg_defs.items():
            if not isinstance(meta, dict):
                continue
            prop: dict[str, Any] = {"type": str(meta.get("type", "string"))}
            if meta.get("description"):
                prop["description"] = str(meta["description"])
            props[key] = prop
            if meta.get("required"):
                required.append(key)
        schema: dict[str, Any] = {
            "type": "object",
            "properties": props,
            "additionalProperties": False,
        }
        if required:
            schema["required"] = required
        return schema

    def _build_arg_list(spec: dict[str, Any], arguments: dict[str, Any] | None) -> tuple[list[str], str | None]:
        arg_defs = spec.get("args")
        if not isinstance(arg_defs, dict) or not arg_defs:
            return [], None
        args_in = arguments if isinstance(arguments, dict) else {}
        unknown = [k for k in args_in if k not in arg_defs]
        if unknown:
            return [], f"unknown_arguments: {', '.join(sorted(unknown))}"
        extra: list[str] = []
        for key, meta in arg_defs.items():
            if not isinstance(meta, dict):
                continue
            flag = meta.get("flag")
            if not isinstance(flag, str) or not flag.startswith("--"):
                return [], f"invalid_arg_config: {key}"
            if key not in args_in or args_in[key] is None:
                if meta.get("required"):
                    return [], f"missing_required_argument: {key}"
                continue
            val = args_in[key]
            expected_type = str(meta.get("type", "string"))
            if expected_type == "string":
                if not isinstance(val, str):
                    return [], f"invalid_type: {key} must be string"
                max_len = int(meta.get("max_length", 4000))
                if len(val) > max_len:
                    return [], f"too_long: {key} exceeds {max_len} chars"
                if meta.get("required") and not val.strip():
                    return [], f"empty_argument: {key}"
                extra.extend([flag, val])
            elif expected_type == "integer":
                if isinstance(val, bool) or not isinstance(val, int):
                    return [], f"invalid_type: {key} must be integer"
                min_v = meta.get("min")
                max_v = meta.get("max")
                if min_v is not None and val < int(min_v):
                    return [], f"out_of_range: {key} < {min_v}"
                if max_v is not None and val > int(max_v):
                    return [], f"out_of_range: {key} > {max_v}"
                extra.extend([flag, str(val)])
            else:
                return [], f"unsupported_arg_type: {key}"
        return extra, None

    def _execute_action(
        action_name: str,
        client_ip: str,
        arguments: dict[str, Any] | None = None,
    ) -> tuple[int, dict[str, Any]]:
        _reload_if_changed()
        spec = state["actions"][action_name]
        timeout_sec = state["timeout_sec"]
        max_output_bytes = state["max_output_bytes"]
        extra_args, arg_err = _build_arg_list(spec, arguments)
        if arg_err is not None:
            return 400, {"ok": False, "action": action_name, "error": arg_err}
        cmd = list(spec["cmd"]) + extra_args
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
                "stdout": _truncate(_decode_subprocess_output(proc.stdout), max_output_bytes),
                "stderr": _truncate(_decode_subprocess_output(proc.stderr), max_output_bytes),
            }
            append_audit(
                audit_path,
                {
                    "ts": time.time(),
                    "event": "run",
                    "action": action_name,
                    "exit_code": proc.returncode,
                    "elapsed_ms": elapsed_ms,
                    "client_ip": client_ip,
                },
            )
            return 200, result
        except subprocess.TimeoutExpired:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            append_audit(
                audit_path,
                {
                    "ts": time.time(),
                    "event": "timeout",
                    "action": action_name,
                    "elapsed_ms": elapsed_ms,
                    "client_ip": client_ip,
                },
            )
            return 504, {"ok": False, "action": action_name, "error": "timeout", "elapsed_ms": elapsed_ms}

    def _mcp_tool_name(action_name: str) -> str:
        return action_name.replace("-", "_")

    def _mcp_action_map() -> dict[str, str]:
        return {_mcp_tool_name(name): name for name in state["actions"]}

    def _mcp_client_label(handler_self: BaseHTTPRequestHandler, session_id: str, client_info_name: str = "") -> str:
        return mcp_caption.resolve_client_label(
            handler_self.headers,
            session_id=session_id,
            client_info_name=client_info_name,
            registry=clients,
        )

    def _handle_mcp(handler_self: BaseHTTPRequestHandler, req: dict[str, Any]) -> None:
        method = req.get("method")
        req_id = req.get("id")
        session_id = handler_self.headers.get("Mcp-Session-Id") or str(uuid.uuid4())

        def send_rpc(result_obj: dict[str, Any]) -> None:
            body = json.dumps({"jsonrpc": "2.0", "id": req_id, "result": result_obj}, ensure_ascii=False).encode("utf-8")
            handler_self.send_response(200)
            handler_self.send_header("Content-Type", "application/json; charset=utf-8")
            handler_self.send_header("Mcp-Session-Id", session_id)
            handler_self.send_header("Content-Length", str(len(body)))
            handler_self.end_headers()
            handler_self.wfile.write(body)

        def send_rpc_err(code: int, message: str) -> None:
            body = json.dumps(
                {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}},
                ensure_ascii=False,
            ).encode("utf-8")
            handler_self.send_response(200)
            handler_self.send_header("Content-Type", "application/json; charset=utf-8")
            handler_self.send_header("Mcp-Session-Id", session_id)
            handler_self.send_header("Content-Length", str(len(body)))
            handler_self.end_headers()
            handler_self.wfile.write(body)

        if method == "notifications/initialized":
            handler_self.send_response(202)
            handler_self.send_header("Mcp-Session-Id", session_id)
            handler_self.send_header("Content-Length", "0")
            handler_self.end_headers()
            return

        if method == "initialize":
            params = req.get("params") if isinstance(req.get("params"), dict) else {}
            info = params.get("clientInfo") if isinstance(params.get("clientInfo"), dict) else {}
            raw_name = info.get("name") if isinstance(info.get("name"), str) else ""
            client = _mcp_client_label(handler_self, session_id, raw_name)
            if client != mcp_caption.DEFAULT_CLIENT_LABEL:
                clients.remember(session_id, client)
            caption.connected(client)
            send_rpc(
                {
                    "protocolVersion": "2025-03-26",
                    "capabilities": {"tools": {}},
                    "serverInfo": {
                        "name": "remote-mcp",
                        "version": "1.0.0",
                    },
                    "instructions": "Allowlisted desktop actions exposed over MCP Streamable HTTP.",
                }
            )
            return

        if method == "tools/list":
            _reload_if_changed()
            tools = []
            for action_name, spec in sorted(state["actions"].items()):
                tools.append(
                    {
                        "name": _mcp_tool_name(action_name),
                        "description": str(spec.get("description") or f"Run allowlisted action '{action_name}'"),
                        "inputSchema": _build_input_schema(spec),
                    }
                )
            tools.extend(chat_session.CHAT_TOOLS)
            if _agent_chat_enabled():
                tools.extend(hermes_session.AGENT_TOOLS)
                tools.extend(hermes_session.HERMES_TOOLS)
            send_rpc({"tools": tools})
            return

        if method == "tools/call":
            _reload_if_changed()
            params = req.get("params") if isinstance(req.get("params"), dict) else {}
            tool_name = params.get("name")
            if isinstance(tool_name, str) and (
                tool_name in chat_session.CHAT_TOOL_NAMES
                or tool_name in hermes_session.HERMES_TOOL_NAMES
                or tool_name in hermes_session.AGENT_TOOL_NAMES
            ):
                arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
                if (
                    tool_name
                    in (hermes_session.HERMES_TOOL_NAMES | hermes_session.AGENT_TOOL_NAMES)
                    and not _agent_chat_enabled()
                ):
                    send_rpc_err(-32602, f"Unknown tool: {tool_name}")
                    return
                client = _mcp_client_label(handler_self, session_id)
                caption.running(client, tool_name)
                try:
                    manager = (
                        _hermes_manager()
                        if tool_name
                        in (hermes_session.HERMES_TOOL_NAMES | hermes_session.AGENT_TOOL_NAMES)
                        else chat_manager
                    )
                    payload = manager.call_tool(tool_name, arguments)
                except Exception as err:  # 도구 예외가 연결을 끊지 않게 구조화한다
                    payload = {"ok": False, "error": f"tool_error: {err}"[:300]}
                finally:
                    caption.disconnected(client)
                append_audit(
                    audit_path,
                    {
                        "ts": time.time(),
                        "event": "chat",
                        "tool": tool_name,
                        "ok": bool(payload.get("ok")),
                        "client_ip": handler_self._client_ip(),
                    },
                )
                send_rpc(
                    {
                        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                        "structuredContent": payload,
                        "isError": not payload.get("ok", False),
                    }
                )
                return
            action_map = _mcp_action_map()
            if not isinstance(tool_name, str) or tool_name not in action_map:
                send_rpc_err(-32602, f"Unknown tool: {tool_name}")
                return
            action_name = action_map[tool_name]
            arguments = params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
            client = _mcp_client_label(handler_self, session_id)
            caption.running(client, tool_name)
            try:
                status_code, payload = _execute_action(action_name, handler_self._client_ip(), arguments)
            finally:
                caption.disconnected(client)
            is_err = (status_code != 200) or (not payload.get("ok", False))
            send_rpc(
                {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False)}],
                    "structuredContent": payload,
                    "isError": is_err,
                }
            )
            return

        send_rpc_err(-32601, f"Method not found: {method}")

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
            return bool(supplied) and _secure_equals(supplied, token)

        def _client_ip(self) -> str:
            forwarded = self.headers.get("X-Forwarded-For", "").strip()
            if forwarded:
                return forwarded.split(",", 1)[0].strip()
            return self.client_address[0] if self.client_address else ""

        def do_GET(self) -> None:  # noqa: N802
            route = urlsplit(self.path).path
            if route == "/health":
                _reload_if_changed()
                self._send_json(
                    200,
                    health_contract.build_health(
                        SERVICE_NAME,
                        version=SERVICE_VERSION,
                        started_at=STARTED_AT,
                        extra={"actions": sorted(state["actions"].keys()), "mcp": True},
                    ),
                )
                return
            self._send_json(404, {"ok": False, "error": "not_found"})

        def do_DELETE(self) -> None:  # noqa: N802
            route = urlsplit(self.path).path
            if route == "/mcp":
                session_id = self.headers.get("Mcp-Session-Id") or ""
                if self._check_auth():
                    client = _mcp_client_label(self, session_id)
                    caption.disconnected(client)
                    clients.forget(session_id)
                self.send_response(204)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self) -> None:  # noqa: N802
            route = urlsplit(self.path).path
            if route not in ("/run", "/mcp"):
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

            try:
                length = int(self.headers.get("Content-Length", "0") or 0)
            except ValueError:
                self._send_json(400, {"ok": False, "error": "invalid_content_length"})
                return
            if length <= 0 or length > 262144:
                self._send_json(400, {"ok": False, "error": "invalid_content_length"})
                return

            try:
                req = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send_json(400, {"ok": False, "error": "invalid_json"})
                return
            if not isinstance(req, dict):
                self._send_json(400, {"ok": False, "error": "invalid_json"})
                return

            if route == "/mcp":
                _handle_mcp(self, req)
                return

            _reload_if_changed()
            action_name = req.get("action")
            if not isinstance(action_name, str) or action_name not in state["actions"]:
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

            status_code, result = _execute_action(action_name, self._client_ip())
            self._send_json(status_code, result)

    return Handler


def main() -> int:
    cfg_path = Path(os.environ.get("REMOTE_BRIDGE_CONFIG", "config.json"))
    if not cfg_path.exists():
        silent_log.log("error", f"config file not found: {cfg_path}")
        return 1
    config = load_config(cfg_path)
    token_env = config.get("token_env", "REMOTE_BRIDGE_TOKEN")
    token = os.environ.get(token_env, "").strip()
    if not token:
        silent_log.log("error", f"{token_env} is not set (fail closed).")
        return 1

    host = str(config.get("host", "127.0.0.1"))
    port = int(config.get("port", 8790))
    audit_file = config.get("audit_log")
    audit_path = Path(audit_file) if audit_file else None
    class ExclusiveHTTPServer(ThreadingHTTPServer):
        # Prevent multiple server.py instances from binding the same port on Windows.
        allow_reuse_address = False

    server = ExclusiveHTTPServer((host, port), make_handler(config, token, audit_path, cfg_path))
    silent_log.log("info", f"listening on http://{host}:{port} (actions={len(config['actions'])}, mcp=enabled)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
