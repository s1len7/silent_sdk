#!/usr/bin/env python3
"""Minimal, fail-closed allowlisted remote command bridge.

Designed to bind on 127.0.0.1 behind an HTTPS (443) reverse proxy or tunnel.
Only explicitly configured actions in config.json can run (no shell=True, no arbitrary commands).
"""
# message-format-exception: truncates remote-mcp tool output; this is not an outbound chat message

from __future__ import annotations

import hmac
import json
import locale
import os
import re
import subprocess
import threading
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "silent-log"))
import silent_log  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "message-format"))
import message_format  # noqa: E402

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
    return message_format.truncate_text(
        text, limit, marker="\n...[truncated]", unit="bytes"
    )


# 토큰 경량화 설정. compact는 기본 ON이고, 원본 전체가 필요할 때만 verbose=true로 받는다.
# (기존 compact=true 호환 유지, compact=false/0 등은 명시적 옵트아웃으로 원본을 돌려준다.)
COMPACT_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
# 성공한 호출에서 토큰만 늘리는 디버그성 필드. 실패(ok != true 또는 exit_code != 0)나
# verbose 요청에서는 지우지 않고 원본 그대로 돌려준다.
COMPACT_STRIP_FIELDS = frozenset(
    {
        "stderr",
        "elapsed_ms",
        "focus_before",
        "focus_after",
        "child_windows",
        "package_name",
        "element_count",
        "visible_windows",
    }
)
# 모든 action에 적용하는 공통 꼬리 상한(문자 수). muse_read 목록 정리와 test-*·hub-status·로그성 응답의
# 긴 문자열 꼬리 자르기에 같은 상한을 쓴다(verbose=true면 원본 유지).
COMPACT_TAIL_MAX_CHARS = 4000
# 꼬리 상한 대상이 되는 최신 꼬리 보존 목록 필드(오래된 항목부터 버린다).
COMPACT_ROW_KEYS = ("messages", "rows", "items", "errors")
# 기존 이름 호환(muse-read 전용 상한이던 시절의 상수명).
COMPACT_MUSE_READ_MAX_CHARS = COMPACT_TAIL_MAX_CHARS
TOOL_GROUP_NAMES = frozenset({"muse", "core", "chat"})
# core 그룹: 기본 상태 조회 도구 + 경량 신규 상태 도구 6개.
CORE_GROUP_TOOLS = frozenset(
    {
        "status",
        "git_status",
        "git_pull",
        "relay_health",
        "bridge_restart",
        "batch_status",
        "hub_status",
        "webhook_status",
        "git_log_short",
        "tailscale_status",
        "ports_check",
    }
)
# control-chat-ui 워커가 정상 진행 상황을 stderr에 남기는 정보 로그 2줄.
# 이 형식과 정확히 일치하는 줄만으로 이뤄진 stderr만 compact 응답에서 생략한다.
_BENIGN_WORKER_LOG_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d{3} "
    r"\[silent_sdk\]\[control-chat-ui\] "
    r"worker (?:start profile=\S+ action=\S+|done profile=\S+ action=\S+ ok=True)$"
)


def _tool_matches_group(tool_name: str, group: str) -> bool:
    if group == "muse":
        return tool_name.startswith("muse_") or tool_name in ("status", "git_status", "git_pull")
    if group == "core":
        return tool_name in CORE_GROUP_TOOLS
    if group == "chat":
        return tool_name.startswith(
            ("kakao_", "pickle_chat_", "agent_chat_", "hermes_chat_")
        ) or tool_name in ("discord_status", "peerchat_status")
    return True


def filter_tools_by_group(tools: list[dict[str, Any]], group: str | None) -> list[dict[str, Any]]:
    """알려진 group일 때만 tools/list를 거른다. 모르거나 비어 있으면 전체를 돌려준다(안전한 폴백)."""
    key = (group or "").strip().lower()
    if key not in TOOL_GROUP_NAMES:
        return tools
    return [tool for tool in tools if _tool_matches_group(str(tool.get("name", "")), key)]


def is_benign_worker_stderr(stderr: Any) -> bool:
    """stderr가 control-chat-ui 워커의 정상 start/done(ok=True) 정보 로그뿐인지 판정한다.

    한 줄이라도 다른 내용(경고·오류·ok=False·timeout 등)이 있으면 False를 돌려주어
    원본 stderr를 통째로 보존하게 한다.
    """
    if not isinstance(stderr, str):
        return False
    lines = [line.rstrip("\r") for line in stderr.split("\n") if line.strip()]
    if not lines:
        return False
    return all(_BENIGN_WORKER_LOG_RE.fullmatch(line) for line in lines)


def _compact_json_size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, separators=(",", ":")))


def _trim_text_tail(text: str, max_chars: int) -> str:
    if max_chars <= 0 or len(text) <= max_chars:
        return text
    removed = len(text) - max_chars
    return f"[truncated {removed} chars from start]\n" + text[-max_chars:]


def _trim_newest_tail(payload: dict[str, Any], max_chars: int) -> dict[str, Any]:
    """muse_read·로그 목록 응답이 상한을 넘으면 가장 오래된 항목부터 버려 최신 꼬리를 남긴다."""
    if max_chars <= 0 or _compact_json_size(payload) <= max_chars:
        return payload
    for key in COMPACT_ROW_KEYS:
        rows = payload.get(key)
        if not isinstance(rows, list) or len(rows) <= 1:
            continue
        dropped = 0
        while len(rows) > 1 and _compact_json_size(payload) > max_chars:
            rows.pop(0)
            dropped += 1
        if dropped:
            payload["truncated"] = f"[truncated {dropped} earlier {key} from start]"
        if _compact_json_size(payload) <= max_chars:
            return payload
    if _compact_json_size(payload) > max_chars:
        for key, value in list(payload.items()):
            if key == "truncated" or not isinstance(value, str) or len(value) <= 200:
                continue
            payload[key] = _trim_text_tail(value, max(200, max_chars // 2))
            if _compact_json_size(payload) <= max_chars:
                break
    return payload


def apply_compact_tail_limit(
    payload: dict[str, Any], max_chars: int = COMPACT_TAIL_MAX_CHARS
) -> dict[str, Any]:
    """성공한 compact 응답의 공통 꼬리 제한.

    messages/rows/items/errors 목록이 있으면 오래된 행부터 버려 최신 꼬리를 남기고(_trim_newest_tail),
    stdout·stderr·logs 같은 최상위 문자열 필드가 max_chars를 넘으면 최신 꼬리만 남긴다.
    """
    if max_chars <= 0 or not isinstance(payload, dict):
        return payload
    if any(isinstance(payload.get(key), list) and payload.get(key) for key in COMPACT_ROW_KEYS):
        _trim_newest_tail(payload, max_chars)
    for key, value in list(payload.items()):
        if key == "truncated" or not isinstance(value, str) or len(value) <= max_chars:
            continue
        payload[key] = _trim_text_tail(value, max_chars)
    return payload


def compact_action_payload(
    action_name: str, payload: dict[str, Any], max_chars: int = COMPACT_TAIL_MAX_CHARS
) -> dict[str, Any] | None:
    """성공한 action 응답을 한 줄 경량 JSON으로 바꾼다. 실패·비성공이면 None(원본 유지).

    성공한 모든 action에 공통 꼬리 상한(apply_compact_tail_limit)을 적용한다.
    """
    if not isinstance(payload, dict) or payload.get("ok") is not True:
        return None
    if payload.get("exit_code", 0) != 0:
        return None
    compact: dict[str, Any] = {"ok": True, "action": action_name, "exit_code": 0}
    stdout = payload.get("stdout")
    parsed: Any = None
    if isinstance(stdout, str):
        stripped = stdout.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                parsed = json.loads(stripped)
            except (TypeError, ValueError):
                parsed = None
    if isinstance(parsed, dict):
        # stdout JSON이 실패를 알리면(ok=false) 성공으로 축약하지 않고 원본을 돌려준다.
        if "ok" in parsed and parsed["ok"] is not True:
            return None
        for key, value in parsed.items():
            if key in COMPACT_STRIP_FIELDS:
                continue
            compact.setdefault(key, value)
    elif isinstance(stdout, str) and stdout:
        compact["stdout"] = stdout
    # 성공이어도 비어 있지 않은 stderr는 경고 신호라 버리지 않는다.
    # 단, control-chat-ui 워커의 정상 start/done(ok=True) 정보 로그뿐이면 생략한다.
    stderr = payload.get("stderr")
    if isinstance(stderr, str) and stderr.strip() and not is_benign_worker_stderr(stderr):
        compact["stderr"] = stderr
    return apply_compact_tail_limit(compact, max_chars)


def compact_tool_payload(payload: dict[str, Any]) -> dict[str, Any] | None:
    """세션형 대화 도구(chat/agent)의 성공 응답을 중복 structuredContent 없이 줄인다."""
    if not isinstance(payload, dict) or not payload.get("ok", False):
        return None
    compact = {key: value for key, value in payload.items() if key not in COMPACT_STRIP_FIELDS}
    stderr = payload.get("stderr")
    if isinstance(stderr, str) and stderr.strip() and not is_benign_worker_stderr(stderr):
        compact["stderr"] = stderr
    return compact


def build_compact_rpc_result(compact_payload: dict[str, Any]) -> dict[str, Any]:
    """content에만 한 줄 JSON을 싣는다(structuredContent 중복 없음)."""
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(compact_payload, ensure_ascii=False, separators=(",", ":")),
            }
        ],
        "isError": False,
    }


def _secure_equals(given: Any, expected: Any) -> bool:
    """두 문자열을 UTF-8 바이트로 상수 시간 비교한다(비ASCII 입력은 TypeError 없이 False)."""
    if not isinstance(given, str) or not isinstance(expected, str):
        return False
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


_AUDIT_LOCK = threading.Lock()


def append_audit(log_path: Path | None, entry: dict[str, Any]) -> None:
    if not log_path:
        return
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with _AUDIT_LOCK:
            # 감사 JSONL도 공용 silent-log 상한(1 MB × 3개 보관, 회전본 14일)으로 회전한다.
            silent_log.rotate_if_needed(str(log_path))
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
        return mcp_caption.caption_enabled_from_config(cfg)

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

    def _caption_source(handler_self: BaseHTTPRequestHandler) -> str:
        # 어디서: 신뢰하는 프록시 peer면 전달 헤더를 쓰고, 아니면 소켓 peer 주소만 쓴다.
        peer = handler_self.client_address[0] if handler_self.client_address else ""
        return mcp_caption.caption_source(handler_self.headers, peer)

    def _handle_mcp(handler_self: BaseHTTPRequestHandler, req: dict[str, Any]) -> None:
        method = req.get("method")
        req_id = req.get("id")
        session_id = handler_self.headers.get("Mcp-Session-Id") or str(uuid.uuid4())
        # 토큰 경량화 기본 ON·도구 그룹 필터. verbose=true 또는 compact=false면 원본 전체 응답.
        query = parse_qs(urlsplit(handler_self.path).query)

        def _query_flag(name: str) -> bool:
            return any(str(v).strip().lower() in COMPACT_TRUE_VALUES for v in query.get(name, []))

        def _request_flag(name: str) -> bool:
            for obj in through_params(name):
                if obj is True:
                    return True
            return False

        def _request_flag_false(name: str) -> bool:
            for obj in through_params(name):
                if obj is False:
                    return True
            return False

        def through_params(name: str) -> list[Any]:
            params_obj = req.get("params") if isinstance(req.get("params"), dict) else {}
            meta = params_obj.get("_meta") if isinstance(params_obj.get("_meta"), dict) else {}
            return [req.get(name), params_obj.get(name), meta.get(name)]

        verbose_opt_in = _query_flag("verbose")
        # 쿼리 compact는 참 값(1/true/yes/on)이 하나라도 있으면 켬(기존 호환),
        # 참 값 없이 값이 있으면 옵트아웃(0/false/no/off 등)으로 본다.
        compact_query_values = [str(v).strip().lower() for v in query.get("compact", [])]
        compact_query_true = any(v in COMPACT_TRUE_VALUES for v in compact_query_values)
        compact_query_false = bool(compact_query_values) and not compact_query_true
        group_name = (query.get("group") or [""])[0]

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
            source = _caption_source(handler_self)
            now = caption.now()
            session_known = bool(clients.session_info(session_id))
            clients.remember(session_id, client, connected_at=now, source=source)
            since = clients.connected_since(session_id)
            # 새 세션의 첫 initialize만 연결 알림을 띄운다(같은 세션의 반복 initialize는 조용히).
            caption.connected(client, source=source, since=since, notify=not session_known)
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
            send_rpc({"tools": filter_tools_by_group(tools, group_name)})
            return

        if method == "tools/call":
            _reload_if_changed()
            params = req.get("params") if isinstance(req.get("params"), dict) else {}
            tool_name = params.get("name")
            # 기본 compact ON. 우선순위: verbose=true(원본) > compact=true(켬) > compact=false(옵트아웃) > 기본 ON.
            compact_true = compact_query_true or _request_flag("compact")
            compact_false = compact_query_false or _request_flag_false("compact")
            verbose_req = verbose_opt_in or _request_flag("verbose")

            def _use_compact() -> bool:
                return not verbose_req and (compact_true or not compact_false)

            if isinstance(tool_name, str) and (
                tool_name in chat_session.CHAT_TOOL_NAMES
                or tool_name in hermes_session.HERMES_TOOL_NAMES
                or tool_name in hermes_session.AGENT_TOOL_NAMES
            ):
                arguments = dict(params.get("arguments")) if isinstance(params.get("arguments"), dict) else {}
                # 세션형 도구는 compact/verbose를 인자로 받지 않으므로 제어 플래그로 빼낸다.
                for control_key in ("compact", "verbose"):
                    value = arguments.pop(control_key, None)
                    if value is True:
                        if control_key == "compact":
                            compact_true = True
                        else:
                            verbose_req = True
                    elif value is False and control_key == "compact":
                        compact_false = True
                if (
                    tool_name
                    in (hermes_session.HERMES_TOOL_NAMES | hermes_session.AGENT_TOOL_NAMES)
                    and not _agent_chat_enabled()
                ):
                    send_rpc_err(-32602, f"Unknown tool: {tool_name}")
                    return
                client = _mcp_client_label(handler_self, session_id)
                source = _caption_source(handler_self)
                since = clients.connected_since(session_id)
                caption.running(client, tool_name, source=source, since=since)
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
                    caption.disconnected(client, source=source, since=since)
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
                compacted = compact_tool_payload(payload) if _use_compact() else None
                if compacted is not None:
                    send_rpc(build_compact_rpc_result(compacted))
                else:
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
            arguments = dict(params.get("arguments")) if isinstance(params.get("arguments"), dict) else {}
            arg_defs = state["actions"][action_name].get("args")
            arg_defs = arg_defs if isinstance(arg_defs, dict) else {}
            for control_key in ("compact", "verbose"):
                # action이 같은 이름의 인자를 실제로 선언했으면 그대로 인자로 넘긴다.
                if control_key in arg_defs:
                    continue
                value = arguments.pop(control_key, None)
                if value is True:
                    if control_key == "compact":
                        compact_true = True
                    else:
                        verbose_req = True
                elif value is False and control_key == "compact":
                    compact_false = True
            client = _mcp_client_label(handler_self, session_id)
            source = _caption_source(handler_self)
            since = clients.connected_since(session_id)
            caption.running(client, tool_name, source=source, since=since)
            try:
                status_code, payload = _execute_action(action_name, handler_self._client_ip(), arguments)
            finally:
                caption.disconnected(client, source=source, since=since)
            is_err = (status_code != 200) or (not payload.get("ok", False))
            compacted = None
            if _use_compact() and not is_err:
                compacted = compact_action_payload(action_name, payload)
            if compacted is not None:
                send_rpc(build_compact_rpc_result(compacted))
            else:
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
                    session_info = clients.session_info(session_id)
                    source = _caption_source(self) or session_info.get("source", "")
                    # 초기화로 알고 있던 세션의 종료만 해제 알림을 띄운다(모르는 세션·반복 DELETE는 조용히).
                    caption.disconnected(
                        client,
                        source=source,
                        since=session_info.get("connected_at"),
                        notify=bool(session_info),
                    )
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
    # 첫 MCP 요청부터 팝업이 바로 뜨도록 캡션 오버레이를 미리 띄워 둔다(실패는 삼킨다).
    mcp_caption.prewarm_caption(config)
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
