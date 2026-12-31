"""remote-mcp MCP 클라이언트 연결·실행·해제 캡션.

`tools/silent-tray/core.py`의 공유 캡션 계약(`tmp/voice-caption.json`)에 기록하므로
윈도우 하단 오버레이(`control-chat-ui/caption.ps1`)와 TUI Nexus 캡션 줄이 같은 문구를
보여 준다. 클라이언트 라벨은 요청 헤더·initialize clientInfo에서만 안전하게 뽑고,
토큰·인증 헤더·요청 본문은 절대 캡션에 넣지 않는다. 음성 대화(녹음·재생) 캡션이
살아 있으면 그 단계를 덮어쓰지 않는다.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

TRAY_DIR = Path(__file__).resolve().parents[1]
if str(TRAY_DIR) not in sys.path:
    sys.path.insert(0, str(TRAY_DIR))
import core  # noqa: E402

DEFAULT_CLIENT_LABEL = "MCP client"
CAPTION_CLIENT_MAX_CHARS = 24
CAPTION_TOOL_MAX_CHARS = 40
_CLIENT_LABEL_RE = re.compile(r"[^\w .:@+\-]+", re.UNICODE)
_USER_AGENT_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]*")


def sanitize_client_label(value, max_chars=CAPTION_CLIENT_MAX_CHARS):
    """클라이언트 표시 이름을 캡션 한 줄에 안전한 짧은 라벨로 정리한다."""
    text = core.normalize_caption_text(value)
    text = _CLIENT_LABEL_RE.sub(" ", text)
    text = " ".join(text.split()).strip(" .:-")
    if not text:
        return ""
    if max_chars > 0 and len(text) > max_chars:
        text = text[:max_chars].rstrip(" .:-")
    return text


def sanitize_tool_name(value, max_chars=CAPTION_TOOL_MAX_CHARS):
    """도구 이름도 같은 규칙으로 정리한다. 허용 문자만 남기고 길이를 자른다."""
    return sanitize_client_label(value, max_chars=max_chars)


def header_value(headers, name):
    """HTTPMessage(대소문자 무시)와 일반 dict 모두에서 헤더 값을 읽는다."""
    if headers is None:
        return ""
    try:
        value = headers.get(name)
        if value:
            return str(value)
    except Exception:
        return ""
    if isinstance(headers, dict):
        lowered = name.lower()
        for key, value in headers.items():
            if str(key).lower() == lowered and value:
                return str(value)
    return ""


def client_name_from_header(headers):
    """`X-Client-Name` 헤더에서 정리된 라벨을 읽는다. 없거나 비면 빈 문자열."""
    return sanitize_client_label(header_value(headers, "X-Client-Name"))


def user_agent_label(headers):
    """`User-Agent` 첫 제품 토큰(버전·주석 제거)을 정리해 돌려준다."""
    raw = core.normalize_caption_text(header_value(headers, "User-Agent"))
    if not raw:
        return ""
    token = raw.split(" ", 1)[0].split("(", 1)[0].split("/", 1)[0]
    match = _USER_AGENT_TOKEN_RE.match(token)
    if not match:
        return ""
    return sanitize_client_label(match.group(0))


def resolve_client_label(headers, session_id="", client_info_name="", registry=None):
    """라벨 우선순위: X-Client-Name → initialize clientInfo.name(세션 캐시) → User-Agent 토큰 → 기본값."""
    label = client_name_from_header(headers)
    if label:
        return label
    label = sanitize_client_label(client_info_name)
    if label:
        return label
    if registry is not None and session_id:
        cached = registry.lookup(session_id)
        if cached:
            return cached
    label = user_agent_label(headers)
    if label:
        return label
    return DEFAULT_CLIENT_LABEL


class ClientRegistry:
    """세션 ID별로 initialize 때 본 클라이언트 이름을 기억한다(오래된 것부터 버림)."""

    def __init__(self, max_sessions=64):
        self._lock = threading.Lock()
        self._labels = {}
        self._max_sessions = max(1, int(max_sessions))

    def remember(self, session_id, label):
        if not session_id or not label:
            return
        with self._lock:
            self._labels.pop(session_id, None)
            self._labels[session_id] = label
            while len(self._labels) > self._max_sessions:
                self._labels.pop(next(iter(self._labels)), None)

    def lookup(self, session_id):
        if not session_id:
            return ""
        with self._lock:
            return self._labels.get(session_id, "")

    def forget(self, session_id):
        if not session_id:
            return
        with self._lock:
            self._labels.pop(session_id, None)


_caption_proc_lock = threading.Lock()
_caption_proc = None


def caption_script_path():
    return Path(__file__).resolve().parents[1] / "control-chat-ui" / "caption.ps1"


def stop_caption_window():
    """이전에 띄운 MCP 캡션 오버레이 프로세스를 닫는다."""
    global _caption_proc
    proc = _caption_proc
    _caption_proc = None
    if proc is None or proc.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        else:
            proc.terminate()
    except Exception:
        pass


def spawn_caption_window(state_path=None):
    """공유 캡션 파일을 윈도우 하단 오버레이로 띄운다(윈도우에서만, 비차단·창 없음)."""
    global _caption_proc
    if os.name != "nt":
        return None
    script = caption_script_path()
    path = state_path or core.voice_caption_path()
    with _caption_proc_lock:
        stop_caption_window()
        try:
            _caption_proc = subprocess.Popen(
                [
                    "conhost.exe",
                    "--headless",
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(script),
                    "-StatePath",
                    str(path),
                ],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            _caption_proc = None
        return _caption_proc


class McpCaption:
    """MCP 이벤트를 공유 캡션으로 내보낸다. 캡션 실패는 예외를 밖으로 내지 않는다."""

    def __init__(self, enabled=True, base_dir=None, spawn_window=None, clock=None):
        self.enabled = bool(enabled)
        self.base_dir = base_dir
        self._spawn = spawn_window if spawn_window is not None else spawn_caption_window
        self._clock = clock or time.time
        self._lock = threading.Lock()

    def _write(self, stage, client, text=""):
        if not self.enabled:
            return None
        with self._lock:
            try:
                now = self._clock()
                if core.caption_voice_active(now=now, base_dir=self.base_dir):
                    return None
                speaker = sanitize_client_label(client) or DEFAULT_CLIENT_LABEL
                record = core.write_voice_caption(
                    stage,
                    speaker=speaker,
                    text=sanitize_tool_name(text) if text else "",
                    now=now,
                    base_dir=self.base_dir,
                )
            except Exception:
                return None
            if record:
                try:
                    self._spawn()
                except Exception:
                    pass
            return record

    def connected(self, client):
        return self._write("mcp_connected", client)

    def running(self, client, tool_name=""):
        return self._write("mcp_running", client, text=tool_name or "")

    def disconnected(self, client):
        return self._write("mcp_disconnected", client)
