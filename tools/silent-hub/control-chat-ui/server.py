#!/usr/bin/env python3
"""Generic Windows Desktop Chat App UI Automation MCP server & CLI.

Works with any desktop chat app described by profiles/<name>.json
(e.g. pickle, muse, chatgpt, claude).

Modes:
  1. stdio MCP server:
     python tools/silent-hub/control-chat-ui/server.py --profile muse
  2. CLI mode (used by remote-mcp /mcp):
     python tools/silent-hub/control-chat-ui/server.py --cli status --profile muse
     python tools/silent-hub/control-chat-ui/server.py --cli inspect --profile muse --limit 60
     python tools/silent-hub/control-chat-ui/server.py --cli read --profile muse --count 10
     python tools/silent-hub/control-chat-ui/server.py --cli send --profile muse --text "hello"
"""

import argparse
import glob
import os
import datetime
import json
import re
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import agent_aliases  # noqa: E402
import window_probe  # noqa: E402
import backends.muse_cli as muse_cli  # noqa: E402

PROFILES_DIR = HERE / "profiles"
WORKER = HERE / "control_chat_ui.ps1"
TASK_NAME = "control-chat-ui worker"
STATE_DIR = Path(tempfile.gettempdir()) / "control-chat-ui"
TIMEOUT_SECONDS = 90
# 워커 요청·결과·런처 임시 파일 보관 상한: 끝나지 않은 호출이 남긴 파일은 하루 뒤 정리한다.
WORKER_STATE_MAX_AGE_SECONDS = 24 * 3600
WORKER_STATE_PATTERNS = ("req-*.json", "res-*.json", "launch-*.vbs")
PROFILE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
BACKEND_ENV = "SILENT_MUSE_BACKEND"
BACKEND_CHOICES = ("ui", "muse-cli", "auto")
DEFAULT_BACKEND = "ui"
MUSE_CLI_ACTIONS = frozenset({
    "chat_status", "chat_read", "chat_list_rooms", "chat_select_room", "chat_send", "chat_ask",
})
# auto 모드에서 UI 백엔드로 되돌릴 수 있는 실패 코드. send는 재전송 중복 위험 때문에
# 설치·인증 실패만 폴백하고 타임아웃·게이트웨이 오류는 그대로 보고한다.
AUTO_READ_FALLBACK_CODES = frozenset({
    "muse_cli_not_installed", "muse_cli_not_authenticated", "muse_cli_unsupported_action",
    "muse_cli_invalid_json", "muse_cli_failed", "transient_timeout",
})
AUTO_SEND_FALLBACK_CODES = frozenset({"muse_cli_not_installed", "muse_cli_not_authenticated"})

TOOLS = [
    {
        "name": "chat_status",
        "description": "Check app install, running window, quota state, and send readiness.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "App profile name (e.g. pickle, muse)"}
            },
        },
    },
    {
        "name": "chat_inspect",
        "description": "Dump a bounded summary of UIA controls in the target app window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "App profile name"},
                "limit": {"type": "integer", "description": "Max elements (1-150, default 60)"},
            },
        },
    },
    {
        "name": "chat_read",
        "description": "Read recent text rows from the target chat app window.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "App profile name"},
                "count": {"type": "integer", "description": "Rows to return (1-50, default 10)"},
                "room": {
                    "type": "string",
                    "description": "Room alias or exact title (kakao profile; empty lists rooms)",
                },
            },
        },
    },
    {
        "name": "chat_list_rooms",
        "description": "List side-chat rooms visible in the app sidebar (profile rooms.button_name_regex).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "App profile name"}
            },
        },
    },
    {
        "name": "chat_select_room",
        "description": "Switch to a side-chat room by exact title via InvokePattern (no focus steal).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "App profile name"},
                "room": {"type": "string", "description": "Exact room title from chat_list_rooms"},
            },
            "required": ["room"],
        },
    },
    {
        "name": "chat_voice",
        "description": "Start voice dictation by invoking the profile voice_button (no focus steal).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "App profile name (e.g. muse, pickle)"}
            },
        },
    },
    {
        "name": "chat_send",
        "description": "Send a message to the target chat app window and verify it appeared. "
        "Focuses the window and overwrites the clipboard.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "App profile name"},
                "text": {"type": "string", "description": "Message to send"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "chat_ask",
        "description": "Send a message and wait for the reply to finish (stable text).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "profile": {"type": "string", "description": "App profile name"},
                "text": {"type": "string", "description": "Message to send"},
                "timeout": {"type": "number", "description": "Reply wait seconds (default 120)"},
            },
            "required": ["text"],
        },
    },
]


def _log(msg: str) -> None:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    sys.stderr.write(f"{ts} [silent_sdk][control-chat-ui] {msg}\n")
    sys.stderr.flush()


def resolve_backend(value: str = "") -> str:
    """Resolve the muse-profile backend: explicit flag > SILENT_MUSE_BACKEND > ui."""
    raw = str(value or "").strip()
    if not raw:
        raw = os.environ.get(BACKEND_ENV, "").strip()
    raw = raw.lower()
    if not raw or raw == "ui":
        return DEFAULT_BACKEND
    if raw in ("muse-cli", "muse_cli"):
        return "muse-cli"
    if raw == "auto":
        return "auto"
    _log(f"unknown backend={raw!r}; using {DEFAULT_BACKEND} backend")
    return DEFAULT_BACKEND


def list_profiles() -> list[str]:
    if not PROFILES_DIR.exists():
        return []
    return sorted(p.stem for p in PROFILES_DIR.glob("*.json"))


def load_profile(name: str) -> dict:
    if not isinstance(name, str) or not PROFILE_NAME_RE.match(name):
        raise ValueError(f"invalid profile name: {name!r}")
    path = PROFILES_DIR / f"{name}.json"
    if not path.is_file():
        available = ", ".join(list_profiles()) or "none"
        raise FileNotFoundError(f"profile not found: {name} (available: {available})")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not data.get("name"):
        raise ValueError(f"invalid profile schema: {path.name}")
    # 창 제목 매칭은 프로필 이름으로 별칭 레지스트리(config/agent-aliases.json)에서 읽어 넘긴다.
    data["agent_aliases"] = agent_aliases.aliases_for(str(data["name"]))
    return data


def _task_action(request_file: Path, profile_data: dict | None = None) -> tuple[str, str]:
    """Build the scheduled-task action, hidden so no console window flashes.

    The task runs wscript.exe (a GUI-subsystem host, so it allocates no
    console) on a generated .vbs launcher; the launcher starts the worker
    with window style 0 (SW_HIDE) and waits for it. Running conhost.exe
    directly, even with --headless, flashed a black console window.
    """
    if (profile_data or {}).get("backend") == "kakao_win32":
        worker = HERE / "backends" / "kakao_win32.py"
        command = f'"{sys.executable}" "{worker}" "{request_file}"'
    else:
        command = (
            f'powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass '
            f'-File "{WORKER}" -RequestFile "{request_file}"'
        )
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    launcher = STATE_DIR / f"launch-{request_file.stem}.vbs"
    vbs_command = command.replace('"', '""')
    launcher.write_text(
        f'CreateObject("WScript.Shell").Run "{vbs_command}", 0, True\n',
        encoding="utf-8",
    )
    return "wscript.exe", f'//B "{launcher}"'


def ensure_task(request_file: Path, profile_data: dict | None = None) -> None:
    """Register/update the Interactive scheduled task for the worker."""
    execute, argument = _task_action(request_file, profile_data)
    ps = (
        f"$a = New-ScheduledTaskAction -Execute '{execute}' -Argument "
        f"'{argument}'; "
        f"$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive; "
        f"Register-ScheduledTask -TaskName '{TASK_NAME}' -Action $a -Principal $p -Force | Out-Null"
    )
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", ps],
        capture_output=True,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )


MAX_READ_ROW_CHARS = 300
MAX_READ_TOTAL_CHARS = 8000
# remote-mcp는 출력을 16384바이트에서 자르므로, 그보다 작은 ASCII 문자 수로 JSON을 완결한다.
MAX_CLI_ASCII_CHARS = 12000


def _compact_read_result(data: dict) -> dict:
    """Truncate read message rows so bridge 16KB output limit never splits JSON.

    행을 앞에서부터 버리므로, 몇 개를 버렸는지 `rows_dropped`로 반드시 보고한다.
    보고가 없으면 호출자는 잘린 목록을 전체 대화로 오독한다(회신 누락 사고의 원인).
    """
    msgs = data.get("messages")
    if not isinstance(msgs, list):
        return data
    compacted: list[str] = []
    row_chars_truncated = 0
    for m in msgs:
        s = str(m)
        if len(s) > MAX_READ_ROW_CHARS:
            s = s[:MAX_READ_ROW_CHARS] + "..."
            row_chars_truncated += 1
        compacted.append(s)
    dropped = 0
    # Also ensure serialized ASCII JSON fits safely inside 16KB bridge cap
    while compacted and len(json.dumps(compacted, ensure_ascii=True)) > MAX_READ_TOTAL_CHARS:
        compacted.pop(0)
        dropped += 1
    out = dict(data)
    out["messages"] = compacted
    if dropped:
        out["rows_dropped"] = dropped
    if row_chars_truncated:
        out["row_chars_truncated"] = row_chars_truncated
    if dropped or row_chars_truncated:
        out["truncated"] = True
    return out


def _fit_list_result(data: dict, key: str) -> dict:
    """Keep action payloads (inspect items, room titles) valid JSON under the bridge cap.

    앞쪽 항목(창 크롬·내비게이션)부터 버리고, 버린 수를 `items_dropped`로 보고한다.
    잘린 JSON(`...[truncated]`)은 호출자가 파싱할 수 없어 진단을 막는다.
    """
    items = data.get(key)
    if not isinstance(items, list) or not items:
        return data
    out = dict(data)
    kept = list(items)
    dropped = 0
    while kept and len(json.dumps(dict(out, **{key: kept}), ensure_ascii=True)) > MAX_CLI_ASCII_CHARS:
        kept.pop(0)
        dropped += 1
    if dropped:
        out[key] = kept
        out["items_dropped"] = dropped
        out["truncated"] = True
    return out


def platform_window_status(profile_data: dict) -> dict:
    """Non-Windows status using caption-based window detection (no UI Automation)."""
    backend = window_probe.platform_backend()
    patterns = []
    regex = str(profile_data.get("window_title_regex") or "").strip()
    if regex:
        patterns.append(regex)
    for alias in profile_data.get("agent_aliases") or []:
        alias_text = str(alias or "").strip()
        if alias_text:
            patterns.append(re.escape(alias_text))
    found = None
    for pattern in patterns:
        found = window_probe.find_window_by_caption(pattern)
        if found:
            break
    result = {
        "ok": bool(found),
        "action": "status",
        "profile": str(profile_data.get("name") or ""),
        "platform": backend,
        "platform_supported": False,
        "window_found": bool(found),
        "window_title": found["title"] if found else "",
        "send_supported": False,
        "note": "caption detection only; inspect/read/send/voice need Windows UI Automation",
    }
    if found:
        result["window"] = found
    else:
        result["error"] = "window not found"
        result["error_code"] = "window_missing"
    return result


def _run_worker_unavailable(action: str, profile_name: str, profile_data: dict) -> dict:
    if action == "status":
        return platform_window_status(profile_data)
    return {
        "ok": False,
        "action": action,
        "profile": profile_name,
        "platform": window_probe.platform_backend(),
        "platform_supported": False,
        "error": f"UI automation action '{action}' is only available on Windows",
        "error_code": "platform_unsupported",
    }


def _prune_worker_state(state_dir: Path, now: float | None = None,
                         max_age: float = WORKER_STATE_MAX_AGE_SECONDS) -> int:
    """오래된 워커 요청·결과·런처 임시 파일을 지워 STATE_DIR가 무한히 커지지 않게 한다."""
    cutoff = (time.time() if now is None else now) - max_age
    removed = 0
    for pattern in WORKER_STATE_PATTERNS:
        for path in state_dir.glob(pattern):
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError:
                continue  # 동시 삭제·접근 경합은 다음 정리 때 다시 본다
    return removed


def _cleanup_worker_state(request_file: Path, result_file: Path) -> None:
    """한 번의 워커 호출이 끝나면 요청·결과·런처 파일을 모두 지운다."""
    launcher = request_file.with_name(f"launch-{request_file.stem}.vbs")
    for path in (request_file, result_file, launcher):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            continue  # 지우지 못한 파일은 다음 정리에서 다시 본다


def run_worker(
    action: str,
    profile_name: str,
    text: str | None = None,
    count: int | None = None,
    limit: int | None = None,
    room: str | None = None,
) -> dict:
    """Invoke the Interactive UIA worker with the requested profile."""
    try:
        profile_data = load_profile(profile_name)
    except (ValueError, FileNotFoundError) as err:
        return {"ok": False, "action": action, "profile": profile_name, "error": str(err)}

    if os.name != "nt":
        # Windows UIA 워커/PowerShell은 Windows 전용이다. 다른 OS는 크래시 대신
        # window_probe 캡션 탐색(status) 또는 명확한 미지원 안내를 돌려준다.
        return _run_worker_unavailable(action, profile_name, profile_data)

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    _prune_worker_state(STATE_DIR)
    token = uuid.uuid4().hex
    request_file = STATE_DIR / f"req-{token}.json"
    result_file = STATE_DIR / f"res-{token}.json"
    request: dict = {
        "action": action,
        "profile": profile_data,
        "result_file": str(result_file),
    }
    if text is not None:
        request["text"] = text
    if count is not None:
        request["count"] = count
    if limit is not None:
        request["limit"] = limit
    if room is not None:
        request["room"] = room
    request_file.write_text(json.dumps(request, ensure_ascii=False), encoding="utf-8")

    _log(f"worker start profile={profile_name} action={action}")
    ensure_task(request_file, profile_data)
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-Command", f"Start-ScheduledTask -TaskName '{TASK_NAME}'"],
        capture_output=True,
        timeout=30,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        check=False,
    )
    deadline = time.time() + TIMEOUT_SECONDS
    while time.time() < deadline:
        if result_file.exists():
            try:
                data = json.loads(result_file.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict) and action == "read":
                    data = _compact_read_result(data)
                elif isinstance(data, dict) and action == "inspect":
                    data = _fit_list_result(data, "items")
                elif isinstance(data, dict) and action in ("list_rooms", "select_room"):
                    data = _fit_list_result(data, "rooms")
                _log(f"worker done profile={profile_name} action={action} ok={data.get('ok')}")
                _cleanup_worker_state(request_file, result_file)
                return data
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
        time.sleep(0.5)
    _log(f"worker timeout profile={profile_name} action={action}")
    _cleanup_worker_state(request_file, result_file)
    return {"ok": False, "action": action, "profile": profile_name, "error": "worker timeout"}


def _reply_signal(profile: str):
    """프로필 reply_signal_glob 파일의 (mtime_ns, size) 서명. 없으면 None.

    파일 내용은 읽지 않는다. 변경 자체만 답 도착 신호로 쓴다.
    """
    try:
        data = json.loads((PROFILES_DIR / f"{profile}.json").read_text(encoding="utf-8-sig"))
    except Exception:
        return None
    patterns = data.get("reply_signal_glob") or ""
    if isinstance(patterns, str):
        patterns = [patterns]
    signatures = []
    for pattern in patterns:
        for path in glob.glob(os.path.expandvars(str(pattern))):
            try:
                st = os.stat(path)
                signatures.append((path, st.st_mtime_ns, st.st_size))
            except OSError:
                continue
    return tuple(signatures) or None


def _wait_reply_signal(profile: str, baseline, deadline: float, fallback_seconds: float = 2.0,
                       settle_seconds: float = 0.5, settle_max_seconds: float = 3.0) -> bool:
    """신호 파일이 바뀌면 True, fallback_seconds 동안 안 바뀌면 False.

    신호가 없는 프로필이면 바로 False를 돌려 기존 폴링으로 동작한다.
    바뀐 뒤에는 settle_seconds 동안 추가 변경이 없을 때까지 기다려 스트리밍 중 연속 갱신을
    한 번으로 묶되, settle_max_seconds를 넘기면 더 붙잡지 않고 True를 돌려준다.
    (파일이 계속 갱신돼도 deadline까지 루프가 멈추지 않는다.)
    """
    if baseline is None:
        time.sleep(1)
        return False
    end = min(deadline, time.time() + fallback_seconds)
    while time.time() < end:
        time.sleep(0.2)
        current = _reply_signal(profile)
        if current is not None and current != baseline:
            # 스트리밍 중 연속 갱신을 한 번으로 묶는다.
            last = current
            settle_deadline = min(deadline, time.time() + settle_max_seconds)
            while time.time() < settle_deadline:
                time.sleep(settle_seconds)
                current = _reply_signal(profile)
                if current == last:
                    break
                last = current
            return True
    return False


def _norm_ws(text: str) -> str:
    return " ".join((text or "").split())


TRANSIENT_ERROR_HINTS = (
    "timeout",
    "timed out",
    "busy",
    "temporarily unavailable",
    "ui automation",
    "uia",
    "connection reset",
)
RETRY_SAFE_ACTIONS = frozenset({"status", "read", "list_rooms", "inspect", "voice"})


def classify_error_code(error_msg: str) -> str:
    """Map free-form worker/server errors to stable machine-readable error codes."""
    msg = str(error_msg or "").strip().lower()
    if not msg:
        return "ok"
    if "not found" in msg and ("window" in msg or "app" in msg):
        return "window_missing"
    if "send button" in msg:
        return "send_button_missing"
    if "input value mismatch" in msg:
        return "input_mismatch"
    if "reply timeout" in msg:
        return "reply_timeout"
    if "reply not stable" in msg:
        return "reply_unstable"
    if "read-only" in msg or "sending is disabled" in msg:
        return "read_only"
    if "profile is required" in msg:
        return "profile_missing"
    if "text is empty" in msg:
        return "empty_text"
    if "room is empty" in msg:
        return "empty_room"
    if "unknown tool" in msg:
        return "unknown_tool"
    if "only available on windows" in msg or "platform unsupported" in msg:
        return "platform_unsupported"
    if any(hint in msg for hint in TRANSIENT_ERROR_HINTS):
        return "transient_timeout"
    return "send_failed"


def _attach_error_code(result: dict) -> dict:
    """Attach error_code when result reports ok=False and lacks one."""
    if isinstance(result, dict) and result.get("ok") is False and "error_code" not in result:
        result = dict(result)
        result["error_code"] = classify_error_code(result.get("error", ""))
    return result


def run_worker_with_retry(action: str, profile: str, *, retries: int = 1, retry_delay: float = 0.25, **kwargs) -> dict:
    """Run worker with bounded retry for read-safe transient failures and attach error_code."""
    attempts = 1 + (max(0, retries) if action in RETRY_SAFE_ACTIONS else 0)
    last: dict = {}
    for attempt in range(attempts):
        last = _attach_error_code(run_worker(action, profile, **kwargs))
        if last.get("ok") is not False:
            return last
        if last.get("error_code") != "transient_timeout" or attempt + 1 >= attempts:
            return last
        if retry_delay > 0:
            time.sleep(retry_delay)
    return last


def ask_and_wait(profile: str, text: str, timeout: float = 120.0, quiet_seconds: float = 0.0) -> dict:
    """Send text, then wait for a reply. Uses the profile reply signal file when present, polling as fallback.

    When quiet_seconds > 0, waits until the latest reply text stays unchanged for at least
    quiet_seconds before returning reply_done=True.
    """
    signal_baseline = _reply_signal(profile)
    baseline = run_worker_with_retry("read", profile, count=50)
    before = baseline.get("messages") or []
    # chat_send는 전송 확인 폴링에 몇 초가 걸린다. 신호 서명은 전송 직전에 찍어야
    # 그 사이에 갱신된 신호(빠른 답변)를 기준선으로 흡수해 놓치지 않는다.
    signal_baseline = _reply_signal(profile)
    sent = call_tool("chat_send", {"profile": profile, "text": text})
    if not sent.get("ok") and sent.get("error") != "message not verified in chat":
        return _attach_error_code({"ok": False, "action": "ask", "profile": profile, "error": sent.get("error", "send failed"), "send": sent})
    deadline = time.time() + timeout
    signal_used = False
    signal_pending = False
    norm_text = _norm_ws(text)
    norm_prefix = norm_text[:40]
    last_reply, stable = "", 0
    last_change_at = 0.0
    while time.time() < deadline:
        # 신호가 방금 왔는데 그 읽기에서 답이 아직 안 보이면(UI 렌더 지연) 짧게만 기다려 다시 읽는다.
        got_signal = _wait_reply_signal(
            profile, signal_baseline, deadline,
            fallback_seconds=0.5 if signal_pending else 2.0,
        )
        signal_pending = False
        if got_signal:
            signal_used = True
            signal_pending = True
            signal_baseline = _reply_signal(profile)
        if time.time() >= deadline:
            break
        data = run_worker_with_retry("read", profile, count=50)
        msgs = data.get("messages") or []
        # 보낸 문구가 공백 정규화 기준으로 나타난 뒤의 메시지만 답장으로 본다.
        idx = next(
            (i for i, m in enumerate(msgs) if norm_prefix and (norm_text in _norm_ws(m) or _norm_ws(m).startswith(norm_prefix))),
            None,
        )
        if idx is not None:
            new = [m for m in msgs[idx + 1:] if before.count(m) < msgs.count(m)]
        else:
            # 보낸 문구가 길어 잘리거나 치환돼 idx를 못 찾았을 때는 새 메시지로 폴백한다.
            new = [m for m in msgs if before.count(m) < msgs.count(m) and _norm_ws(m) != norm_text]
        if not new:
            continue
        reply = new[-1]
        now = time.time()
        if reply == last_reply:
            stable += 1
        else:
            stable = 0
            last_reply = reply
            last_change_at = now
        quiet_ok = (quiet_seconds <= 0.0) or ((now - last_change_at) >= quiet_seconds)
        # 신호 파일이 바뀌어 안정화된 직후의 읽기(got_signal)라면 그 파일이 곧 답 도착 신호이므로
        # 문서대로 1회 읽기로 답을 확정한다. 신호가 없으면 텍스트가 두 번 연속 같을 때까지 기다려
        # 스트리밍 중 부분 문장을 답으로 오인하지 않는다.
        if reply and quiet_ok and (stable >= 1 or got_signal):
            return {"ok": True, "action": "ask", "profile": profile, "reply": reply, "reply_done": True, "signal_used": signal_used}
    return _attach_error_code({
        "ok": bool(last_reply),
        "action": "ask",
        "profile": profile,
        "reply": last_reply,
        "reply_done": False,
        "error": "reply timeout" if not last_reply else "reply not stable",
    })


def _apply_room_contract(result: dict, profile_data: dict) -> dict:
    """Attach room_state/room_expected/room_mismatch like the UI worker does."""
    if not isinstance(result, dict):
        return result
    out = dict(result)
    room_cfg = profile_data.get("chat_room") if isinstance(profile_data.get("chat_room"), dict) else {}
    expected = str(room_cfg.get("mode") or "main")
    state = out.get("room_state")
    if state not in ("main", "side"):
        state = "side" if str(out.get("thread") or "").strip() else "main"
    out["room_state"] = state
    out["room_expected"] = expected
    out["room_mismatch"] = state != expected
    return out


def _resolve_muse_thread(arguments: dict) -> tuple[bool, str | None, dict | None]:
    """Map an explicit thread/room argument; None means use the active selection."""
    thread = arguments.get("thread")
    if isinstance(thread, str) and not thread.strip():
        thread = None
    room = str(arguments.get("room") or "").strip()
    if room and not thread:
        if room == "__main__":
            return True, "__main__", None
        selected = muse_cli.select_room(room)
        if not selected.get("ok"):
            return False, None, selected
        return True, selected.get("thread") or "__main__", None
    return True, thread, None


def _muse_read_invoke(arguments: dict) -> dict:
    try:
        count = int(arguments.get("count", 10))
    except (TypeError, ValueError):
        count = 10
    count = max(1, min(count, 50))
    ok, thread, err = _resolve_muse_thread(arguments)
    if not ok:
        return err
    return muse_cli.read_history(count, thread)


def _muse_send_invoke(text: str, arguments: dict, wait_override=None) -> dict:
    ok, thread, err = _resolve_muse_thread(arguments)
    if not ok:
        return err
    wait = arguments.get("wait_seconds", arguments.get("wait"))
    if wait_override is not None:
        wait = wait_override
    if wait is None:
        wait = muse_cli.DEFAULT_WAIT_SECONDS
    return muse_cli.send(text, thread=thread, wait_seconds=wait)


def _muse_ask_invoke(text: str, arguments: dict) -> dict:
    try:
        timeout = float(arguments.get("timeout") or 120)
    except (TypeError, ValueError):
        timeout = 120.0
    wait = int(max(0, min(timeout, muse_cli.MAX_WAIT_SECONDS)))
    result = _muse_send_invoke(text, arguments, wait_override=wait)
    if not result.get("ok"):
        return result
    base = {
        "action": "ask", "profile": "muse", "backend": "muse-cli", "sent": True,
        "thread": result.get("thread", ""), "room_state": result.get("room_state", "main"),
        "signal_used": False, "focus_stolen": False,
    }
    if result.get("reply"):
        base.update({
            "ok": True, "reply": result.get("reply"), "reply_done": True,
            "reply_message": result.get("reply_message"),
        })
        return base
    base.update({
        "ok": False, "reply": "", "reply_done": False,
        "error": "reply timeout", "error_code": "reply_timeout",
    })
    return base


def _muse_try(action: str, profile: str, backend: str, invoke, *, send: bool = False) -> dict | None:
    """Run the headless muse-cli backend; return None to continue with the UI path."""
    if profile != "muse":
        return None
    mode = resolve_backend(backend)
    if mode == "ui":
        return None
    if action not in MUSE_CLI_ACTIONS:
        if mode == "muse-cli":
            return {
                "ok": False, "action": action, "profile": profile, "backend": "muse-cli",
                "error": f"action '{action}' is not supported by muse-cli backend",
                "error_code": "muse_cli_unsupported_action",
            }
        _log(f"backend auto: muse-cli unsupported action={action} profile={profile}; falling back to ui backend")
        return None
    try:
        profile_data = load_profile(profile)
    except (ValueError, FileNotFoundError):
        return None  # UI 경로가 기존 프로필 오류 응답을 그대로 만든다
    if mode == "auto" and action != "chat_status":
        availability = muse_cli.check_availability(timeout_s=muse_cli.AVAILABILITY_TIMEOUT_S)
        if not availability.get("available"):
            _log(
                f"backend auto: muse-cli unavailable action={action} profile={profile} "
                f"error_code={availability.get('error_code')}; falling back to ui backend"
            )
            return None
    try:
        result = invoke()
    except Exception as err:  # 백엔드 예외가 서버를 멈추지 않게 오류 결과나 UI 폴백으로 바꾼다
        result = {
            "ok": False, "action": action, "profile": profile, "backend": "muse-cli",
            "error": f"muse-cli backend error: {err}", "error_code": "muse_cli_failed",
        }
    result = _apply_room_contract(result, profile_data)
    if action == "chat_read" and result.get("ok"):
        result = _compact_read_result(result)
    if action in ("chat_list_rooms", "chat_select_room") and isinstance(result.get("rooms"), list):
        result = _fit_list_result(result, "rooms")
    result = _attach_error_code(result)
    if mode == "auto" and not result.get("ok"):
        codes = AUTO_SEND_FALLBACK_CODES if send else AUTO_READ_FALLBACK_CODES
        if result.get("error_code") in codes:
            _log(
                f"backend auto: muse-cli failed action={action} profile={profile} "
                f"error_code={result.get('error_code')}; falling back to ui backend"
            )
            return None
    return result


def call_tool(name: str, arguments: dict, default_profile: str = "", backend: str = "") -> dict:
    profile = str(arguments.get("profile") or default_profile).strip()
    if not profile:
        return _attach_error_code({"ok": False, "error": "profile is required"})
    if name == "chat_status":
        status_timeout = (
            muse_cli.AVAILABILITY_TIMEOUT_S if resolve_backend(backend) == "auto" else muse_cli.AGENT_TIMEOUT_S
        )
        routed = _muse_try("chat_status", profile, backend, lambda: muse_cli.status(timeout_s=status_timeout))
        if routed is not None:
            return routed
        return run_worker_with_retry("status", profile)
    if name == "chat_inspect":
        routed = _muse_try("chat_inspect", profile, backend, lambda: None)
        if routed is not None:
            return routed
        return run_worker_with_retry("inspect", profile, limit=arguments.get("limit", 60))
    if name == "chat_list_rooms":
        routed = _muse_try("chat_list_rooms", profile, backend, lambda: muse_cli.list_rooms())
        if routed is not None:
            return routed
        return run_worker_with_retry("list_rooms", profile)
    if name == "chat_select_room":
        room = str(arguments.get("room", "")).strip()
        if not room:
            return _attach_error_code({"ok": False, "error": "room is empty"})
        routed = _muse_try("chat_select_room", profile, backend, lambda: muse_cli.select_room(room))
        if routed is not None:
            return routed
        return _attach_error_code(run_worker("select_room", profile, room=room))
    if name == "chat_voice":
        routed = _muse_try("chat_voice", profile, backend, lambda: None)
        if routed is not None:
            return routed
        return run_worker_with_retry("voice", profile)
    if name == "chat_read":
        routed = _muse_try("chat_read", profile, backend, lambda: _muse_read_invoke(arguments))
        if routed is not None:
            return routed
        return run_worker_with_retry("read", profile, count=arguments.get("count", 10), room=arguments.get("room", ""))
    if name == "chat_send":
        try:
            if load_profile(profile).get("send_enabled") is False:
                return _attach_error_code({
                    "ok": False,
                    "profile": profile,
                    "error": "profile is read-only; sending is disabled",
                    "can_send": False,
                })
        except (ValueError, FileNotFoundError):
            pass
        text = str(arguments.get("text", "")).strip()
        if not text:
            return _attach_error_code({"ok": False, "profile": profile, "error": "text is empty"})
        room = str(arguments.get("room", "")).strip()
        if load_profile(profile).get("backend") == "kakao_win32" and not room:
            return _attach_error_code({"ok": False, "profile": profile,
                                       "error": "room is required; exact room title only"})
        routed = _muse_try("chat_send", profile, backend, lambda: _muse_send_invoke(text, arguments), send=True)
        if routed is not None:
            return routed
        return _attach_error_code(run_worker("send", profile, text=text, room=room))
    if name == "chat_ask":
        text = str(arguments.get("text", "")).strip()
        if not text:
            return _attach_error_code({"ok": False, "profile": profile, "error": "text is empty"})
        routed = _muse_try("chat_ask", profile, backend, lambda: _muse_ask_invoke(text, arguments), send=True)
        if routed is not None:
            return routed
        quiet = float(arguments.get("quiet_seconds") or 0.0)
        return ask_and_wait(profile, text, float(arguments.get("timeout") or 120), quiet_seconds=quiet)
    return _attach_error_code({"ok": False, "error": f"unknown tool: {name}"})


def handle(request: dict, default_profile: str = "", backend: str = "") -> dict | None:
    method = request.get("method", "")
    req_id = request.get("id")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "control-chat-ui", "version": "1.0.0"},
            },
        }
    if method == "notifications/initialized":
        return None
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        params = request.get("params", {})
        result = call_tool(
            params.get("name", ""),
            params.get("arguments", {}),
            default_profile=default_profile,
            backend=backend,
        )
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(result, ensure_ascii=True)}],
                "isError": not result.get("ok", False),
            },
        }
    if req_id is None:
        return None
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"method not found: {method}"},
    }


def run_cli(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Generic desktop chat app UI Automation CLI")
    parser.add_argument("action", choices=["status", "inspect", "read", "send", "voice", "ask", "profiles", "list-rooms", "select-room"])
    parser.add_argument("--profile", type=str, default="")
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--text", type=str, default="")
    parser.add_argument("--room", type=str, default="")
    parser.add_argument("--backend", choices=list(BACKEND_CHOICES), default=None,
                        help="Backend for the muse profile: ui (default), muse-cli, or auto")
    args = parser.parse_args(argv)

    if args.action == "profiles":
        out = {"ok": True, "profiles": list_profiles()}
        sys.stdout.write(json.dumps(out, ensure_ascii=True) + "\n")
        return 0

    tool_name = {"list-rooms": "chat_list_rooms", "select-room": "chat_select_room"}.get(
        args.action, f"chat_{args.action}"
    )
    result = call_tool(
        tool_name,
        {"profile": args.profile, "count": args.count, "limit": args.limit, "text": args.text, "room": args.room},
        backend=args.backend or "",
    )
    sys.stdout.write(json.dumps(result, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0 if result.get("ok", False) else 1


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "--cli":
        sys.exit(run_cli(sys.argv[2:]))

    parser = argparse.ArgumentParser(description="Generic desktop chat app UI Automation MCP server")
    parser.add_argument("--profile", type=str, default="", help="Default app profile name")
    parser.add_argument("--backend", choices=list(BACKEND_CHOICES), default=None,
                        help="Backend for the muse profile: ui (default), muse-cli, or auto")
    args = parser.parse_args()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(request, default_profile=args.profile, backend=args.backend or "")
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=True) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
