#!/usr/bin/env python3
"""Generic Windows Desktop Chat App UI Automation MCP server & CLI.

Works with any desktop chat app described by profiles/<name>.json
(e.g. pickle, muse, chatgpt, claude).

Modes:
  1. stdio MCP server:
     python tools/silent-tray/control-chat-ui/server.py --profile muse
  2. CLI mode (used by pickle-remote-bridge /mcp):
     python tools/silent-tray/control-chat-ui/server.py --cli status --profile muse
     python tools/silent-tray/control-chat-ui/server.py --cli inspect --profile muse --limit 60
     python tools/silent-tray/control-chat-ui/server.py --cli read --profile muse --count 10
     python tools/silent-tray/control-chat-ui/server.py --cli send --profile muse --text "hello"
"""

import argparse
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
PROFILES_DIR = HERE / "profiles"
WORKER = HERE / "control_chat_ui.ps1"
TASK_NAME = "control-chat-ui worker"
STATE_DIR = Path(tempfile.gettempdir()) / "control-chat-ui"
TIMEOUT_SECONDS = 90
PROFILE_NAME_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")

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
]


def _log(msg: str) -> None:
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    sys.stderr.write(f"{ts} [silent_sdk][control-chat-ui] {msg}\n")
    sys.stderr.flush()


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


def _compact_read_result(data: dict) -> dict:
    """Truncate read message rows so bridge 16KB output limit never splits JSON."""
    msgs = data.get("messages")
    if not isinstance(msgs, list):
        return data
    compacted: list[str] = []
    truncated = False
    for m in msgs:
        s = str(m)
        if len(s) > MAX_READ_ROW_CHARS:
            s = s[:MAX_READ_ROW_CHARS] + "..."
            truncated = True
        compacted.append(s)
    # Also ensure serialized ASCII JSON fits safely inside 16KB bridge cap
    while compacted and len(json.dumps(compacted, ensure_ascii=True)) > MAX_READ_TOTAL_CHARS:
        compacted.pop(0)
        truncated = True
    out = dict(data)
    out["messages"] = compacted
    if truncated:
        out["truncated"] = True
    return out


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

    STATE_DIR.mkdir(parents=True, exist_ok=True)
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
                if action == "read" and isinstance(data, dict):
                    data = _compact_read_result(data)
                _log(f"worker done profile={profile_name} action={action} ok={data.get('ok')}")
                (STATE_DIR / f"launch-{request_file.stem}.vbs").unlink(missing_ok=True)
                return data
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass
        time.sleep(0.5)
    _log(f"worker timeout profile={profile_name} action={action}")
    return {"ok": False, "action": action, "profile": profile_name, "error": "worker timeout"}


def call_tool(name: str, arguments: dict, default_profile: str = "") -> dict:
    profile = str(arguments.get("profile") or default_profile).strip()
    if not profile:
        return {"ok": False, "error": "profile is required"}
    if name == "chat_status":
        return run_worker("status", profile)
    if name == "chat_inspect":
        return run_worker("inspect", profile, limit=arguments.get("limit", 60))
    if name == "chat_list_rooms":
        return run_worker("list_rooms", profile)
    if name == "chat_select_room":
        room = str(arguments.get("room", "")).strip()
        if not room:
            return {"ok": False, "error": "room is empty"}
        return run_worker("select_room", profile, room=room)
    if name == "chat_voice":
        return run_worker("voice", profile)
    if name == "chat_read":
        return run_worker("read", profile, count=arguments.get("count", 10), room=arguments.get("room", ""))
    if name == "chat_send":
        try:
            if load_profile(profile).get("send_enabled") is False:
                return {
                    "ok": False,
                    "profile": profile,
                    "error": "profile is read-only; sending is disabled",
                    "can_send": False,
                }
        except (ValueError, FileNotFoundError):
            pass
        text = str(arguments.get("text", "")).strip()
        if not text:
            return {"ok": False, "profile": profile, "error": "text is empty"}
        return run_worker("send", profile, text=text)
    return {"ok": False, "error": f"unknown tool: {name}"}


def handle(request: dict, default_profile: str = "") -> dict | None:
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
    parser.add_argument("action", choices=["status", "inspect", "read", "send", "voice", "profiles", "list-rooms", "select-room"])
    parser.add_argument("--profile", type=str, default="")
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--limit", type=int, default=60)
    parser.add_argument("--text", type=str, default="")
    parser.add_argument("--room", type=str, default="")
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
    )
    sys.stdout.write(json.dumps(result, ensure_ascii=True) + "\n")
    sys.stdout.flush()
    return 0 if result.get("ok", False) else 1


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "--cli":
        sys.exit(run_cli(sys.argv[2:]))

    parser = argparse.ArgumentParser(description="Generic desktop chat app UI Automation MCP server")
    parser.add_argument("--profile", type=str, default="", help="Default app profile name")
    args = parser.parse_args()

    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            continue
        response = handle(request, default_profile=args.profile)
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=True) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
