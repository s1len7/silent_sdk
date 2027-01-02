#!/usr/bin/env python3
"""Pickle 앱과의 세션형 대화 도구 (pickle_chat_open/send/read/close).

TCP처럼 세션을 열고 주고받다가 닫는 방식이다. 실제 UI 조작은
tools/silent-hub/control-chat-ui/backends/legacy_focus.ps1 워커를 예약 작업으로 깨워
수행하고, 이 모듈은
세션 상태(세션 ID, 시작 시각, 워터마크, 주고받은 횟수)만 파일에 보관한다.
한 번에 세션 1개만 허용하고, 닫힌 세션 ID는 재사용할 수 없다.

주의: 전송은 창 포커스와 클립보드를 건드린다. 사용자가 desktop을 쓰는
중에는 호출하지 말 것. 사용량 한도(매일 04:00 KST 충전) 중에는
quota_limited 오류를 돌려준다.
"""

from __future__ import annotations

import difflib
import json
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "silent-log"))
import silent_log  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "message-format"))
import message_format  # noqa: E402

DEFAULT_STATE_PATH = HERE / "chat_session.json"
LOG_DIR = HERE.parents[2] / "tmp" / "logs"
READ_COUNT = 50
# 역방향 프록시가 약 60초에서 끊으므로 도구 호출 전체(상태 확인, 기준선
# 읽기, 전송, 답 폴링)를 하나의 마감 시간 안에 둔다. timeout_seconds는
# 그 예산 안에서 답을 기다리는 시간이다. 답이 늦으면 timed_out=true로
# 돌아오고 pickle_chat_read로 이어 읽는다.
TOTAL_BUDGET_SECONDS = 55
MAX_TIMEOUT_SECONDS = 45
# 제한 시간을 넘긴 워커가 뒤늦게 쓴 결과 파일(본문 포함)을 지우기까지의 시간.
LATE_RESULT_CLEANUP_SECONDS = 90
DEFAULT_TIMEOUT_SECONDS = 30
DEFAULT_POLL_SECONDS = 3
MAX_CLOSED_IDS = 20
# 세션 시작·종료 문구 접두사. config.json의 sender_prefix로 바꿀 수 있다.
DEFAULT_SENDER_PREFIX = message_format.sender_prefix("Muse")

CHAT_TOOLS = [
    {
        "name": "pickle_chat_open",
        "description": "Pickle과 대화 세션을 열고 세션 ID를 돌려준다. 주제를 알리는 첫 메시지를 보내고 답을 기다린다. 한 번에 세션 1개만 허용한다. 창 포커스와 클립보드를 건드리므로 사용자가 desktop을 쓰는 중에는 쓰지 말 것.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {"type": "string", "description": "세션 주제"},
                "timeout_seconds": {"type": "integer", "description": "답 대기 제한 시간 초 (기본 30, 최대 45, 0이면 기다리지 않음). 도구 호출 전체는 55초 안에 끝난다"},
                "poll_seconds": {"type": "integer", "description": "답 확인 간격 초 (기본 3)"},
            },
            "required": ["topic"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pickle_chat_send",
        "description": "열린 세션으로 메시지를 보내고 Pickle 답이 올 때까지 기다렸다가 돌려준다. 제한 시간을 넘기면 세션은 유지된 채 timed_out=true로 돌아온다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "pickle_chat_open이 돌려준 세션 ID"},
                "message": {"type": "string", "description": "보낼 메시지"},
                "timeout_seconds": {"type": "integer", "description": "답 대기 제한 시간 초 (기본 30, 최대 45, 0이면 기다리지 않음). 도구 호출 전체는 55초 안에 끝난다"},
                "poll_seconds": {"type": "integer", "description": "답 확인 간격 초 (기본 3)"},
            },
            "required": ["session_id", "message"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pickle_chat_read",
        "description": "열린 세션에서 워터마크 이후 새로 도착한 메시지만 읽는다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "pickle_chat_open이 돌려준 세션 ID"},
            },
            "required": ["session_id"],
            "additionalProperties": False,
        },
    },
    {
        "name": "pickle_chat_close",
        "description": "종료 메시지를 보내고 세션을 닫는다. 닫힌 세션 ID는 재사용할 수 없다.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "pickle_chat_open이 돌려준 세션 ID"},
                "message": {"type": "string", "description": "종료 메시지 (생략하면 기본 문구)"},
            },
            "required": ["session_id"],
            "additionalProperties": False,
        },
    },
]

CHAT_TOOL_NAMES = {tool["name"] for tool in CHAT_TOOLS}


WORKER_TASK_NAME = "pickle-chat worker"
WORKER_SCRIPT = HERE.parent / "control-chat-ui" / "backends" / "legacy_focus.ps1"
WORKER_DIR = Path(tempfile.gettempdir()) / "pickle-chat"
WORKER_REQUEST = WORKER_DIR / "request.json"
_task_ready = False


def _log_worker(line: str) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        log_path = LOG_DIR / "chat_worker.log"
        silent_log.rotate_if_needed(str(log_path))
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"{_now_iso()} {line}\n")
    except OSError:
        pass


def _run_powershell(command: str, timeout: float = 30) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", command],
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _ensure_worker_task(timeout: float = 10) -> bool:
    """고정 요청 파일을 읽는 워커 예약 작업이 있는지 확인한다.

    브리지 프로세스(Medium 토큰)는 SSH(High)에서 만든 예약 작업을
    수정할 수 없어 요청마다 작업을 다시 등록하는 방식이 통하지 않는다.
    그래서 작업은 고정 요청 파일을 가리키게 한 번만 등록하고, 호출
    때는 작업 시작만 한다. 등록이 필요하면 여기서 시도하고, 권한이
    막히면 False를 돌려준다 (README의 1회 등록 명령 참조).
    """
    global _task_ready
    if _task_ready:
        return True
    WORKER_DIR.mkdir(parents=True, exist_ok=True)
    ps = (
        f"if (Get-ScheduledTask -TaskName '{WORKER_TASK_NAME}' -ErrorAction SilentlyContinue) "
        f"{{ exit 0 }}; "
        f"$a = New-ScheduledTaskAction -Execute 'conhost.exe' -Argument "
        f"'--headless powershell.exe -NoProfile -ExecutionPolicy Bypass "
        f"-File \"{WORKER_SCRIPT}\" -RequestFile \"{WORKER_REQUEST}\"'; "
        f"$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive; "
        f"Register-ScheduledTask -TaskName '{WORKER_TASK_NAME}' -Action $a -Principal $p -Force | Out-Null"
    )
    try:
        proc = _run_powershell(ps, timeout=max(1.0, min(10.0, timeout)))
    except (OSError, subprocess.TimeoutExpired) as err:
        _log_worker(f"ensure task failed: {err}")
        return False
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", "replace").strip()[:300]
        _log_worker(f"ensure task rc={proc.returncode} stderr={stderr}")
        return False
    _task_ready = True
    return True


def _sweep_worker_files(keep: Path | None = None) -> None:
    """이전 호출이 남긴 결과 파일(본문 포함)을 지운다. 본문은 읽지 않는다."""
    try:
        candidates = list(WORKER_DIR.glob("result*.json"))
    except OSError:
        return
    for path in candidates:
        if keep is not None and path == keep:
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def _schedule_late_cleanup(result_file: Path) -> None:
    """제한 시간을 넘긴 워커가 뒤늦게 쓰는 결과 파일을 나중에 지운다."""
    timer = threading.Timer(
        LATE_RESULT_CLEANUP_SECONDS,
        lambda: result_file.unlink(missing_ok=True),
    )
    timer.daemon = True
    timer.start()


def _default_worker(
    action: str,
    text: str | None = None,
    count: int | None = None,
    timeout_seconds: float | None = None,
) -> dict[str, Any]:
    """고정 요청 파일로 워커 예약 작업을 깨우고 결과를 기다린다.

    요청마다 식별자를 넣고 결과 파일도 식별자별로 나눠, 제한 시간을
    넘긴 이전 워커의 낡은 결과가 다음 호출 결과로 섞이지 않게 한다.
    전송(send)은 중복 실행을 막기 위해 다시 깨우지 않는다. 요청·결과
    파일은 본문이 남지 않게 사용 후 지우고, 제한 시간 초과 시에는
    요청 파일을 본문 없는 무효 요청으로 덮어 늦게 시작된 워커가
    같은 전송을 실행하지 못하게 한다.
    """
    if not _ensure_worker_task(timeout_seconds or 10):
        return {"ok": False, "error": "chat worker task not registered"}
    WORKER_DIR.mkdir(parents=True, exist_ok=True)
    request_id = uuid.uuid4().hex
    request_file = WORKER_DIR / "request.json"
    result_file = WORKER_DIR / f"result-{request_id}.json"
    _sweep_worker_files(keep=result_file)
    request: dict[str, Any] = {
        "action": action,
        "request_id": request_id,
        "result_file": str(result_file),
    }
    if text is not None:
        request["text"] = text
    if count is not None:
        request["count"] = count
    request_file.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")
    started = time.monotonic()
    default_timeout = 45 if action == "send" else 20
    timeout = default_timeout if timeout_seconds is None else max(0.0, timeout_seconds)
    timeout = min(timeout, default_timeout)
    try:
        proc = _run_powershell(
            f"Start-ScheduledTask -TaskName '{WORKER_TASK_NAME}'",
            timeout=max(1.0, min(10.0, timeout)),
        )
        if proc.returncode != 0:
            stderr = proc.stderr.decode("utf-8", "replace").strip()[:300]
            _log_worker(f"action={action} start rc={proc.returncode} stderr={stderr}")
            request_file.unlink(missing_ok=True)
            return {"ok": False, "error": "chat worker task start failed"}
    except (OSError, subprocess.TimeoutExpired) as err:
        request_file.unlink(missing_ok=True)
        return {"ok": False, "error": f"chat worker task start failed: {err}"}
    deadline = started + timeout
    restarted = False
    while time.monotonic() < deadline:
        if result_file.exists():
            try:
                result = json.loads(result_file.read_text(encoding="utf-8-sig"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                result = None
            if isinstance(result, dict) and result.get("request_id") == request_id:
                elapsed = time.monotonic() - started
                _log_worker(
                    f"action={action} ok={result.get('ok')} "
                    f"error={result.get('error', '')} elapsed={elapsed:.1f}s"
                )
                result_file.unlink(missing_ok=True)
                request_file.unlink(missing_ok=True)
                return result
        # 이전 워커 인스턴스가 끝나기 전이라 시작이 무시됐을 수 있어 한 번
        # 더 깨운다. 전송은 두 번 실행되면 중복 전송이 되므로 제외한다.
        if (
            action != "send"
            and not restarted
            and time.monotonic() - started > timeout / 2
        ):
            restarted = True
            try:
                _run_powershell(
                    f"Start-ScheduledTask -TaskName '{WORKER_TASK_NAME}'", timeout=5
                )
            except (OSError, subprocess.TimeoutExpired):
                pass
        time.sleep(0.3)
    _log_worker(f"action={action} ok=False error=worker timeout elapsed={timeout:.1f}s")
    # 늦게 시작된 워커가 같은 요청을 실행하지 못하게 본문 없는 무효
    # 요청으로 덮고, 뒤늦게 쓰일 결과 파일은 타이머로 지운다.
    try:
        tombstone = {
            "action": "noop",
            "request_id": uuid.uuid4().hex,
            "result_file": str(WORKER_DIR / "result-noop.json"),
        }
        request_file.write_text(json.dumps(tombstone), encoding="utf-8")
    except OSError:
        pass
    _schedule_late_cleanup(result_file)
    result_file.unlink(missing_ok=True)
    return {"ok": False, "action": action, "error": "worker timeout", "unknown": True}


def new_messages(before: list[str], after: list[str]) -> list[str]:
    """이전 스냅샷 이후 새로 붙은 메시지만 골라낸다.

    읽기는 최근 READ_COUNT개만 돌려주므로 목록이 밀릴 수 있고, 마지막
    행은 스트리밍으로 자랄 수 있다. 행 단위 diff에서 추가·교체된 행만
    새 메시지로 본다.
    """
    if not after:
        return []
    if not before:
        return list(after)
    matcher = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
    fresh: list[str] = []
    for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
        if tag in ("insert", "replace"):
            fresh.extend(after[j1:j2])
    return fresh


def _clamp_int(value: Any, default: int, low: int, high: int) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def _now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class ChatSessionManager:
    """세션 1개를 파일 상태로 관리한다. 워커는 테스트에서 교체할 수 있다."""

    def __init__(
        self,
        state_path: Path = DEFAULT_STATE_PATH,
        worker: Callable[..., dict[str, Any]] = _default_worker,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        sender_prefix: str = DEFAULT_SENDER_PREFIX,
    ) -> None:
        self.state_path = Path(state_path)
        self.worker = worker
        self.sleep = sleep
        self.monotonic = monotonic
        if isinstance(sender_prefix, str) and sender_prefix.strip():
            self.sender_prefix = message_format.sender_prefix(sender_prefix)
        elif isinstance(sender_prefix, str):
            self.sender_prefix = ""
        else:
            self.sender_prefix = DEFAULT_SENDER_PREFIX
        self.lock = threading.Lock()

    # 상태 파일 입출력
    def _load(self) -> dict[str, Any]:
        try:
            data = json.loads(self.state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("active", None)
                data.setdefault("closed_ids", [])
                return data
        except (OSError, json.JSONDecodeError):
            pass
        return {"active": None, "closed_ids": []}

    def _save(self, state: dict[str, Any]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.state_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.state_path)

    # 워커 호출 도우미
    def _remaining(self, deadline: float) -> float:
        return deadline - self.monotonic()

    def _read_messages(
        self, deadline: float
    ) -> tuple[list[str] | None, dict[str, Any] | None]:
        if self._remaining(deadline) <= 0:
            return None, {"ok": False, "error": "budget_exceeded"}
        result = self.worker(
            "read", count=READ_COUNT, timeout_seconds=self._remaining(deadline)
        )
        if not result.get("ok"):
            return None, {"ok": False, "error": result.get("error", "read failed")}
        messages = result.get("messages") or []
        return [str(m) for m in messages], None

    def _check_quota(self, deadline: float) -> dict[str, Any] | None:
        if self._remaining(deadline) <= 0:
            return {"ok": False, "error": "budget_exceeded"}
        result = self.worker("status", timeout_seconds=self._remaining(deadline))
        if not result.get("ok"):
            return {"ok": False, "error": result.get("error", "status failed")}
        if result.get("quota_limited"):
            return {"ok": False, "error": "quota_limited"}
        if not result.get("can_send", True):
            # 입력 요소 미발견 등 한도와 무관한 전송 불가를 quota로 뭉개지 않는다.
            return {
                "ok": False,
                "error": "cannot_send",
                "reason": result.get("reason", ""),
                "has_input": result.get("has_input"),
            }
        return None

    def _send_and_wait(
        self,
        baseline: list[str],
        text: str,
        timeout_seconds: int,
        poll_seconds: int,
        deadline: float,
        before_send: Callable[[], None],
        on_definitive_failure: Callable[[], None],
    ) -> dict[str, Any]:
        """메시지를 보내고 답이 안정될 때까지 기다린다.

        전송 전에 before_send로 세션 상태를 먼저 저장해, 대기 중
        연결이 끊기거나 프로세스가 죽어도 재시도가 같은 메시지를
        다시 보내지 않게 한다. 전송이 확실히 실패한 경우에만
        on_definitive_failure로 되돌리고, 결과 불명(워커 제한 시간
        초과)이면 저장된 상태를 유지한다.
        반환: {sent, unknown, reply, messages(최신 전체), timed_out, error?}
        """
        if self._remaining(deadline) <= 0:
            return {
                "sent": False,
                "unknown": False,
                "reply": [],
                "messages": baseline,
                "timed_out": False,
                "error": "budget_exceeded",
            }
        before_send()
        sent = self.worker(
            "send", text=text, timeout_seconds=self._remaining(deadline)
        )
        if not sent.get("ok"):
            unknown = bool(sent.get("unknown"))
            if not unknown:
                on_definitive_failure()
            return {
                "sent": False,
                "unknown": unknown,
                "reply": [],
                "messages": baseline,
                "timed_out": unknown,
                "error": sent.get("error", "send failed"),
            }
        wait_deadline = min(deadline, self.monotonic() + timeout_seconds)
        latest = baseline
        previous_reply: list[str] | None = None
        while self.monotonic() < wait_deadline:
            messages, error = self._read_messages(wait_deadline)
            if error is None and messages is not None:
                latest = messages
                fresh = new_messages(baseline, latest)
                # 내가 보낸 행은 답에서 뺀다 (첫 일치 1개만)
                reply = list(fresh)
                if text in reply:
                    reply.remove(text)
                if reply and reply == previous_reply:
                    return {
                        "sent": True,
                        "unknown": False,
                        "reply": reply,
                        "messages": latest,
                        "timed_out": False,
                    }
                previous_reply = reply
            remaining_wait = wait_deadline - self.monotonic()
            if remaining_wait <= 0:
                break
            self.sleep(min(poll_seconds, remaining_wait))
        reply = previous_reply or []
        return {
            "sent": True,
            "unknown": False,
            "reply": reply,
            "messages": latest,
            "timed_out": not reply,
        }

    def _validate_session(self, state: dict[str, Any], session_id: Any) -> dict[str, Any] | None:
        if not isinstance(session_id, str) or not session_id:
            return {"ok": False, "error": "session_id is required"}
        if session_id in state.get("closed_ids", []):
            return {"ok": False, "error": "session_closed", "session_id": session_id}
        active = state.get("active")
        if not active or active.get("session_id") != session_id:
            return {"ok": False, "error": "session_not_found", "session_id": session_id}
        return None

    # 도구 구현
    def open(self, arguments: dict[str, Any]) -> dict[str, Any]:
        topic = str(arguments.get("topic") or "").strip()
        if not topic:
            return {"ok": False, "error": "topic is empty"}
        timeout_seconds = _clamp_int(
            arguments.get("timeout_seconds"), DEFAULT_TIMEOUT_SECONDS, 0, MAX_TIMEOUT_SECONDS
        )
        poll_seconds = _clamp_int(arguments.get("poll_seconds"), DEFAULT_POLL_SECONDS, 1, 30)
        deadline = self.monotonic() + TOTAL_BUDGET_SECONDS
        with self.lock:
            state = self._load()
            active = state.get("active")
            if active:
                return {
                    "ok": False,
                    "error": "session_already_open",
                    "session_id": active.get("session_id"),
                    "topic": active.get("topic"),
                    "started_at": active.get("started_at"),
                }
            quota_error = self._check_quota(deadline)
            if quota_error:
                return quota_error
            baseline, error = self._read_messages(deadline)
            if error or baseline is None:
                return error or {"ok": False, "error": "read failed"}
            session_id = uuid.uuid4().hex[:12]
            intro = message_format.add_sender_prefix(
                f"[Pickle 세션 시작 {session_id}] 주제: {topic}. 짧게 답해 주세요.",
                prefix=self.sender_prefix,
            )
            started_at = _now_iso()

            def before_send() -> None:
                state["active"] = {
                    "session_id": session_id,
                    "topic": topic,
                    "started_at": started_at,
                    "last_activity_at": started_at,
                    "watermark": baseline + [intro],
                    "sent_count": 1,
                    "received_count": 0,
                }
                self._save(state)

            def on_failure() -> None:
                state["active"] = None
                self._save(state)

            outcome = self._send_and_wait(
                baseline, intro, timeout_seconds, poll_seconds, deadline,
                before_send, on_failure,
            )
            if not outcome["sent"] and not outcome["unknown"]:
                return {"ok": False, "error": outcome.get("error", "send failed")}
            if outcome["sent"]:
                active = state["active"]
                active["watermark"] = outcome["messages"]
                active["received_count"] = len(outcome["reply"])
                active["last_activity_at"] = _now_iso()
                self._save(state)
            result: dict[str, Any] = {
                "ok": True,
                "session_id": session_id,
                "topic": topic,
                "started_at": started_at,
                "reply": outcome["reply"],
                "timed_out": outcome["timed_out"],
            }
            if outcome["unknown"]:
                # 전송됐는지 알 수 없어 세션을 유지한다. 다시 열면
                # session_already_open으로 막혀 중복 전송을 피한다.
                result["send_unknown"] = True
            return result

    def send(self, arguments: dict[str, Any]) -> dict[str, Any]:
        message = str(arguments.get("message") or "").strip()
        if not message:
            return {"ok": False, "error": "message is empty"}
        timeout_seconds = _clamp_int(
            arguments.get("timeout_seconds"), DEFAULT_TIMEOUT_SECONDS, 0, MAX_TIMEOUT_SECONDS
        )
        poll_seconds = _clamp_int(arguments.get("poll_seconds"), DEFAULT_POLL_SECONDS, 1, 30)
        deadline = self.monotonic() + TOTAL_BUDGET_SECONDS
        with self.lock:
            state = self._load()
            invalid = self._validate_session(state, arguments.get("session_id"))
            if invalid:
                return invalid
            quota_error = self._check_quota(deadline)
            if quota_error:
                return quota_error
            baseline, error = self._read_messages(deadline)
            if error or baseline is None:
                return error or {"ok": False, "error": "read failed"}
            active = state["active"]
            previous = {
                "watermark": active.get("watermark"),
                "sent_count": active.get("sent_count", 0),
                "last_activity_at": active.get("last_activity_at"),
            }

            def before_send() -> None:
                active["watermark"] = baseline + [message]
                active["sent_count"] = int(previous["sent_count"]) + 1
                active["last_activity_at"] = _now_iso()
                self._save(state)

            def on_failure() -> None:
                active.update(previous)
                self._save(state)

            outcome = self._send_and_wait(
                baseline, message, timeout_seconds, poll_seconds, deadline,
                before_send, on_failure,
            )
            if not outcome["sent"] and not outcome["unknown"]:
                return {"ok": False, "error": outcome.get("error", "send failed")}
            if outcome["sent"]:
                active["watermark"] = outcome["messages"]
                active["received_count"] = int(active.get("received_count", 0)) + len(
                    outcome["reply"]
                )
                active["last_activity_at"] = _now_iso()
                self._save(state)
            result: dict[str, Any] = {
                "ok": True,
                "session_id": active["session_id"],
                "reply": outcome["reply"],
                "timed_out": outcome["timed_out"],
                "sent_count": active["sent_count"],
                "received_count": active.get("received_count", 0),
            }
            if outcome["unknown"]:
                result["send_unknown"] = True
            return result

    def read(self, arguments: dict[str, Any]) -> dict[str, Any]:
        deadline = self.monotonic() + TOTAL_BUDGET_SECONDS
        with self.lock:
            state = self._load()
            invalid = self._validate_session(state, arguments.get("session_id"))
            if invalid:
                return invalid
            messages, error = self._read_messages(deadline)
            if error or messages is None:
                return error or {"ok": False, "error": "read failed"}
            active = state["active"]
            fresh = new_messages(list(active.get("watermark") or []), messages)
            active["watermark"] = messages
            active["received_count"] = int(active.get("received_count", 0)) + len(fresh)
            active["last_activity_at"] = _now_iso()
            self._save(state)
            return {
                "ok": True,
                "session_id": active["session_id"],
                "messages": fresh,
                "sent_count": active.get("sent_count", 0),
                "received_count": active["received_count"],
            }

    def close(self, arguments: dict[str, Any]) -> dict[str, Any]:
        deadline = self.monotonic() + TOTAL_BUDGET_SECONDS
        with self.lock:
            state = self._load()
            invalid = self._validate_session(state, arguments.get("session_id"))
            if invalid:
                return invalid
            active = state["active"]
            session_id = active["session_id"]
            message = str(arguments.get("message") or "").strip()
            closing = message or message_format.add_sender_prefix(
                f"[Pickle 세션 종료 {session_id}] 수고하셨습니다.",
                prefix=self.sender_prefix,
            )
            if self._remaining(deadline) > 0:
                sent = self.worker(
                    "send", text=closing, timeout_seconds=self._remaining(deadline)
                )
            else:
                sent = {"ok": False, "error": "budget_exceeded"}
            closing_sent = bool(sent.get("ok"))
            closed_ids = list(state.get("closed_ids", []))
            closed_ids.append(session_id)
            state["closed_ids"] = closed_ids[-MAX_CLOSED_IDS:]
            state["active"] = None
            self._save(state)
            result: dict[str, Any] = {
                "ok": True,
                "session_id": session_id,
                "closed": True,
                "closing_sent": closing_sent,
                "sent_count": int(active.get("sent_count", 0)) + (1 if closing_sent else 0),
                "received_count": active.get("received_count", 0),
                "started_at": active.get("started_at"),
                "closed_at": _now_iso(),
            }
            if not closing_sent:
                result["closing_error"] = sent.get("error", "send failed")
            return result

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(arguments, dict):
            arguments = {}
        if name == "pickle_chat_open":
            return self.open(arguments)
        if name == "pickle_chat_send":
            return self.send(arguments)
        if name == "pickle_chat_read":
            return self.read(arguments)
        if name == "pickle_chat_close":
            return self.close(arguments)
        return {"ok": False, "error": f"unknown tool: {name}"}
