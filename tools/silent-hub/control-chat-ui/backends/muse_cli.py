#!/usr/bin/env python3
"""Headless muse-cli backend for control-chat-ui.

Calls the external `muse-cli` command (nikships/muse-cli, MIT:
https://github.com/nikships/muse-cli) without a shell and normalizes its JSON
output into control-chat-ui result shapes. It never touches windows, focus,
or the clipboard: status, threads (room list), history, and send run headless.

Missing binary or an expired browser-cookie login returns a clear error that
names `muse-cli auth export`. Availability checks use a short timeout and a
file cache so auto-mode UI fallback stays fast when the login is stale.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

AGENT_TIMEOUT_S = 60
AVAILABILITY_TIMEOUT_S = 10
AVAILABILITY_CACHE_TTL_S = 60
SEND_TIMEOUT_MARGIN_S = 30
DEFAULT_WAIT_SECONDS = 60
MAX_WAIT_SECONDS = 300
MIN_READ_LIMIT = 1
MAX_READ_LIMIT = 50
ERROR_DETAIL_MAX_CHARS = 400
PROFILE_NAME = "muse"
BACKEND_NAME = "muse-cli"
STATE_DIR = Path(tempfile.gettempdir()) / "control-chat-ui"
ACTIVE_THREAD_FILE = "muse-cli-active.json"
AVAILABILITY_FILE = "muse-cli-availability.json"
AUTH_HINT = "run `muse-cli auth export` (Firefox login: `muse-cli auth export --browser firefox`)"
INSTALL_HINT = "install muse-cli (https://github.com/nikships/muse-cli) and run `muse-cli auth export`"


class MuseCliError(Exception):
    """Structured failure from the muse-cli command or its output."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def candidate_paths(env=None) -> list[str]:
    """Install locations to check when the binary is not on PATH."""
    env = os.environ if env is None else env
    home = env.get("HOME") or env.get("USERPROFILE") or str(Path.home())
    userprofile = env.get("USERPROFILE") or home
    candidates = [
        str(Path(userprofile) / ".local" / "bin" / "muse-cli.exe"),
        str(Path(home) / ".local" / "bin" / "muse-cli"),
    ]
    unique: list[str] = []
    for item in candidates:
        if item not in unique:
            unique.append(item)
    return unique


def find_binary(env=None, which=None) -> str | None:
    """Find muse-cli on PATH, then in %USERPROFILE%/.local/bin and ~/.local/bin."""
    which = which or shutil.which
    names = ("muse-cli.exe", "muse-cli") if os.name == "nt" else ("muse-cli",)
    for name in names:
        try:
            found = which(name)
        except OSError:
            continue  # PATH 조회 실패 시 설치 경로 후보 탐색으로 넘어간다
        if found:
            return found
    for candidate in candidate_paths(env):
        try:
            if os.path.isfile(candidate):
                return candidate
        except OSError:
            continue  # 접근할 수 없는 후보는 다음 경로로 넘긴다
    return None


def is_available(env=None, which=None) -> bool:
    """Fast binary-existence check that never raises."""
    try:
        return find_binary(env=env, which=which) is not None
    except OSError:
        return False  # 조회 오류는 미설치와 같은 False로 처리한다


def _error(action: str, code: str, message: str, **extra) -> dict:
    result = {
        "ok": False,
        "action": action,
        "profile": PROFILE_NAME,
        "backend": BACKEND_NAME,
        "error": message,
        "error_code": code,
    }
    result.update(extra)
    return result


def _shorten(text, limit: int = ERROR_DETAIL_MAX_CHARS) -> str:
    return " ".join(str(text or "").split())[:limit]


def _run_muse(arguments: list[str], exe: str | None = None, timeout_s: float = AGENT_TIMEOUT_S,
              env=None):
    exe_path = exe or find_binary(env=env)
    if not exe_path:
        raise MuseCliError(
            "muse_cli_not_installed",
            "muse-cli not found in PATH, ~/.local/bin/muse-cli, or "
            f"%USERPROFILE%\\.local\\bin\\muse-cli.exe; {INSTALL_HINT}",
        )
    child_env = dict(os.environ if env is None else env)
    child_env["MUSE_NO_UPDATE_CHECK"] = "1"
    command = [exe_path, *arguments]
    kwargs = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "shell": False,
        "timeout": timeout_s,
        "check": False,
        "env": child_env,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    try:
        return subprocess.run(command, **kwargs)
    except subprocess.TimeoutExpired as err:
        raise MuseCliError(
            "transient_timeout",
            f"muse-cli {arguments[0]} timed out after {timeout_s}s",
        ) from err
    except OSError as err:
        raise MuseCliError(
            "muse_cli_failed",
            f"muse-cli {arguments[0]} could not start: {err}",
        ) from err


def _is_auth_failure(proc) -> bool:
    text = f"{proc.stderr or ''}\n{proc.stdout or ''}".lower()
    if "auth error" in text:
        return True
    if "auth export" in text and any(word in text for word in ("cookie", "login", "hatch_sess", "expired")):
        return True
    return proc.returncode == 2 and ("cookie" in text or "login" in text or "auth" in text)


def _raise_for_process(proc, command: str) -> None:
    if _is_auth_failure(proc):
        detail = _shorten(proc.stderr or proc.stdout)
        prefix = f"muse-cli authentication failed: {detail}" if detail else "muse-cli authentication failed"
        raise MuseCliError("muse_cli_not_authenticated", f"{prefix}; {AUTH_HINT}")
    detail = _shorten(proc.stderr or proc.stdout)
    message = f"muse-cli {command} failed (exit {proc.returncode})"
    if detail:
        message = f"{message}: {detail}"
    raise MuseCliError("muse_cli_failed", message)


def _parse_json_output(proc, command: str):
    text = (proc.stdout or "").lstrip("\ufeff").strip()
    if not text:
        raise MuseCliError("muse_cli_invalid_json", f"muse-cli {command} returned empty output")
    try:
        return json.loads(text)
    except json.JSONDecodeError as err:
        raise MuseCliError("muse_cli_invalid_json", f"muse-cli {command} returned invalid JSON") from err


def _invoke_json(arguments: list[str], action: str, *, exe=None, timeout_s=AGENT_TIMEOUT_S,
                 env=None, expected_type=None):
    command = arguments[0]
    proc = _run_muse(arguments, exe=exe, timeout_s=timeout_s, env=env)
    if proc.returncode != 0:
        _raise_for_process(proc, command)
    data = _parse_json_output(proc, command)
    if expected_type is not None and not isinstance(data, expected_type):
        raise MuseCliError(
            "muse_cli_invalid_json",
            f"muse-cli {command} returned unexpected JSON shape for {action}",
        )
    return data


def _state_path(filename: str) -> Path:
    return STATE_DIR / filename


def _read_json_state(filename: str) -> dict | None:
    try:
        data = json.loads(_state_path(filename).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None  # 상태·캐시 파일이 없거나 손상되면 기본값(메인 방)으로 동작한다
    return data if isinstance(data, dict) else None


def _write_json_state(filename: str, data: dict) -> bool:
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        path = _state_path(filename)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        os.replace(tmp, path)
    except OSError:
        return False  # 상태·캐시 저장 실패는 명령 자체 결과를 막지 않는다
    return True


def load_active_thread() -> dict:
    data = _read_json_state(ACTIVE_THREAD_FILE) or {}
    return {
        "session_id": str(data.get("session_id") or ""),
        "title": str(data.get("title") or ""),
    }


def _status_result(exe=None, timeout_s: float = AGENT_TIMEOUT_S, env=None) -> dict:
    try:
        data = _invoke_json(["status"], "status", exe=exe, timeout_s=timeout_s, env=env, expected_type=dict)
    except MuseCliError as err:
        installed = err.code != "muse_cli_not_installed"
        return _error(
            "status", err.code, err.message,
            mode="headless",
            installed=installed,
            authenticated=False,
            connected=False,
            can_send=False,
            send_supported=False,
            focus_stolen=False,
        )
    return {
        "ok": True,
        "action": "status",
        "profile": PROFILE_NAME,
        "backend": BACKEND_NAME,
        "mode": "headless",
        "installed": True,
        "authenticated": True,
        "connected": True,
        "vm_id": data.get("vm_id"),
        "sessions": data.get("sessions"),
        "unread": data.get("unread"),
        "identity": data.get("identity"),
        "can_send": True,
        "send_supported": True,
        "focus_stolen": False,
        "room_state": "main",
    }


def _availability_from_status(result: dict) -> dict:
    return {
        "available": bool(result.get("ok")),
        "installed": bool(result.get("installed", True)),
        "authenticated": bool(result.get("authenticated", False)),
        "connected": bool(result.get("connected", False)),
        "error_code": result.get("error_code"),
        "error": result.get("error"),
    }


def _write_availability_cache(result: dict) -> None:
    if result.get("installed") is not True:
        return
    payload = _availability_from_status(result)
    payload["checked_at"] = time.time()
    _write_json_state(AVAILABILITY_FILE, payload)


def status(exe=None, timeout_s: float = AGENT_TIMEOUT_S, env=None) -> dict:
    """Run `muse-cli status` and normalize install/auth/connection state."""
    result = _status_result(exe=exe, timeout_s=timeout_s, env=env)
    _write_availability_cache(result)
    return result


def check_availability(exe=None, timeout_s: float = AVAILABILITY_TIMEOUT_S, env=None,
                       force: bool = False, now: float | None = None) -> dict:
    """Return installed+authenticated availability, using a short-lived cache.

    A positive or negative result is cached for AVAILABILITY_CACHE_TTL_S so an
    installed-but-logged-out CLI does not trigger a slow network status call on
    every auto-mode request. Missing binaries are detected without a subprocess.
    """
    exe_path = exe or find_binary(env=env)
    if not exe_path:
        message = (
            "muse-cli not found in PATH, ~/.local/bin/muse-cli, or "
            f"%USERPROFILE%\\.local\\bin\\muse-cli.exe; {INSTALL_HINT}"
        )
        return {
            "available": False,
            "installed": False,
            "authenticated": False,
            "connected": False,
            "error_code": "muse_cli_not_installed",
            "error": message,
            "cached": False,
        }
    current = time.time() if now is None else now
    if not force:
        cached = _read_json_state(AVAILABILITY_FILE)
        if cached and cached.get("installed") is True:
            try:
                checked_at = float(cached.get("checked_at") or 0)
            except (TypeError, ValueError):
                checked_at = 0.0
            if 0 <= current - checked_at < AVAILABILITY_CACHE_TTL_S:
                return {
                    "available": bool(cached.get("available")),
                    "installed": bool(cached.get("installed", True)),
                    "authenticated": bool(cached.get("authenticated")),
                    "connected": bool(cached.get("connected")),
                    "error_code": cached.get("error_code"),
                    "error": cached.get("error"),
                    "cached": True,
                }
    result = status(exe=exe_path, timeout_s=timeout_s, env=env)
    payload = _availability_from_status(result)
    payload["cached"] = False
    return payload


def list_rooms(exe=None, timeout_s: float = AGENT_TIMEOUT_S, env=None) -> dict:
    """Run `muse-cli threads` and map rows to the list_rooms room schema."""
    try:
        rows = _invoke_json(["threads"], "threads", exe=exe, timeout_s=timeout_s, env=env, expected_type=list)
    except MuseCliError as err:
        return _error("list_rooms", err.code, err.message, rooms=[])
    rooms = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        rooms.append({
            "title": str(row.get("title") or ""),
            "unread": bool(row.get("unread", False)),
            "session_id": str(row.get("session_id") or ""),
            "thread": bool(row.get("thread")),
            "pinned": bool(row.get("pinned")),
            "archived": bool(row.get("archived")),
            "updated": str(row.get("updated") or ""),
        })
    active = load_active_thread()
    room_state = "side" if active.get("session_id") else "main"
    return {
        "ok": True,
        "action": "list_rooms",
        "profile": PROFILE_NAME,
        "backend": BACKEND_NAME,
        "rooms": rooms,
        "active_room": active.get("title") or "__main__",
        "active_thread": active.get("session_id") or "",
        "room_state": room_state,
        "focus_stolen": False,
    }


def select_room(room, exe=None, timeout_s: float = AGENT_TIMEOUT_S, env=None) -> dict:
    """Validate a room id/title against `threads` and persist the active thread."""
    target = str(room or "").strip()
    if not target:
        return _error("select_room", "empty_room", "room is empty")
    try:
        rows = _invoke_json(["threads"], "threads", exe=exe, timeout_s=timeout_s, env=env, expected_type=list)
    except MuseCliError as err:
        return _error("select_room", err.code, err.message)
    threads = [row for row in rows if isinstance(row, dict)]
    titles = [str(row.get("title") or "") for row in threads if row.get("title")]
    if target == "__main__":
        selected = {"session_id": "", "title": "__main__", "room_state": "main"}
    else:
        match = next((r for r in threads if str(r.get("session_id") or "") == target), None)
        if match is None:
            match = next((r for r in threads if str(r.get("title") or "") == target), None)
        if match is None:
            return _error("select_room", "room_not_found", f"room not found: {target}", rooms=titles)
        is_thread = bool(match.get("thread"))
        selected = {
            "session_id": str(match.get("session_id") or "") if is_thread else "",
            "title": str(match.get("title") or target),
            "room_state": "side" if is_thread else "main",
        }
    _write_json_state(
        ACTIVE_THREAD_FILE,
        {"session_id": selected["session_id"], "title": selected["title"]},
    )
    return {
        "ok": True,
        "action": "select_room",
        "profile": PROFILE_NAME,
        "backend": BACKEND_NAME,
        "selected": "__main__" if target == "__main__" else selected["title"],
        "room": selected["title"],
        "thread": selected["session_id"],
        "session_id": selected["session_id"],
        "room_state": selected["room_state"],
        "focus_stolen": False,
    }


def _effective_thread(thread) -> str:
    if thread is None:
        return load_active_thread().get("session_id") or ""
    target = str(thread).strip()
    if target == "__main__":
        return ""
    return target


def read_history(limit=10, thread=None, exe=None, timeout_s: float = AGENT_TIMEOUT_S, env=None) -> dict:
    """Run `muse-cli history` for the given thread (or the selected active thread)."""
    try:
        count = int(limit)
    except (TypeError, ValueError):
        count = 10
    count = max(MIN_READ_LIMIT, min(count, MAX_READ_LIMIT))
    thread_id = _effective_thread(thread)
    arguments = ["history", "--limit", str(count)]
    if thread_id:
        arguments.extend(["--thread", thread_id])
    room_state = "side" if thread_id else "main"
    try:
        events = _invoke_json(arguments, "history", exe=exe, timeout_s=timeout_s, env=env, expected_type=list)
    except MuseCliError as err:
        return _error("read", err.code, err.message, thread=thread_id, room_state=room_state, messages=[])
    messages = []
    for event in events:
        if not isinstance(event, dict):
            continue
        text = event.get("text")
        if text is None:
            continue
        messages.append(str(text))
    return {
        "ok": True,
        "action": "read",
        "profile": PROFILE_NAME,
        "backend": BACKEND_NAME,
        "messages": messages,
        "count": len(messages),
        "thread": thread_id,
        "room_state": room_state,
        "focus_stolen": False,
    }


def _send_result(data: dict, thread_id: str, wait: int) -> dict:
    reply = data.get("reply") if isinstance(data.get("reply"), dict) else None
    reply_text = str(reply.get("text") or "") if reply else ""
    sent = data.get("sent") is True
    result = {
        "ok": sent,
        "action": "send",
        "profile": PROFILE_NAME,
        "backend": BACKEND_NAME,
        "mode": "headless",
        "sent": sent,
        "verified": sent,
        "stream": data.get("stream"),
        "thread": thread_id,
        "room_state": "side" if thread_id else "main",
        "wait_seconds": wait,
        "reply_done": bool(reply_text),
        "focus_stolen": False,
    }
    if reply_text:
        result["reply"] = reply_text
        result["reply_message"] = reply
    if data.get("note"):
        result["note"] = str(data.get("note"))
    if not sent:
        result["error"] = "muse-cli send did not report sent"
        result["error_code"] = "send_failed"
    return result


def send(message, thread=None, wait_seconds=DEFAULT_WAIT_SECONDS, exe=None,
         timeout_s: float | None = None, env=None) -> dict:
    """Run `muse-cli send <message> --wait <sec>` (with --thread when selected)."""
    text = "" if message is None else str(message)
    if not text.strip():
        return _error("send", "empty_text", "text is empty", sent=False, thread=_effective_thread(thread))
    try:
        wait = int(wait_seconds)
    except (TypeError, ValueError):
        wait = DEFAULT_WAIT_SECONDS
    wait = max(0, min(wait, MAX_WAIT_SECONDS))
    thread_id = _effective_thread(thread)
    arguments = ["send"]
    if thread_id:
        arguments.extend(["--thread", thread_id])
    arguments.append(text)
    arguments.extend(["--wait", str(wait)])
    if timeout_s is None:
        timeout_s = max(AGENT_TIMEOUT_S, wait + SEND_TIMEOUT_MARGIN_S)
    room_state = "side" if thread_id else "main"
    try:
        proc = _run_muse(arguments, exe=exe, timeout_s=timeout_s, env=env)
    except MuseCliError as err:
        return _error("send", err.code, err.message, sent=False, thread=thread_id, room_state=room_state)
    data = None
    if (proc.stdout or "").strip():
        try:
            data = json.loads((proc.stdout or "").lstrip("\ufeff").strip())
        except json.JSONDecodeError:
            data = None
    auth_expired = False
    try:
        if proc.returncode == 0:
            data = _parse_json_output(proc, "send")
        elif isinstance(data, dict) and data.get("sent") is True:
            # 응답 대기 중 로그인이 만료되면 exit 2지만 sent=true와 note가 남는다(재전송 금지).
            auth_expired = True
        else:
            _raise_for_process(proc, "send")
    except MuseCliError as err:
        return _error("send", err.code, err.message, sent=False, thread=thread_id, room_state=room_state)
    if not isinstance(data, dict):
        return _error(
            "send", "muse_cli_invalid_json",
            "muse-cli send returned unexpected JSON shape",
            sent=False, thread=thread_id, room_state=room_state,
        )
    result = _send_result(data, thread_id, wait)
    if auth_expired:
        result["auth_expired"] = True
        result["warning"] = (
            "muse-cli login expired while waiting for the reply; "
            f"{AUTH_HINT} and check history before sending this again"
        )
    return result
