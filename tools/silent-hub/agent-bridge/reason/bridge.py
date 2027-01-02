"""Reason Network <-> agent-bridge(duckapi) 브리지.

DuckChat은 MCP를 직접 쓰지 못하므로, 이 프로세스가 로컬 reason-network
MCP 서버에 세션으로 붙어 수신함을 확인하고, 받은 메시지를 릴레이의
duckapi 모델로 넘긴 뒤 답을 Reason으로 돌려보낸다.
"""
# silent-log-exception: CLI stdout output is the interface, not a log record

from __future__ import annotations

import collections
import json
import os
from pathlib import Path
import queue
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
    "mcp_call_timeout_seconds": 30,
    "relay_timeout_seconds": 600,
}
# device-and-setup.md §5: 자동 재시작은 1s → 5s → 30s 백오프로 최대 3회,
# 세 번째 재시작도 실패하면 멈추고 오류를 1회 남긴다(예약 작업 재시작에 맡김).
BACKOFF_SECONDS = (1.0, 5.0, 30.0)
MAX_RESTARTS = len(BACKOFF_SECONDS)
STDERR_TAIL_LINES = 20
# terminate 후 이만큼 기다려도 안 끝나면 강제 종료한다.
TERMINATE_GRACE_SECONDS = 3.0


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
    """로컬 reason-network MCP 서버(stdio) 클라이언트.

    - stderr는 데몬 스레드가 계속 비워 파이프 버퍼가 차는 교착을 막는다(마지막 N줄만 보관).
    - stdout은 리더 스레드가 Queue로 넘기고, 요청마다 마감 시간을 두고 기다린다.
    """

    def __init__(self, cfg: dict, call_timeout: float | None = None):
        env = dict(os.environ)
        env["REASON_NETWORK_AGENT"] = str(cfg["agent_name"])
        self.call_timeout = float(
            call_timeout
            if call_timeout is not None
            else cfg.get("mcp_call_timeout_seconds", DEFAULTS["mcp_call_timeout_seconds"])
        )
        self._stderr_tail: collections.deque[str] = collections.deque(maxlen=STDERR_TAIL_LINES)
        self._lines: queue.Queue = queue.Queue()
        self.seq = 0
        self.proc = subprocess.Popen(
            [str(cfg["mcp_exe"]), "mcp"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            cwd=str(cfg["working_directory"]),
        )
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr, daemon=True, name="reason-mcp-stderr"
        )
        self._stderr_thread.start()
        self._stdout_thread = threading.Thread(
            target=self._read_stdout, daemon=True, name="reason-mcp-stdout"
        )
        self._stdout_thread.start()
        try:
            self._call(
                "initialize",
                {
                    "protocolVersion": "2025-06-18",
                    "capabilities": {},
                    "clientInfo": {"name": str(cfg["agent_name"]), "version": "0.1"},
                },
            )
            self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        except Exception:
            self.close()
            raise

    def _drain_stderr(self) -> None:
        stream = self.proc.stderr
        if stream is None:
            return
        try:
            for line in stream:
                self._stderr_tail.append(line.rstrip("\r\n")[:500])
        except (OSError, ValueError):
            pass  # 프로세스 종료 중 파이프가 닫히며 생기는 읽기 오류

    def _read_stdout(self) -> None:
        stream = self.proc.stdout
        try:
            if stream is not None:
                for line in stream:
                    self._lines.put(line)
        except Exception as exc:  # 리더 실패는 대기 중인 호출에 그대로 전달한다
            self._lines.put(exc)
        finally:
            self._lines.put(None)

    def stderr_tail(self, lines: int = 5) -> str:
        tail = list(self._stderr_tail)[-lines:]
        return " | ".join(line for line in tail if line)

    def _error_suffix(self) -> str:
        tail = self.stderr_tail()
        return f" (stderr tail: {tail})" if tail else ""

    def _send(self, obj: dict) -> None:
        if self.proc.stdin is None:
            raise RuntimeError("reason-network MCP stdin is closed")
        self.proc.stdin.write(json.dumps(obj, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _call(self, method: str, params: dict, *, timeout_secs: float | None = None) -> dict:
        self.seq += 1
        request_id = self.seq
        timeout = self.call_timeout if timeout_secs is None else float(timeout_secs)
        self._send({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params})
        deadline = time.monotonic() + max(0.1, timeout)
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(
                    f"reason-network MCP {method} timed out after {timeout:g}s{self._error_suffix()}"
                )
            try:
                item = self._lines.get(timeout=remaining)
            except queue.Empty:
                raise TimeoutError(
                    f"reason-network MCP {method} timed out after {timeout:g}s{self._error_suffix()}"
                ) from None
            if item is None:
                raise RuntimeError(
                    f"reason-network MCP closed the connection{self._error_suffix()}"
                )
            if isinstance(item, Exception):
                raise RuntimeError(
                    f"reason-network MCP stdout read failed: {type(item).__name__}: {item}"
                )
            line = item.strip()
            if not line:
                continue
            try:
                data = json.loads(line)
            except json.JSONDecodeError as exc:
                raise RuntimeError(
                    f"reason-network MCP sent invalid JSON: {exc}{self._error_suffix()}"
                ) from exc
            if not isinstance(data, dict) or data.get("id") != request_id:
                continue  # 서버 알림·다른 응답은 건너뛴다
            if "error" in data:
                raise RuntimeError(f"MCP error: {data['error']}")
            return data.get("result", {})

    def tool(self, name: str, arguments: dict, *, timeout_secs: float | None = None) -> str:
        result = self._call(
            "tools/call",
            {"name": name, "arguments": arguments},
            timeout_secs=timeout_secs,
        )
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
        proc = self.proc
        try:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=TERMINATE_GRACE_SECONDS)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    try:
                        proc.wait(timeout=TERMINATE_GRACE_SECONDS)
                    except subprocess.TimeoutExpired:
                        log_line(
                            TOOL,
                            f"MCP pid {proc.pid} did not exit after kill",
                            stream=sys.stderr,
                        )
        except Exception as exc:  # 종료 실패는 무시하되 로그는 남김
            log_line(TOOL, f"terminate failed: {type(exc).__name__}: {exc}", stream=sys.stderr)
        for thread in (self._stdout_thread, self._stderr_thread):
            thread.join(timeout=1.0)
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if stream is not None:
                    stream.close()
            except (OSError, ValueError):  # 이미 닫힌 파이프 정리 실패는 무시
                pass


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


def run_bridge(
    cfg: dict,
    relay: RelayClient,
    *,
    mcp_factory=ReasonMcp,
    sleep=time.sleep,
    max_restarts: int = MAX_RESTARTS,
) -> int:
    """MCP 세션을 유지하며 수신함을 폴링한다. 실패 시 백오프 후 제한적으로 재시작한다."""
    failures = 0
    wait_secs = int(cfg["wait_secs"])
    call_timeout = float(
        cfg.get("mcp_call_timeout_seconds", DEFAULTS["mcp_call_timeout_seconds"])
    )
    while True:
        mcp = None
        try:
            mcp = mcp_factory(cfg)
            log_line(TOOL, "connected to reason-network MCP")
            while True:
                text = mcp.tool(
                    "check_inbox",
                    {"wait_secs": wait_secs},
                    timeout_secs=wait_secs + call_timeout,
                )
                failures = 0  # 정상 응답을 받으면 실패 횟수를 초기화한다
                for msg in parse_messages(text):
                    handle_message(mcp, relay, cfg, msg)
        except Exception as exc:
            detail = f"{type(exc).__name__}: {exc}"
            if mcp is not None:
                mcp.close()
                mcp = None
            failures += 1
            if failures > max_restarts:
                log_line(
                    TOOL,
                    f"error: {detail}; giving up after {max_restarts} restarts",
                    stream=sys.stderr,
                )
                return 1
            delay = BACKOFF_SECONDS[min(failures - 1, len(BACKOFF_SECONDS) - 1)]
            log_line(
                TOOL,
                f"error: {detail}; restart {failures}/{max_restarts} in {delay:g}s",
                stream=sys.stderr,
            )
            sleep(delay)
        finally:
            if mcp is not None:
                mcp.close()


def main() -> int:
    threading.Thread(target=parent_watchdog, daemon=True).start()
    cfg = load_config()
    relay = relay_client(cfg)
    log_line(TOOL, f"starting model={cfg['model']} relay={cfg['relay_url']}")
    return run_bridge(cfg, relay)


if __name__ == "__main__":
    raise SystemExit(main())
