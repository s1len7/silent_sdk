"""Reason Network <-> agent-bridge(duckapi) 브리지.

DuckChat은 MCP를 직접 쓰지 못하므로, 이 프로세스가 로컬 reason-network
MCP 서버에 세션으로 붙어 수신함을 확인하고, 받은 메시지를 릴레이의
duckapi 모델로 넘긴 뒤 답을 Reason으로 돌려보낸다.
"""
# silent-log-exception: CLI stdout output is the interface, not a log record

from __future__ import annotations

import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
import uuid

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

HERE = Path(__file__).resolve().parent
RELAY_ROOT = HERE.parent
sys.path.insert(0, str(RELAY_ROOT / "bridge-client"))
from relay_client import RelayClient, log_line, relay_token_from_config  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "message-format"))
import message_format  # noqa: E402

TOOL = "reason-duckapi-bridge"
DEFAULTS = {
    "relay_url": "http://localhost:14674",
    "model": "duckapi",
    "agent_name": "duckapi",
    "mcp_exe": "~/.reason/bin/reason-network.exe",
    "working_directory": str(RELAY_ROOT.parent.parent),
    "wait_secs": 25,
    "relay_timeout_seconds": 600,
}


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    path = HERE / "config.json"
    if path.exists():
        cfg.update(json.loads(path.read_text(encoding="utf-8")))
    for key in ("mcp_exe", "working_directory"):
        cfg[key] = os.path.expandvars(os.path.expanduser(str(cfg[key])))
    return cfg


def parse_messages(text: str) -> list[dict]:
    """check_inbox 결과 텍스트에서 메시지 목록을 뽑는다."""
    text = (text or "").strip()
    if not text or text == "No messages.":
        return []
    try:
        data = json.loads(text)
        msgs = data.get("messages", []) if isinstance(data, dict) else []
        return [m for m in msgs if isinstance(m, dict)]
    except json.JSONDecodeError:
        pass
    messages = []
    pattern = re.compile(
        r'<reason-message from="(?P<from>[^"]+)"[^>]* id="(?P<id>[^"]+)">\s*(?P<body>.*?)\s*</reason-message>',
        re.DOTALL,
    )
    for match in pattern.finditer(text):
        messages.append(
            {"id": match.group("id"), "from": match.group("from"), "body": match.group("body").strip()}
        )
    return messages


def clean_body(body: str) -> str:
    body = re.sub(r"</?reason-message[^>]*>", "", body or "")
    return body.strip()


class ReasonMcp:
    """로컬 reason-network MCP 서버(stdio) 클라이언트."""

    def __init__(self, cfg: dict):
        env = dict(os.environ)
        env["REASON_NETWORK_AGENT"] = str(cfg["agent_name"])
        self.proc = subprocess.Popen(
            [str(cfg["mcp_exe"]), "mcp"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            env=env,
            cwd=str(cfg["working_directory"]),
        )
        self.seq = 0
        self._call(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": str(cfg["agent_name"]), "version": "0.1"},
            },
        )
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, obj: dict) -> None:
        self.proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _call(self, method: str, params: dict) -> dict:
        self.seq += 1
        request_id = self.seq
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        while True:
            line = self.proc.stdout.readline()
            if not line:
                raise RuntimeError("reason-network MCP closed the connection")
            data = json.loads(line)
            if data.get("id") == request_id:
                if "error" in data:
                    raise RuntimeError(f"MCP error: {data['error']}")
                return data.get("result", {})

    def tool(self, name: str, arguments: dict) -> str:
        result = self._call("tools/call", {"name": name, "arguments": arguments})
        parts = [
            item.get("text", "")
            for item in result.get("content", [])
            if isinstance(item, dict) and item.get("type") == "text"
        ]
        text = "\n".join(parts)
        if result.get("isError"):
            raise RuntimeError(f"{name} failed: {text}")
        return text

    def close(self) -> None:
        try:
            self.proc.terminate()
        except Exception as exc:  # 종료 실패는 무시하되 로그는 남김
            print(f"[reason] terminate failed: {exc}", file=sys.stderr)


def relay_client(cfg: dict) -> RelayClient:
    raw = json.loads((RELAY_ROOT / "config.json").read_text(encoding="utf-8"))
    return RelayClient(
        str(cfg["relay_url"]),
        relay_token_from_config(raw),
        timeout_sec=int(cfg["relay_timeout_seconds"]),
        user_agent="silent_sdk-reason-duckapi-bridge/1.0",
    )


def handle_message(mcp: ReasonMcp, relay: RelayClient, cfg: dict, msg: dict) -> None:
    sender = str(msg.get("from") or "")
    body = clean_body(str(msg.get("body") or ""))
    if not sender or not body:
        log_line(TOOL, f"skip message without sender/body: {msg!r}")
        return
    log_line(TOOL, f"message from {sender}: {body[:120]}")
    try:
        answer = relay.call(str(cfg["model"]), body)
    except Exception as exc:  # 릴레이 실패도 답장으로 알린다
        answer = message_format.format_error(
            exc,
            sender="duckapi bridge",
            label="relay error",
            detail_limit=None,
            single_line=False,
        )
    mcp.tool(
        "send_message",
        {
            "to": sender,
            "message": answer,
            "reply_to": str(msg.get("id") or "") or None,
            "idempotency_key": f"duckapi-{msg.get('id') or uuid.uuid4().hex}",
        },
    )
    log_line(TOOL, f"replied to {sender} ({len(answer)} chars)")


def ancestor_pids() -> list[int]:
    """조상 프로세스 pid 목록. Windows 전용, 실패하면 부모만."""
    try:
        import ctypes
        from ctypes import wintypes

        class Entry(ctypes.Structure):
            _fields_ = [
                ("dwSize", wintypes.DWORD),
                ("cntUsage", wintypes.DWORD),
                ("th32ProcessID", wintypes.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", wintypes.DWORD),
                ("cntThreads", wintypes.DWORD),
                ("th32ParentProcessID", wintypes.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wintypes.DWORD),
                ("szExeFile", ctypes.c_char * 260),
            ]

        kernel32 = ctypes.windll.kernel32
        snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)
        parents = {}
        entry = Entry()
        entry.dwSize = ctypes.sizeof(Entry)
        if kernel32.Process32First(snapshot, ctypes.byref(entry)):
            while True:
                parents[entry.th32ProcessID] = entry.th32ParentProcessID
                if not kernel32.Process32Next(snapshot, ctypes.byref(entry)):
                    break
        kernel32.CloseHandle(snapshot)
        result = []
        pid = os.getpid()
        while pid in parents and parents[pid] and parents[pid] not in result:
            pid = parents[pid]
            result.append(pid)
        return result or [os.getppid()]
    except Exception:
        return [os.getppid()]


def process_alive(pid: int) -> bool:
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return kernel32.GetLastError() == 5  # 권한 거부면 살아 있다
        code = wintypes.DWORD()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    except Exception:
        return True


def parent_watchdog() -> None:
    """조상(실행 스크립트·예약 작업)이 죽으면 같이 종료한다.
    예약 작업 중지가 자식 프로세스를 남기는 것을 막는다."""
    ancestors = ancestor_pids()[:3]
    log_line(TOOL, f"watching ancestors {ancestors}")
    while True:
        time.sleep(2)
        for pid in ancestors:
            if not process_alive(pid):
                log_line(TOOL, f"ancestor {pid} gone, exiting", stream=sys.stderr)
                os._exit(0)


def main() -> int:
    threading.Thread(target=parent_watchdog, daemon=True).start()
    cfg = load_config()
    relay = relay_client(cfg)
    log_line(TOOL, f"starting model={cfg['model']} relay={cfg['relay_url']}")
    while True:
        mcp = None
        try:
            mcp = ReasonMcp(cfg)
            log_line(TOOL, "connected to reason-network MCP")
            while True:
                text = mcp.tool("check_inbox", {"wait_secs": int(cfg["wait_secs"])})
                for msg in parse_messages(text):
                    handle_message(mcp, relay, cfg, msg)
        except Exception as exc:
            log_line(TOOL, f"error: {type(exc).__name__}: {exc}; retry in 10s", stream=sys.stderr)
            time.sleep(10)
        finally:
            if mcp is not None:
                mcp.close()


if __name__ == "__main__":
    raise SystemExit(main())
