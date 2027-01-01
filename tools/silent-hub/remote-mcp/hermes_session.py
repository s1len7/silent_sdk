#!/usr/bin/env python3
"""에이전트와의 세션형 half-duplex 대화 도구 (agent_chat_*, hermes_chat_*).

Muse 한 턴 안에서 번갈아 말하기 위한 도구다. 세션에 누적 messages
이력을 보관하고, 전송할 때마다 전체 이력을 agent-bridge middleware의
해당 모델(OpenAI 호환 /v1/chat/completions)에 보내 문맥을 유지한다.
hermes_chat_*는 agent=hermes로 고정된 하위호환 별칭이다.

역방향 프록시가 약 60초에서 끊으므로 도구 호출은 55초 안에 끝낸다.
에이전트 응답이 그보다 오래 걸릴 수 있어 실제 호출은 백그라운드 스레드가
맡고, send/read는 제한 시간까지만 기다렸다가 pending으로 돌아온다.
호출자는 같은 턴 안에서 read를 폴링해 답을 받고 다음 메시지를 보낸다.

동시 세션 정책: 에이전트별 1개, 전체 최대 MAX_SESSIONS개까지 허용한다.
허용 에이전트는 agent-bridge 설정에서 enabled인 모델이며, 브리지
config.json의 agent_chat_agents 목록이 있으면 그 안으로 더 좁힌다.
전송 중복 방지: 진행 중인 턴이 있으면 새 전송을 거부하고, 같은
client_turn_id 재시도는 재전송 없이 현재 상태를 돌려준다. 결과가
불명한 턴(브리지 재시작 등)은 unknown으로 표시하고 자동 재전송하지
않는다.
"""

from __future__ import annotations

import hashlib
import math
import json
import os
import threading
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
DEFAULT_STATE_PATH = HERE / "hermes_session.json"
AGENT_BRIDGE_DIR = HERE.parent / "agent-bridge"
TOTAL_BUDGET_SECONDS = 55
MAX_TIMEOUT_SECONDS = 45
DEFAULT_TIMEOUT_SECONDS = 40
MAX_CLOSED_IDS = 20
MAX_MESSAGES = 100
MAX_MESSAGE_CHARS = 8000
# 에이전트별 제한 시간은 agent-bridge 설정을 따르고, 호출 대기는
# 그보다 조금 길게 잡는다.
DEFAULT_AGENT_TIMEOUT_SECONDS = 300
CALLER_TIMEOUT_MARGIN_SECONDS = 30
MAX_SESSIONS = 4
MAX_REPLY_CHARS = 32000
MAX_RESPONSE_BYTES = 1024 * 1024
MAX_CLIENT_TURNS = 20

HERMES_TOOLS = [
    {
        "name": "hermes_chat_open",
        "description": "Hermes와 half-duplex 대화 세션을 열고 세션 ID를 돌려준다. Hermes를 호출하지는 않는다. Hermes 세션은 1개만 허용하고, 전체 에이전트 세션은 최대 4개까지 허용한다. 이후 hermes_chat_send로 보내고, 답이 늦으면 hermes_chat_read를 폴링한다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "세션 주제 (선택). 시스템 메시지로 이력 맨 앞에 들어간다"},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "hermes_chat_send",
        "description": "열린 세션으로 메시지를 보내고 Hermes 답을 제한 시간까지 기다린다. 누적 이력 전체를 보내 문맥이 유지된다. 제한 시간을 넘기면 status=pending으로 돌아오고 hermes_chat_read로 이어 읽는다. 진행 중인 턴이 있으면 중복 전송을 막기 위해 거부한다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "hermes_chat_open이 돌려준 세션 ID"},
                "message": {"type": "string", "description": "보낼 메시지"},
                "client_turn_id": {"type": "string", "description": "호출자 지정 멱등 키 (선택). 같은 값 재시도는 재전송 없이 현재 상태를 돌려준다"},
                "timeout_seconds": {"type": "integer", "description": "답 대기 제한 시간 초 (기본 40, 최대 45, 0이면 기다리지 않음). 도구 호출 전체는 55초 안에 끝난다"},
            },
            "required": ["session_id", "message"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hermes_chat_read",
        "description": "진행 중인 턴의 답을 제한 시간까지 기다렸다가 돌려준다. status가 done이면 reply에 Hermes 답이 있고, pending이면 다시 폴링한다. 마지막 답은 turn_id와 함께 반복해서 읽을 수 있다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "hermes_chat_open이 돌려준 세션 ID"},
                "timeout_seconds": {"type": "integer", "description": "답 대기 제한 시간 초 (기본 40, 최대 45, 0이면 기다리지 않음)"},
            },
            "required": ["session_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "hermes_chat_close",
        "description": "세션을 닫는다. Hermes에게 종료 메시지를 보내지 않는다. 진행 중인 턴이 있으면 거부한다. 닫힌 세션 ID는 재사용할 수 없다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "hermes_chat_open이 돌려준 세션 ID"},
                "force": {"type": "boolean", "description": "진행 중인 턴이 있어도 강제로 닫는다. 그 턴 결과는 버려진다"},
            },
            "required": ["session_id"],
            "additionalProperties": False,
        },
    },
]

HERMES_TOOL_NAMES = {tool["name"] for tool in HERMES_TOOLS}

def _agent_tools() -> list[dict[str, Any]]:
    """hermes 도구 정의를 agent_chat_*로 일반화한 목록을 만든다."""
    tools = []
    for tool in HERMES_TOOLS:
        copied = json.loads(json.dumps(tool))
        copied["name"] = copied["name"].replace("hermes_chat_", "agent_chat_", 1)
        copied["description"] = copied["description"].replace(
            "Hermes", "지정한 에이전트"
        ).replace("hermes_chat_", "agent_chat_")
        if copied["name"] == "agent_chat_open":
            copied["description"] = (
                "지정한 에이전트와 half-duplex 대화 세션을 열고 세션 ID를 돌려준다. "
                "에이전트를 호출하지는 않는다. 에이전트별 세션 1개, 전체 최대 4개까지 "
                "허용한다. 이후 agent_chat_send로 보내고, 답이 늦으면 agent_chat_read를 폴링한다."
            )
            copied["inputSchema"]["properties"]["agent"] = {
                "type": "string",
                "description": "agent-bridge에서 enabled인 모델 이름. 허용 목록은 agent_not_allowed 응답 참조",
            }
            copied["inputSchema"]["required"] = ["agent"]
        tools.append(copied)
    return tools


AGENT_TOOLS = _agent_tools()
AGENT_TOOL_NAMES = {tool["name"] for tool in AGENT_TOOLS}


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _clamp_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _load_agent_bridge_target() -> tuple[int, str]:
    """agent-bridge의 포트와 토큰을 읽는다. 토큰 값은 반환만 하고 기록하지 않는다.

    우선순위는 middleware와 같다: 환경변수 AGENT_BRIDGE_TOKEN,
    secrets.local.json의 token, config.json의 token.
    """
    config_path = AGENT_BRIDGE_DIR / "config.json"
    raw = json.loads(config_path.read_text(encoding="utf-8-sig"))
    port = int(raw.get("port") or 0)
    if not port:
        raise RuntimeError("agent-bridge port is not set in config.json")
    token = os.environ.get("AGENT_BRIDGE_TOKEN", "").strip()
    if not token:
        secrets_path = AGENT_BRIDGE_DIR / "secrets.local.json"
        if secrets_path.is_file():
            secrets = json.loads(secrets_path.read_text(encoding="utf-8-sig"))
            if isinstance(secrets, dict):
                token = str(secrets.get("token") or "").strip()
    if not token:
        token = str(raw.get("token") or "").strip()
    if not token:
        raise RuntimeError("agent-bridge token is not available")
    return port, token


def _load_enabled_agents(bridge_config_path: Path | None = None) -> dict[str, int]:
    """agent-bridge에서 enabled인 모델과 모델별 제한 시간을 읽는다.

    브리지 config.json에 agent_chat_agents 목록이 있으면 그 교집합만
    허용한다. 목록을 코드에 하드코딩하지 않기 위한 조회다.
    """
    config_path = AGENT_BRIDGE_DIR / "config.json"
    raw = json.loads(config_path.read_text(encoding="utf-8-sig"))
    global_timeout = raw.get("request_timeout_seconds")
    agents: dict[str, int] = {}
    for name, cfg in (raw.get("models") or {}).items():
        if not isinstance(cfg, dict) or cfg.get("enabled") is not True:
            continue
        timeout = cfg.get("timeout_seconds") or cfg.get("request_timeout_seconds")
        agents[str(name)] = _clamp_int(
            timeout, _clamp_int(global_timeout, DEFAULT_AGENT_TIMEOUT_SECONDS, 10, 3600), 10, 3600
        )
    bridge_config = bridge_config_path or (HERE / "config.json")
    if bridge_config_path is not None and not bridge_config.is_file():
        # 서버가 명시한 설정 파일이 사라졌으면 제한을 풀지 않고 거부한다.
        raise RuntimeError("bridge config file is missing")
    if bridge_config.is_file():
        # 제한 목록이 깨졌으면 조용히 넓히지 않고 거부한다 (fail-closed).
        bridge_raw = json.loads(bridge_config.read_text(encoding="utf-8-sig"))
        if not isinstance(bridge_raw, dict):
            raise RuntimeError("bridge config is not an object")
        if "agent_chat_agents" in bridge_raw:
            allowed = bridge_raw["agent_chat_agents"]
            if not isinstance(allowed, list) or not all(
                isinstance(item, str) for item in allowed
            ):
                raise RuntimeError("agent_chat_agents must be a list of strings")
            agents = {k: v for k, v in agents.items() if k in allowed}
    return agents


def _default_caller(agent: str, messages: list[dict[str, str]], timeout_seconds: int) -> str:
    """누적 이력을 middleware의 해당 모델에 보내 답 본문을 돌려준다."""
    port, token = _load_agent_bridge_target()
    body = json.dumps(
        {"model": agent, "messages": messages, "stream": False},
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args: Any) -> None:
            return None

    opener = urllib.request.build_opener(_NoRedirect())
    try:
        with opener.open(request, timeout=timeout_seconds + CALLER_TIMEOUT_MARGIN_SECONDS) as response:
            payload = json.loads(response.read(MAX_RESPONSE_BYTES).decode("utf-8"))
    except urllib.error.HTTPError as err:
        # 오류 본문은 토큰·설정을 반향할 수 있어 코드만 남긴다.
        raise RuntimeError(f"agent-bridge HTTP {err.code}") from None
    choices = payload.get("choices") if isinstance(payload, dict) else None
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        raise RuntimeError("agent-bridge returned no choices")
    message = choices[0].get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise RuntimeError("agent-bridge returned an empty reply")
    if len(content) > MAX_REPLY_CHARS:
        content = content[:MAX_REPLY_CHARS] + "\n...[truncated]"
    return content


class StateCorruptError(RuntimeError):
    """상태 파일이 깨졌거나 형식이 맞지 않는다. 조용히 초기화하지 않는다."""


class AgentSessionManager:
    """에이전트별 세션을 파일 상태로 관리한다. caller는 테스트에서 교체할 수 있다."""

    def __init__(
        self,
        state_path: Path = DEFAULT_STATE_PATH,
        caller: Callable[[str, list[dict[str, str]], int], str] = _default_caller,
        monotonic: Callable[[], float] = time.monotonic,
        allowed_agents: Callable[[], dict[str, int]] | dict[str, int] | None = None,
        bridge_config_path: Path | None = None,
    ) -> None:
        self.state_path = Path(state_path)
        self.caller = caller
        self.monotonic = monotonic
        self._allowed_agents = allowed_agents
        self.bridge_config_path = bridge_config_path
        self.cond = threading.Condition(threading.RLock())
        self._fallback_state: dict[str, Any] | None = None
        # 이전 프로세스가 남긴 pending 턴은 워커 스레드가 없으므로
        # unknown으로 표시한다. 자동 재전송은 하지 않는다. 서버는
        # 포트 바인딩에 성공한 뒤에야 이 매니저를 만들어야 한다.
        # 그래야 두 번째 인스턴스가 살아 있는 턴을 뒤집지 못한다.
        try:
            state = self._load()
        except StateCorruptError:
            return
        changed = False
        for active in state["sessions"].values():
            if (active.get("turn") or {}).get("status") == "pending":
                self._mark_turn_failed(active, "unknown", "interrupted_by_restart")
                active["last_activity_at"] = _now_iso()
                changed = True
        if changed:
            try:
                self._save(state)
            except OSError:
                self._fallback_state = json.loads(json.dumps(state))

    def _agents(self) -> dict[str, int]:
        if self._allowed_agents is None:
            return _load_enabled_agents(self.bridge_config_path)
        if callable(self._allowed_agents):
            return dict(self._allowed_agents())
        return dict(self._allowed_agents)

    # 상태 파일 입출력
    def _load(self) -> dict[str, Any]:
        if self._fallback_state is not None:
            return json.loads(json.dumps(self._fallback_state))
        if not self.state_path.exists():
            return {"sessions": {}, "closed_ids": []}
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as err:
            raise StateCorruptError(f"state file unreadable: {err}") from None
        if not isinstance(data, dict):
            raise StateCorruptError("state file is not an object")
        data.setdefault("closed_ids", [])
        if "sessions" not in data and "active" not in data:
            raise StateCorruptError("state has neither sessions nor active")
        if "sessions" not in data:
            # 구 형식: active 세션 1개는 hermes 세션으로 옮긴다.
            legacy = data.pop("active", None)
            if legacy is not None and not isinstance(legacy, dict):
                raise StateCorruptError("state.active is not an object")
            data["sessions"] = {"hermes": legacy} if legacy else {}
        elif data.pop("active", None) is not None:
            raise StateCorruptError("state has both sessions and active")
        if not isinstance(data["sessions"], dict):
            raise StateCorruptError("state.sessions is not an object")
        if (
            not isinstance(data["closed_ids"], list)
            or len(data["closed_ids"]) > MAX_CLOSED_IDS
            or not all(
                isinstance(item, str) for item in data["closed_ids"]
            )
        ):
            raise StateCorruptError("state.closed_ids is not a list of strings")
        if len(data["sessions"]) > MAX_SESSIONS:
            raise StateCorruptError("state.sessions exceeds session limit")
        seen_ids: set[str] = set()
        for agent_name, active in data["sessions"].items():
            if not isinstance(agent_name, str) or not isinstance(active, dict):
                raise StateCorruptError("state.sessions entry is malformed")
            if not isinstance(active.get("session_id"), str):
                raise StateCorruptError("state.sessions.session_id is missing")
            if not active["session_id"] or active["session_id"] in seen_ids:
                raise StateCorruptError("state.sessions has duplicate session_id")
            if active["session_id"] in data["closed_ids"]:
                raise StateCorruptError("state.sessions id also closed")
            seen_ids.add(active["session_id"])
            if active.get("agent", agent_name) != agent_name:
                raise StateCorruptError("state.sessions agent mismatch")
            active.setdefault("agent", agent_name)
            messages = active.get("messages")
            if (
                not isinstance(messages, list)
                or len(messages) > MAX_MESSAGES + MAX_CLIENT_TURNS
                or not all(
                    isinstance(m, dict)
                    and m.get("role") in ("system", "user", "assistant")
                    and isinstance(m.get("content"), str)
                    for m in messages
                )
            ):
                raise StateCorruptError("state.sessions.messages is malformed")
            def _turn_ok(value: Any) -> bool:
                if not isinstance(value, dict):
                    return False
                if not isinstance(value.get("status"), str):
                    return False
                for field in ("turn_id", "client_turn_id", "message_hash"):
                    item = value.get(field)
                    if item is not None and not isinstance(item, str):
                        return False
                started = value.get("started_monotonic")
                if started is not None and (
                    isinstance(started, bool) or not isinstance(started, (int, float))
                ):
                    return False
                expiry = value.get("expiry_seconds")
                if expiry is not None and (
                    isinstance(expiry, bool)
                    or not isinstance(expiry, (int, float))
                    or not 0 < expiry <= 7200
                ):
                    return False
                if value.get("status") not in ("pending", "done", "error", "unknown"):
                    return False
                for field in ("started_monotonic", "expiry_seconds"):
                    item = value.get(field)
                    if isinstance(item, float) and not math.isfinite(item):
                        return False
                for field in ("reply", "error"):
                    item = value.get(field)
                    if item is not None and not isinstance(item, str):
                        return False
                return True

            for key in ("turn", "last_turn"):
                value = active.get(key)
                if value is not None and not _turn_ok(value):
                    raise StateCorruptError(f"state.sessions.{key} is malformed")
            client_turns = active.get("client_turns", {})
            if (
                not isinstance(client_turns, dict)
                or len(client_turns) > MAX_CLIENT_TURNS
                or not all(
                    isinstance(k, str) and _turn_ok(v) for k, v in client_turns.items()
                )
            ):
                raise StateCorruptError("state.sessions.client_turns is malformed")
            recent_turns = active.get("recent_turns", [])
            if (
                not isinstance(recent_turns, list)
                or len(recent_turns) > MAX_CLIENT_TURNS
                or not all(
                    _turn_ok(item) for item in recent_turns
                )
            ):
                raise StateCorruptError("state.sessions.recent_turns is malformed")
            for key in ("sent_count", "received_count"):
                value = active.get(key, 0)
                if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                    raise StateCorruptError(f"state.sessions.{key} is malformed")
        return data

    def _save(self, state: dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_name(
            f"{self.state_path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
        )
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(state, ensure_ascii=False))
            tmp.replace(self.state_path)
        except Exception:
            tmp.unlink(missing_ok=True)
            raise
        self._fallback_state = None

    def _mark_turn_failed(self, active: dict[str, Any], status: str, error: str) -> None:
        """턴을 실패로 표시하고 그 사용자 메시지를 다음 이력에서 제외한다."""
        turn = active.get("turn") or {}
        turn["status"] = status
        turn["error"] = error
        turn["finished_at"] = _now_iso()
        for message in active.get("messages") or []:
            if message.get("turn_id") == turn.get("turn_id"):
                message["failed"] = True
        # 실패 메시지가 상태 파일에 무한히 쌓이지 않게 최근 것만 남긴다.
        messages = active.get("messages") or []
        failed = [m for m in messages if m.get("failed")]
        if len(failed) > MAX_CLIENT_TURNS:
            drop = {id(m) for m in failed[:-MAX_CLIENT_TURNS]}
            active["messages"] = [m for m in messages if id(m) not in drop]
        self._remember_client_turn(active)
        self._remember_recent_turn(active)

    def _remember_recent_turn(self, active: dict[str, Any]) -> None:
        turn = active.get("turn") or {}
        if not turn.get("turn_id"):
            return
        recent = active.setdefault("recent_turns", [])
        recent[:] = [r for r in recent if r.get("turn_id") != turn.get("turn_id")]
        recent.append(dict(turn))
        del recent[:-MAX_CLIENT_TURNS]

    def _remember_client_turn(self, active: dict[str, Any]) -> None:
        turn = active.get("turn") or {}
        key = turn.get("client_turn_id")
        if not key:
            return
        records = active.setdefault("client_turns", {})
        records[key] = {
            "turn_id": turn.get("turn_id"),
            "message_hash": turn.get("message_hash"),
            "status": turn.get("status"),
            "reply": turn.get("reply"),
            "error": turn.get("error"),
            "elapsed_seconds": turn.get("elapsed_seconds"),
        }
        while len(records) > MAX_CLIENT_TURNS:
            records.pop(next(iter(records)))

    def _validate_session(
        self, state: dict[str, Any], session_id: Any
    ) -> tuple[dict[str, Any] | None, str | None, dict[str, Any] | None]:
        if not isinstance(session_id, str) or not session_id:
            return {"ok": False, "error": "session_id is required"}, None, None
        if session_id in state.get("closed_ids", []):
            return (
                {"ok": False, "error": "session_closed", "session_id": session_id},
                None,
                None,
            )
        for agent, active in state["sessions"].items():
            if active.get("session_id") == session_id:
                return None, agent, active
        return (
            {"ok": False, "error": "session_not_found", "session_id": session_id},
            None,
            None,
        )

    def _turn_result(
        self, active: dict[str, Any], turn: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        if turn is None:
            turn = active.get("turn") or {}
        result: dict[str, Any] = {
            "ok": turn.get("status") in ("done", "pending"),
            "agent": active.get("agent"),
            "session_id": active["session_id"],
            "turn_id": turn.get("turn_id"),
            "status": turn.get("status"),
            "timed_out": turn.get("status") == "pending",
            "sent_count": active.get("sent_count", 0),
            "received_count": active.get("received_count", 0),
            "message_count": len(active.get("messages") or []),
        }
        if turn.get("status") == "done":
            result["reply"] = turn.get("reply", "")
            result["elapsed_seconds"] = turn.get("elapsed_seconds")
        if turn.get("status") in ("error", "unknown"):
            result["error"] = turn.get("error", turn.get("status"))
        return result

    def _expire_pending(self, state: dict[str, Any], agent: str | None = None) -> None:
        """마감 시간을 넘긴 pending 턴을 unknown으로 바꿔 세션 고착을 막는다."""
        targets = (
            [(agent, state["sessions"][agent])]
            if agent in state["sessions"]
            else list(state["sessions"].items())
        )
        changed = False
        for _agent, active in targets:
            turn = active.get("turn") or {}
            started = turn.get("started_monotonic")
            expiry = turn.get("expiry_seconds") or (
                DEFAULT_AGENT_TIMEOUT_SECONDS + CALLER_TIMEOUT_MARGIN_SECONDS + 60
            )
            if turn.get("status") == "pending" and isinstance(started, (int, float)):
                if self.monotonic() - started > expiry:
                    self._mark_turn_failed(active, "unknown", "turn_expired")
                    active["last_activity_at"] = _now_iso()
                    changed = True
        if changed:
            try:
                self._save(state)
            except OSError:
                self._fallback_state = json.loads(json.dumps(state))

    def _find_turn(self, active: dict[str, Any], turn_id: str | None) -> dict[str, Any] | None:
        turn = active.get("turn") or {}
        if turn_id is None or turn.get("turn_id") == turn_id:
            return turn
        last = active.get("last_turn") or {}
        if last.get("turn_id") == turn_id:
            return last
        for record in active.get("recent_turns") or []:
            if record.get("turn_id") == turn_id:
                return record
        for record in (active.get("client_turns") or {}).values():
            if record.get("turn_id") == turn_id:
                return record
        return None

    def _wait_turn(
        self,
        session_id: str,
        timeout_seconds: int,
        turn_id: str | None = None,
        entry_deadline: float | None = None,
    ) -> dict[str, Any]:
        """지정한 턴이 끝나거나 제한 시간이 지날 때까지 기다린다.

        다른 턴으로 교체됐으면 그 턴의 답을 자기 결과로 받지 않는다.
        """
        deadline = self.monotonic() + min(timeout_seconds, TOTAL_BUDGET_SECONDS)
        if entry_deadline is not None:
            deadline = min(deadline, entry_deadline)
        with self.cond:
            while True:
                state = self._load()
                invalid, agent, active = self._validate_session(state, session_id)
                if invalid:
                    return invalid
                self._expire_pending(state, agent)
                turn = self._find_turn(active, turn_id)
                if turn is None:
                    return {
                        "ok": False,
                        "error": "turn_superseded",
                        "session_id": session_id,
                        "turn_id": turn_id,
                    }
                if turn.get("status") != "pending":
                    return self._turn_result(active, turn)
                remaining = deadline - self.monotonic()
                if remaining <= 0:
                    return self._turn_result(active, turn)
                self.cond.wait(timeout=min(remaining, 1.0))

    def _run_turn(self, agent: str, session_id: str, turn_id: str, messages: list[dict[str, str]], agent_timeout: int) -> None:
        started = self.monotonic()
        try:
            reply = self.caller(agent, messages, agent_timeout)
            status, error = "done", None
        except Exception as err:  # caller 오류는 세션을 죽이지 않고 턴에 기록한다
            reply, status, error = "", "error", str(err)[:200]
        with self.cond:
            try:
                state = self._load()
            except StateCorruptError:
                self.cond.notify_all()
                return
            active = state["sessions"].get(agent)
            turn = (active or {}).get("turn") or {}
            # 세션이 닫혔거나, 다른 턴으로 교체됐거나, 이미 unknown으로
            # 표시된 턴이면 늦은 결과를 버린다.
            if (
                active
                and active.get("session_id") == session_id
                and turn.get("turn_id") == turn_id
                and turn.get("status") == "pending"
            ):
                turn["elapsed_seconds"] = round(self.monotonic() - started, 1)
                if status == "done":
                    turn["status"] = "done"
                    turn["reply"] = reply
                    turn["finished_at"] = _now_iso()
                    active["messages"].append({"role": "assistant", "content": reply})
                    active["received_count"] = int(active.get("received_count", 0)) + 1
                    self._remember_client_turn(active)
                    self._remember_recent_turn(active)
                else:
                    self._mark_turn_failed(active, "error", error or "caller error")
                active["last_turn"] = dict(turn)
                active["last_activity_at"] = _now_iso()
                try:
                    self._save(state)
                except OSError:
                    # 파일에 못 써도 메모리 상태로 세션을 이어간다.
                    self._fallback_state = json.loads(json.dumps(state))
            self.cond.notify_all()

    # 입력 검증
    @staticmethod
    def _validate_arguments(
        arguments: dict[str, Any], allowed: set[str]
    ) -> dict[str, Any] | None:
        unknown = [k for k in arguments if k not in allowed]
        if unknown:
            return {"ok": False, "error": f"unknown_arguments: {', '.join(sorted(unknown))}"}
        for key in ("topic", "message", "client_turn_id", "session_id", "agent"):
            if key in arguments and arguments[key] is not None:
                if not isinstance(arguments[key], str):
                    return {"ok": False, "error": f"invalid_type: {key} must be string"}
        if "timeout_seconds" in arguments and arguments["timeout_seconds"] is not None:
            value = arguments["timeout_seconds"]
            if isinstance(value, bool) or not isinstance(value, int):
                return {"ok": False, "error": "invalid_type: timeout_seconds must be integer"}
        if "force" in arguments and not isinstance(arguments["force"], bool):
            return {"ok": False, "error": "invalid_type: force must be boolean"}
        return None

    # 도구 구현
    def open(self, arguments: dict[str, Any], fixed_agent: str | None = None) -> dict[str, Any]:
        allowed = {"topic"} if fixed_agent else {"agent", "topic"}
        invalid_args = self._validate_arguments(arguments, allowed)
        if invalid_args:
            return invalid_args
        agent = fixed_agent or (arguments.get("agent") or "").strip()
        if not agent:
            return {"ok": False, "error": "agent is required"}
        if len(agent) > 64:
            return {"ok": False, "error": "agent name too long"}
        topic = (arguments.get("topic") or "").strip()
        if len(topic) > MAX_MESSAGE_CHARS:
            return {"ok": False, "error": "topic too long"}
        with self.cond:
            state = self._load()
            self._expire_pending(state)
            existing = state["sessions"].get(agent)
            if existing:
                return {
                    "ok": False,
                    "error": "session_already_open",
                    "agent": agent,
                    "session_id": existing.get("session_id"),
                    "topic": existing.get("topic"),
                    "started_at": existing.get("started_at"),
                }
            try:
                agents = self._agents()
            except Exception:
                return {"ok": False, "error": "agent_list_unavailable"}
            if agent not in agents:
                return {
                    "ok": False,
                    "error": "agent_not_allowed",
                    "agent": agent,
                    "allowed_agents": sorted(agents),
                }
            if len(state["sessions"]) >= MAX_SESSIONS:
                return {
                    "ok": False,
                    "error": "session_limit",
                    "open_sessions": {
                        name: sess.get("session_id")
                        for name, sess in sorted(state["sessions"].items())
                    },
                }
            session_id = uuid.uuid4().hex[:16]
            started_at = _now_iso()
            messages: list[dict[str, Any]] = []
            if topic:
                messages.append(
                    {
                        "role": "system",
                        "content": f"[Muse↔{agent} half-duplex 세션 {session_id}] 주제: {topic}",
                    }
                )
            state["sessions"][agent] = {
                "agent": agent,
                "session_id": session_id,
                "topic": topic,
                "started_at": started_at,
                "last_activity_at": started_at,
                "messages": messages,
                "sent_count": 0,
                "received_count": 0,
                "turn": None,
                "last_turn": None,
                "client_turns": {},
                "recent_turns": [],
            }
            self._save(state)
            return {
                "ok": True,
                "agent": agent,
                "session_id": session_id,
                "topic": topic,
                "started_at": started_at,
                "status": "open",
            }

    def send(self, arguments: dict[str, Any], fixed_agent: str | None = None) -> dict[str, Any]:
        entry_deadline = self.monotonic() + TOTAL_BUDGET_SECONDS
        invalid_args = self._validate_arguments(
            arguments, {"session_id", "message", "client_turn_id", "timeout_seconds"}
        )
        if invalid_args:
            return invalid_args
        message = arguments.get("message") or ""
        if not message.strip():
            return {"ok": False, "error": "message is empty"}
        if len(message) > MAX_MESSAGE_CHARS:
            return {"ok": False, "error": f"message exceeds {MAX_MESSAGE_CHARS} chars"}
        client_turn_id = (arguments.get("client_turn_id") or "").strip()
        if len(client_turn_id) > 128:
            return {"ok": False, "error": "client_turn_id too long"}
        timeout_seconds = _clamp_int(
            arguments.get("timeout_seconds"), DEFAULT_TIMEOUT_SECONDS, 0, MAX_TIMEOUT_SECONDS
        )
        session_id = arguments.get("session_id")
        message_hash = hashlib.sha256(message.encode("utf-8")).hexdigest()
        with self.cond:
            state = self._load()
            invalid, agent, active = self._validate_session(state, session_id)
            if invalid:
                return invalid
            self._expire_pending(state, agent)
            if fixed_agent and agent != fixed_agent:
                return {"ok": False, "error": "session_agent_mismatch", "agent": agent}
            # 멱등 키 재시도는 재전송 없이 그 턴의 상태를 돌려준다.
            # 같은 키에 다른 메시지는 충돌로 거부한다.
            if client_turn_id:
                record = (active.get("client_turns") or {}).get(client_turn_id)
                current = active.get("turn") or {}
                if current.get("client_turn_id") == client_turn_id:
                    record = current
                if record is not None:
                    if record.get("message_hash") != message_hash:
                        return {
                            "ok": False,
                            "error": "client_turn_id_conflict",
                            "session_id": session_id,
                            "turn_id": record.get("turn_id"),
                        }
                    wait_turn_id = record.get("turn_id")
                    return self._wait_turn_locked(
                        session_id, timeout_seconds, wait_turn_id, entry_deadline
                    )
            # 전송 시점에 허용 목록을 다시 검사한다 (비활성화 우회 방지).
            try:
                agents_now = self._agents()
            except Exception:
                return {"ok": False, "error": "agent_list_unavailable"}
            if agent not in agents_now:
                return {"ok": False, "error": "agent_not_allowed", "agent": agent}
            turn = active.get("turn") or {}
            if turn.get("status") == "pending":
                return {
                    "ok": False,
                    "error": "turn_in_progress",
                    "session_id": session_id,
                    "turn_id": turn.get("turn_id"),
                    "status": "pending",
                }
            live_messages = [m for m in active.get("messages") or [] if not m.get("failed")]
            if len(live_messages) + 2 > MAX_MESSAGES:
                return {"ok": False, "error": "session_message_limit", "session_id": session_id}
            turn_id = uuid.uuid4().hex[:12]
            active["messages"].append(
                {"role": "user", "content": message, "turn_id": turn_id}
            )
            active["sent_count"] = int(active.get("sent_count", 0)) + 1
            active["last_activity_at"] = _now_iso()
            agent_timeout = agents_now[agent]
            active["turn"] = {
                "turn_id": turn_id,
                "client_turn_id": client_turn_id or None,
                "message_hash": message_hash,
                "status": "pending",
                "started_at": _now_iso(),
                "started_monotonic": self.monotonic(),
                "expiry_seconds": agent_timeout + CALLER_TIMEOUT_MARGIN_SECONDS + 60,
            }
            if client_turn_id:
                self._remember_client_turn(active)
            snapshot = [
                {"role": m["role"], "content": m["content"]}
                for m in active["messages"]
                if not m.get("failed")
            ]
            # 전송 전에 상태를 먼저 저장한다. 프로세스가 죽어도
            # 재시도가 같은 메시지를 다시 보내지 않는다.
            self._save(state)
            worker = threading.Thread(
                target=self._run_turn,
                args=(agent, session_id, turn_id, snapshot, agent_timeout),
                daemon=True,
            )
            try:
                worker.start()
            except RuntimeError as err:
                self._mark_turn_failed(active, "error", f"worker start failed: {err}")
                active["last_turn"] = dict(active["turn"])
                try:
                    self._save(state)
                except OSError:
                    self._fallback_state = json.loads(json.dumps(state))
                return self._turn_result(active)
        return self._wait_turn(session_id, timeout_seconds, turn_id, entry_deadline)

    def _wait_turn_locked(
        self,
        session_id: str,
        timeout_seconds: int,
        turn_id: str | None,
        entry_deadline: float,
    ) -> dict[str, Any]:
        # cond를 잡은 채 호출된다. _wait_turn이 같은 cond를 다시 잡으므로
        # 재진입 가능한 RLock 기반 Condition이어야 한다.
        return self._wait_turn(session_id, timeout_seconds, turn_id, entry_deadline)

    def read(self, arguments: dict[str, Any], fixed_agent: str | None = None) -> dict[str, Any]:
        entry_deadline = self.monotonic() + TOTAL_BUDGET_SECONDS
        invalid_args = self._validate_arguments(
            arguments, {"session_id", "timeout_seconds"}
        )
        if invalid_args:
            return invalid_args
        timeout_seconds = _clamp_int(
            arguments.get("timeout_seconds"), DEFAULT_TIMEOUT_SECONDS, 0, MAX_TIMEOUT_SECONDS
        )
        session_id = arguments.get("session_id")
        with self.cond:
            state = self._load()
            invalid, agent, active = self._validate_session(state, session_id)
            if invalid:
                return invalid
            self._expire_pending(state, agent)
            if fixed_agent and agent != fixed_agent:
                return {"ok": False, "error": "session_agent_mismatch", "agent": agent}
            turn = active.get("turn")
            if not turn:
                return {
                    "ok": True,
                    "agent": agent,
                    "session_id": session_id,
                    "status": "open",
                    "timed_out": False,
                    "sent_count": active.get("sent_count", 0),
                    "received_count": active.get("received_count", 0),
                }
            turn_id = turn.get("turn_id")
        return self._wait_turn(session_id, timeout_seconds, turn_id, entry_deadline)

    def close(self, arguments: dict[str, Any], fixed_agent: str | None = None) -> dict[str, Any]:
        invalid_args = self._validate_arguments(arguments, {"session_id", "force"})
        if invalid_args:
            return invalid_args
        session_id = arguments.get("session_id")
        force = bool(arguments.get("force"))
        with self.cond:
            state = self._load()
            invalid, agent, active = self._validate_session(state, session_id)
            if invalid:
                return invalid
            self._expire_pending(state, agent)
            if fixed_agent and agent != fixed_agent:
                return {"ok": False, "error": "session_agent_mismatch", "agent": agent}
            turn = active.get("turn") or {}
            if turn.get("status") == "pending" and not force:
                return {
                    "ok": False,
                    "error": "turn_in_progress",
                    "session_id": session_id,
                    "turn_id": turn.get("turn_id"),
                    "status": "pending",
                }
            closed_ids = list(state.get("closed_ids", []))
            closed_ids.append(session_id)
            state["closed_ids"] = closed_ids[-MAX_CLOSED_IDS:]
            state["sessions"].pop(agent, None)
            self._save(state)
            self.cond.notify_all()
            return {
                "ok": True,
                "agent": agent,
                "session_id": session_id,
                "closed": True,
                "forced": force and turn.get("status") == "pending",
                "sent_count": active.get("sent_count", 0),
                "received_count": active.get("received_count", 0),
                "started_at": active.get("started_at"),
                "closed_at": _now_iso(),
            }

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            arguments = {}
        try:
            if name == "agent_chat_open":
                return self.open(arguments)
            if name == "hermes_chat_open":
                return self.open(arguments, fixed_agent="hermes")
            if name == "agent_chat_send":
                return self.send(arguments)
            if name == "hermes_chat_send":
                return self.send(arguments, fixed_agent="hermes")
            if name == "agent_chat_read":
                return self.read(arguments)
            if name == "hermes_chat_read":
                return self.read(arguments, fixed_agent="hermes")
            if name == "agent_chat_close":
                return self.close(arguments)
            if name == "hermes_chat_close":
                return self.close(arguments, fixed_agent="hermes")
        except StateCorruptError as err:
            return {"ok": False, "error": "state_corrupt", "detail": str(err)[:200]}
        except OSError as err:
            return {"ok": False, "error": "state_io_error", "detail": str(err)[:200]}
        return {"ok": False, "error": f"unknown tool: {name}"}


# 하위호환 이름
HermesSessionManager = AgentSessionManager
