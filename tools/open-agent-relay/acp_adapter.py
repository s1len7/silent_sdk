"""ACP(Agent Client Protocol) stdio JSON-RPC 어댑터 뼈대.

`hermes acp`처럼 양방향 JSON-RPC(initialize, session/new, session/prompt,
session/request_permission)를 지원하는 CLI를 OpenAgentRelay 공통 승인 게이트
(`ApprovalStore` + `ToolPolicy`)에 연결한다.
"""

from __future__ import annotations

import json
import uuid

from approvals import ApprovalStore


class AcpProtocolError(Exception):
    """ACP JSON-RPC 메시지 처리 실패."""


def handle_permission_request(
    *,
    approvals: ApprovalStore,
    run_id: str,
    model: str,
    params: dict,
    timeout_sec: float | None = None,
) -> dict:
    """ACP `session/request_permission` 요청을 ApprovalStore에 연결한다.

    반환 형식은 ACP `RequestPermissionResponse`:
      {"outcome": {"outcome": "selected", "optionId": "allow_once" | "reject_once"}}
    """
    tool_call = params.get("toolCall") if isinstance(params.get("toolCall"), dict) else {}
    tool = str(tool_call.get("kind") or tool_call.get("name") or "unknown")
    target = str(tool_call.get("title") or tool_call.get("target") or "")
    locations = tool_call.get("locations")
    if not target and isinstance(locations, list) and locations:
        first = locations[0]
        if isinstance(first, dict) and first.get("path"):
            target = str(first["path"])
    summary = str(params.get("summary") or f"{tool} {target}".strip())

    verdict = approvals.policy.evaluate(tool, target)
    if verdict == "allow":
        return {"outcome": {"outcome": "selected", "optionId": "allow_once"}}
    if verdict == "deny":
        return {"outcome": {"outcome": "selected", "optionId": "reject_once"}}

    record = approvals.create(
        run_id=run_id,
        model=model,
        tool=tool,
        target=target,
        summary=summary,
    )
    resolved = approvals.wait_for_decision(record.id, timeout_sec=timeout_sec)
    option_id = "allow_once" if resolved.status == "allowed" else "reject_once"
    return {
        "outcome": {"outcome": "selected", "optionId": option_id},
        "approval_id": record.id,
        "approval_status": resolved.status,
    }


class AcpClientSession:
    """테스트 가능하도록 라인 단위 입출력 콜백으로 분리한 ACP JSON-RPC 세션."""

    def __init__(self, *, send_line, recv_line, approvals: ApprovalStore, model: str = "hermes"):
        self._send_line = send_line
        self._recv_line = recv_line
        self._approvals = approvals
        self._model = model
        self._next_id = 1

    def _send(self, payload: dict) -> None:
        self._send_line(json.dumps(payload, ensure_ascii=False))

    def _request(self, method: str, params: dict, *, run_id: str) -> dict:
        req_id = self._next_id
        self._next_id += 1
        self._send({"jsonrpc": "2.0", "id": req_id, "method": method, "params": params})
        while True:
            raw = self._recv_line()
            if not raw:
                raise AcpProtocolError(f"ACP stream closed while waiting for {method}.")
            msg = json.loads(raw)
            if msg.get("method") == "session/request_permission" and "id" in msg:
                result = handle_permission_request(
                    approvals=self._approvals,
                    run_id=run_id,
                    model=self._model,
                    params=msg.get("params") or {},
                )
                self._send({"jsonrpc": "2.0", "id": msg["id"], "result": result})
                continue
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise AcpProtocolError(str(msg["error"]))
                return msg.get("result") or {}

    def prompt(self, text: str, *, cwd: str = ".", run_id: str | None = None) -> str:
        effective_run = run_id or f"run_{uuid.uuid4().hex[:12]}"
        self._request(
            "initialize",
            {"protocolVersion": 1, "clientCapabilities": {}},
            run_id=effective_run,
        )
        session = self._request(
            "session/new",
            {"cwd": cwd, "mcpServers": []},
            run_id=effective_run,
        )
        session_id = session.get("sessionId")
        if not session_id:
            raise AcpProtocolError("session/new did not return sessionId.")
        result = self._request(
            "session/prompt",
            {"sessionId": session_id, "prompt": [{"type": "text", "text": text}]},
            run_id=effective_run,
        )
        return str(result.get("text") or result.get("stopReason") or "")
