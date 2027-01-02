"""ACP(Agent Client Protocol) stdio JSON-RPC 어댑터 뼈대.

`hermes acp`처럼 양방향 JSON-RPC(initialize, session/new, session/prompt,
session/request_permission)를 지원하는 CLI를 agent-bridge 공통 승인 게이트
(`ApprovalStore` + `ToolPolicy`)에 연결한다.
"""

from __future__ import annotations

import collections
import json
import os
import queue
import signal
import subprocess
import threading
import time
import uuid

from approvals import ApprovalStore


WINDOWS_CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STDERR_TAIL_LINES = 20
# /v1/runs 레코드 보존 상한: 오래된 완료·실패 기록부터 정리한다.
RUN_HISTORY_LIMIT = 100


class AcpProtocolError(Exception):
    """ACP JSON-RPC 메시지 처리 실패."""


def _kill_process_tree(process) -> None:
    """프로세스와 자식 트리를 정리한다(가능하면 트리 단위 강제 종료 후 wait)."""
    if process.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(
                ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                check=False,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.TimeoutExpired):
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            process.kill()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:  # 커널이 아직 거두지 않은 경우는 더 기다리지 않는다
            pass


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
        self._chunks: list[str] = []
        self.last_session_id = ""
        self.agent_capabilities: dict = {}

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
            if msg.get("method") == "session/update":
                update = (msg.get("params") or {}).get("update") or {}
                if update.get("sessionUpdate") == "agent_message_chunk":
                    content = update.get("content") or {}
                    if content.get("type") == "text" and content.get("text"):
                        self._chunks.append(str(content["text"]))
                continue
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
        init = self._request(
            "initialize",
            {"protocolVersion": 1, "clientCapabilities": {}},
            run_id=effective_run,
        )
        self.agent_capabilities = init.get("agentCapabilities") or {}
        session = self._request(
            "session/new",
            {"cwd": cwd, "mcpServers": []},
            run_id=effective_run,
        )
        session_id = session.get("sessionId")
        self.last_session_id = str(session_id or "")
        if not session_id:
            raise AcpProtocolError("session/new did not return sessionId.")
        result = self._request(
            "session/prompt",
            {"sessionId": session_id, "prompt": [{"type": "text", "text": text}]},
            run_id=effective_run,
        )
        return "".join(self._chunks) or str(result.get("text") or "")


class AcpSubprocessAdapter:
    """실제 ACP 서버 프로세스(`hermes acp` 등)를 헤드리스로 기동해 실행하는 어댑터."""

    def __init__(self, command: list[str] | tuple[str, ...], approvals: ApprovalStore, model: str = "hermes"):
        if not command:
            raise ValueError("ACP command must be non-empty.")
        self.command = [str(part) for part in command]
        self.approvals = approvals
        self.model = model

    def run_prompt(self, text: str, *, cwd: str = ".", run_id: str | None = None, timeout_sec: float = 300.0) -> str:
        effective_run = run_id or f"run_{uuid.uuid4().hex[:12]}"
        popen_kwargs = {
            "cwd": cwd,
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "text": True,
            "encoding": "utf-8",
            "errors": "replace",
            "bufsize": 1,
        }
        if os.name == "nt":
            if WINDOWS_CREATE_NO_WINDOW:
                popen_kwargs["creationflags"] = WINDOWS_CREATE_NO_WINDOW | getattr(
                    subprocess, "CREATE_NEW_PROCESS_GROUP", 0
                )
        else:
            popen_kwargs["start_new_session"] = True
        proc = subprocess.Popen(self.command, **popen_kwargs)
        lines: queue.Queue = queue.Queue()
        stderr_tail: collections.deque[str] = collections.deque(maxlen=STDERR_TAIL_LINES)

        def read_stdout() -> None:
            stream = proc.stdout
            try:
                if stream is not None:
                    for line in stream:
                        lines.put(line)
            except Exception as exc:  # 리더 실패는 대기 중인 호출에 그대로 전달한다
                lines.put(exc)
            finally:
                lines.put(None)

        def drain_stderr() -> None:
            stream = proc.stderr
            if stream is None:
                return
            try:
                for line in stream:
                    stderr_tail.append(line.rstrip("\r\n")[:500])
            except (OSError, ValueError):
                pass  # 프로세스 종료 중 파이프가 닫히며 생기는 읽기 오류

        readers = [
            threading.Thread(target=read_stdout, daemon=True, name="acp-stdout"),
            # stderr를 계속 비워 파이프 버퍼가 차서 자식이 멈추는 교착을 막는다(마지막 N줄만 보관).
            threading.Thread(target=drain_stderr, daemon=True, name="acp-stderr"),
        ]
        for reader in readers:
            reader.start()
        deadline = (
            time.monotonic() + float(timeout_sec)
            if timeout_sec and timeout_sec > 0
            else None
        )

        def timeout_message() -> str:
            tail = " | ".join(line for line in list(stderr_tail)[-5:] if line)
            suffix = f" (stderr tail: {tail})" if tail else ""
            return f"ACP command timed out after {timeout_sec:g}s.{suffix}"

        try:
            assert proc.stdin is not None and proc.stdout is not None

            def send_line(line: str) -> None:
                proc.stdin.write(line + "\n")
                proc.stdin.flush()

            def recv_line() -> str:
                if deadline is None:
                    item = lines.get()
                else:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError(timeout_message())
                    try:
                        item = lines.get(timeout=remaining)
                    except queue.Empty:
                        raise TimeoutError(timeout_message()) from None
                if item is None:
                    return ""
                if isinstance(item, Exception):
                    raise AcpProtocolError(
                        f"ACP stdout read failed: {type(item).__name__}: {item}"
                    )
                return item

            session = AcpClientSession(
                send_line=send_line,
                recv_line=recv_line,
                approvals=self.approvals,
                model=self.model,
            )
            return session.prompt(text, cwd=cwd, run_id=effective_run)
        finally:
            try:
                if proc.stdin:
                    proc.stdin.close()
            except (OSError, ValueError):  # 이미 닫힌 stdin 정리 실패는 무시
                pass
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    _kill_process_tree(proc)
            for reader in readers:
                reader.join(timeout=1.0)
            for stream in (proc.stdout, proc.stderr):
                try:
                    if stream:
                        stream.close()
                except (OSError, ValueError):  # 프로세스 종료 뒤 닫힌 파이프 정리 실패는 무시
                    pass


class RunStore:
    """비동기 실행(`/v1/runs`) 상태 저장소."""

    def __init__(self, approvals: ApprovalStore, *, history_limit: int = RUN_HISTORY_LIMIT):
        self._approvals = approvals
        self._lock = threading.Lock()
        self._runs: dict[str, dict] = {}
        self._history_limit = max(1, int(history_limit))

    def _prune_locked(self) -> None:
        overflow = len(self._runs) - self._history_limit
        if overflow <= 0:
            return
        finished = [rec for rec in self._runs.values() if rec["status"] != "running"]
        finished.sort(key=lambda rec: rec.get("finished_at") or rec.get("created_at") or 0.0)
        for rec in finished[:overflow]:
            self._runs.pop(rec["run_id"], None)

    def start(self, *, adapter: AcpSubprocessAdapter, model: str, prompt: str, cwd: str = ".") -> dict:
        run_id = f"run_{uuid.uuid4().hex[:12]}"
        record = {
            "run_id": run_id,
            "model": model,
            "status": "running",
            "result": None,
            "error": None,
            "created_at": time.time(),
            "finished_at": None,
        }
        with self._lock:
            self._runs[run_id] = record
            self._prune_locked()

        def worker():
            try:
                output = adapter.run_prompt(prompt, cwd=cwd, run_id=run_id)
                with self._lock:
                    record["status"] = "completed"
                    record["result"] = output
                    record["finished_at"] = time.time()
                    self._prune_locked()
            except Exception as exc:
                with self._lock:
                    record["status"] = "failed"
                    record["error"] = f"{type(exc).__name__}: {exc}"
                    record["finished_at"] = time.time()
                    self._prune_locked()

        threading.Thread(target=worker, daemon=True).start()
        return self.get(run_id)

    def get(self, run_id: str) -> dict | None:
        with self._lock:
            rec = self._runs.get(run_id)
            if rec is None:
                return None
            pending = [
                item
                for item in self._approvals.list_approvals(status="pending")
                if item.get("run_id") == run_id
            ]
            status = "waiting_approval" if rec["status"] == "running" and pending else rec["status"]
            return {
                "run_id": rec["run_id"],
                "model": rec["model"],
                "status": status,
                "result": rec["result"],
                "error": rec["error"],
                "pending_approvals": pending,
            }
