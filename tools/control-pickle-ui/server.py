#!/usr/bin/env python3
"""피클 Windows 앱 UI 자동화 MCP 서버 (stdio, 의존성 없음).

로컬 에이전트가 pickle_status / pickle_read / pickle_send 도구로
desktop 피클 앱을 조작한다. 실제 UI 조작은 사용자 세션에서 도는
control_pickle_ui.ps1 워커가 맡고, 이 서버는 예약 작업으로 워커를 깨워
요청/결과 JSON 파일로 주고받는다.

주의: 창을 앞으로 가져오고 클립보드를 덮는다. 사용자가 desktop을
쓰는 중에는 호출하지 말 것. 사용량 한도(매일 04:00 KST 충전) 중에는
pickle_send가 quota_limited 오류를 돌려준다.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKER = HERE / "control_pickle_ui.ps1"
TASK_NAME = "control-pickle-ui worker"
STATE_DIR = Path(tempfile.gettempdir()) / "control-pickle-ui"
TIMEOUT_SECONDS = 90

TOOLS = [
    {
        "name": "pickle_status",
        "description": "피클 앱 실행 여부와 사용량 한도(전송 가능 여부)를 확인한다.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "pickle_read",
        "description": "피클 앱 채팅의 최근 메시지를 읽는다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "count": {"type": "integer", "description": "읽을 메시지 수 (기본 10)"}
            },
        },
    },
    {
        "name": "pickle_send",
        "description": "피클 앱에 메시지를 보내고 채팅에 떴는지 확인한다. "
        "사용량 한도 중에는 quota_limited 오류를 돌려준다. "
        "창 포커스와 클립보드를 건드리므로 사용자가 desktop을 쓰는 중에는 쓰지 말 것.",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "보낼 메시지"}},
            "required": ["text"],
        },
    },
]


def run_worker(action, text=None, count=None):
    """예약 작업으로 워커를 실행하고 결과 dict를 돌려준다."""
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex
    request_file = STATE_DIR / f"req-{token}.json"
    result_file = STATE_DIR / f"res-{token}.json"
    request = {"action": action, "result_file": str(result_file)}
    if text is not None:
        request["text"] = text
    if count is not None:
        request["count"] = count
    request_file.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")

    ensure_task(request_file)
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command",
         f"Start-ScheduledTask -TaskName '{TASK_NAME}'"],
        capture_output=True, timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    deadline = time.time() + TIMEOUT_SECONDS
    while time.time() < deadline:
        if result_file.exists():
            try:
                return json.loads(result_file.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
        time.sleep(0.5)
    return {"ok": False, "action": action, "error": "worker timeout"}


def ensure_task(request_file):
    """워커 예약 작업을 이번 요청 파일로 갱신한다 (없으면 만든다)."""
    ps = (
        f"$a = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "
        f"'--headless powershell.exe -NoProfile -ExecutionPolicy Bypass "
        f"-File \"{WORKER}\" -RequestFile \"{request_file}\"'; "
        f"$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive; "
        f"Register-ScheduledTask -TaskName '{TASK_NAME}' -Action $a -Principal $p -Force | Out-Null"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", ps],
        capture_output=True, timeout=30,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def call_tool(name, arguments):
    if name == "pickle_status":
        return run_worker("status")
    if name == "pickle_read":
        return run_worker("read", count=arguments.get("count", 10))
    if name == "pickle_send":
        text = arguments.get("text", "").strip()
        if not text:
            return {"ok": False, "error": "text is empty"}
        return run_worker("send", text=text)
    return {"ok": False, "error": f"unknown tool: {name}"}


def handle(request):
    method = request.get("method", "")
    req_id = request.get("id")
    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "control-pickle-ui", "version": "1.0.0"},
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = request.get("params", {})
        result = call_tool(params.get("name", ""), params.get("arguments", {}))
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {
                "content": [{
                    "type": "text",
                    "text": json.dumps(result, ensure_ascii=False),
                }],
                "isError": not result.get("ok", False),
            },
        }
    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0", "id": req_id,
        "error": {"code": -32601, "message": f"method not found: {method}"},
    }


def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(request)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
