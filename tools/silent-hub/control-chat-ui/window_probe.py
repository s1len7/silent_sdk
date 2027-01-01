#!/usr/bin/env python3
"""Cross-platform window caption probe (silent-hub UI detection single canonical module).

Uniform API:
  - `platform_backend()` -> `"windows"` | `"macos"` | `"linux"` | `"unsupported"`
  - `list_windows()` -> `[{"id", "title", "app", "pid", "backend"}, ...]`
  - `find_window_by_caption(pattern)` -> first matching window dict or None

Backends:
  - Windows: PowerShell/Win32 window titles (same `Get-Process` MainWindowTitle path
    used by `control_chat_ui.ps1::Get-VisibleWindowList`; behavior unchanged).
  - macOS: `osascript` (System Events) window listing. Without Accessibility
    permission it returns [] gracefully.
  - Linux: `wmctrl -lp` -> `xdotool search` -> AT-SPI (`pyatspi`) fallback. Headless
    sessions or missing tools return [] gracefully.

Every external command is an argv list (`shell=False`) with a timeout; no backend
raises on missing helpers, missing permissions, or empty output.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

CREATE_NO_WINDOW = 0x08000000
WINDOW_TIMEOUT_SECONDS = 8
MAX_WINDOWS = 200

_WINDOWS_WINDOW_SCRIPT = (
    "$w=@(Get-Process -ErrorAction SilentlyContinue | "
    "Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle } | "
    "ForEach-Object { @{id=[string]$_.MainWindowHandle.ToInt64(); "
    "title=[string]$_.MainWindowTitle; app=[string]$_.ProcessName; pid=[int]$_.Id} });"
    "ConvertTo-Json -InputObject $w -Depth 3 -Compress"
)

_MACOS_WINDOW_SCRIPT = (
    'tell application "System Events"\n'
    '  set out to ""\n'
    '  repeat with p in (every process whose background only is false)\n'
    '    try\n'
    '      set appName to name of p\n'
    '      set appPid to unix id of p\n'
    '      repeat with w in windows of p\n'
    '        try\n'
    '          set wName to name of w\n'
    '          if wName is not missing value then\n'
    '            set out to out & appPid & tab & appName & tab & wName & linefeed\n'
    '          end if\n'
    '        end try\n'
    '      end repeat\n'
    '    end try\n'
    '  end repeat\n'
    '  return out\n'
    'end tell'
)

_WMCTRL_LINE_RE = re.compile(
    r"^(0x[0-9a-fA-F]+)\s+(-?\d+)\s+(?:(?P<pid>\d+)\s+)?(?P<host>\S+)\s+(?P<title>.+?)\s*$")


def platform_backend():
    """Return the window-probe backend name for the running OS."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("linux"):
        return "linux"
    return "unsupported"


def _run(argv, timeout=WINDOW_TIMEOUT_SECONDS):
    """Run an argv command without a shell. Returns (returncode, stdout, stderr)."""
    kwargs = {
        "capture_output": True,
        "text": True,
        "errors": "replace",
        "timeout": timeout,
        "shell": False,
    }
    if os.name == "nt":
        kwargs["creationflags"] = CREATE_NO_WINDOW
    try:
        res = subprocess.run(argv, **kwargs)
    except (OSError, subprocess.SubprocessError):
        return 127, "", "command unavailable"
    return res.returncode, res.stdout or "", res.stderr or ""


def _json_or_none(text):
    raw = str(text or "").lstrip("\ufeff").strip()
    if not raw:
        return None
    try:
        return json.loads(raw)
    except (ValueError, TypeError):
        return None


def _int_or_none(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _windows_executable():
    return (shutil.which("powershell.exe") or shutil.which("powershell")
            or shutil.which("pwsh"))


def parse_windows_json(text):
    """Parse the PowerShell window-list JSON into normalized window dicts."""
    data = _json_or_none(text)
    if isinstance(data, dict):
        data = [data]
    windows = []
    for item in data or []:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()
        if not title:
            continue
        windows.append({
            "id": str(item.get("id") or ""),
            "title": title,
            "app": str(item.get("app") or ""),
            "pid": _int_or_none(item.get("pid")),
            "backend": "windows",
        })
    return windows


def _list_windows_windows():
    exe = _windows_executable()
    if not exe:
        return []
    rc, out, _err = _run(
        [exe, "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-Command", _WINDOWS_WINDOW_SCRIPT])
    if rc != 0:
        return []
    return parse_windows_json(out)


def parse_macos_output(text):
    """Parse `osascript` tab-separated (pid, app, title) lines."""
    windows = []
    for line in str(text or "").splitlines():
        parts = line.rstrip("\r").split("\t", 2)
        if len(parts) < 3:
            continue
        pid_text, app, title = parts
        title = title.strip()
        if not title:
            continue
        windows.append({
            "id": str(_int_or_none(pid_text) or ""),
            "title": title,
            "app": app.strip(),
            "pid": _int_or_none(pid_text),
            "backend": "macos",
        })
    return windows


def _list_windows_macos():
    exe = shutil.which("osascript")
    if not exe:
        return []
    rc, out, _err = _run([exe, "-e", _MACOS_WINDOW_SCRIPT])
    if rc != 0:
        return []
    return parse_macos_output(out)


def parse_wmctrl_output(text):
    """Parse `wmctrl -lp` (id desktop pid host title) or `wmctrl -l` lines."""
    windows = []
    for line in str(text or "").splitlines():
        match = _WMCTRL_LINE_RE.match(line.strip())
        if not match:
            continue
        title = match.group("title").strip()
        if not title:
            continue
        pid = _int_or_none(match.group("pid"))
        windows.append({
            "id": match.group(1),
            "title": title,
            "app": _linux_app_name(pid),
            "pid": pid,
            "backend": "linux",
        })
    return windows


def _linux_app_name(pid):
    if not pid:
        return ""
    try:
        with open(f"/proc/{int(pid)}/comm", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def _list_windows_wmctrl():
    exe = shutil.which("wmctrl")
    if not exe:
        return []
    rc, out, _err = _run([exe, "-lp"])
    if rc != 0:
        return []
    return parse_wmctrl_output(out)


def _list_windows_xdotool():
    exe = shutil.which("xdotool")
    if not exe:
        return []
    rc, out, _err = _run([exe, "search", "--onlyvisible", "--name", ".*"])
    if rc != 0:
        return []
    windows = []
    for wid in out.split():
        if not wid.isdigit():
            continue
        rc_name, name, _err = _run([exe, "getwindowname", wid])
        if rc_name != 0:
            continue
        title = name.strip()
        if not title:
            continue
        pid = None
        rc_pid, pid_out, _err = _run([exe, "getwindowpid", wid])
        if rc_pid == 0 and pid_out.strip().isdigit():
            pid = int(pid_out.strip())
        windows.append({
            "id": wid,
            "title": title,
            "app": _linux_app_name(pid),
            "pid": pid,
            "backend": "linux",
        })
        if len(windows) >= MAX_WINDOWS:
            break
    return windows


def _list_windows_atspi():
    try:
        import pyatspi  # type: ignore  # noqa: PLC0415
    except Exception:  # pyatspi 미설치 환경(대부분)은 빈 목록
        return []
    windows = []
    try:
        desktop = pyatspi.Registry.getDesktop(0)
        for app in desktop:
            if app is None:
                continue
            try:
                app_name = str(app.name or "")
            except Exception:  # 접근성 트리 조회 실패 앱은 건너뛴다
                app_name = ""
            for child in app:
                try:
                    role = child.getRole()
                    if role not in (pyatspi.ROLE_FRAME, pyatspi.ROLE_DIALOG,
                                    pyatspi.ROLE_WINDOW):
                        continue
                    title = str(child.name or "").strip()
                    if not title:
                        continue
                    pid = None
                    try:
                        pid = _int_or_none(child.get_process_id())
                    except Exception:  # 일부 AT-SPI 구현은 pid 조회를 지원하지 않는다
                        pid = None
                    windows.append({
                        "id": str(pid or ""),
                        "title": title,
                        "app": app_name,
                        "pid": pid,
                        "backend": "linux",
                    })
                    if len(windows) >= MAX_WINDOWS:
                        return windows
                except Exception:  # 창 하나 조회 실패는 다음 창으로 넘긴다
                    continue
    except Exception:  # AT-SPI 데몬 미실행 등은 빈 목록
        return []
    return windows


def _list_windows_linux():
    for backend_fn in (_list_windows_wmctrl, _list_windows_xdotool, _list_windows_atspi):
        try:
            windows = backend_fn()
        except Exception:  # 개별 백엔드 실패는 다음 폴백으로 넘긴다
            windows = []
        if windows:
            return windows[:MAX_WINDOWS]
    return []


def list_windows():
    """List visible titled windows for the running OS. Never raises."""
    backend = platform_backend()
    try:
        if backend == "windows":
            windows = _list_windows_windows()
        elif backend == "macos":
            windows = _list_windows_macos()
        elif backend == "linux":
            windows = _list_windows_linux()
        else:
            windows = []
    except Exception:  # 어떤 백엔드 오류도 호출자를 깨지 않고 빈 목록으로 폴백
        windows = []
    return windows[:MAX_WINDOWS]


def _compile_caption_pattern(pattern):
    text = str(pattern or "")
    if not text:
        return None
    try:
        return re.compile(text, re.IGNORECASE)
    except re.error:
        return re.compile(re.escape(text), re.IGNORECASE)


def find_window_by_caption(pattern, windows=None):
    """Find the first window whose title matches `pattern` (case-insensitive regex)."""
    regex = _compile_caption_pattern(pattern)
    if regex is None:
        return None
    if windows is None:
        windows = list_windows()
    for window in windows or []:
        if isinstance(window, dict) and regex.search(str(window.get("title") or "")):
            return window
    return None
