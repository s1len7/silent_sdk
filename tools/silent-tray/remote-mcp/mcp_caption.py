"""remote-mcp MCP 클라이언트 연결·실행·해제 캡션.

`tools/silent-tray/core.py`의 공유 캡션 계약(`tmp/voice-caption.json`)에 기록하므로
윈도우 하단 오버레이(`control-chat-ui/caption.ps1`)와 TUI Nexus 캡션 줄이 같은 문구를
보여 준다. 클라이언트 라벨은 요청 헤더·initialize clientInfo에서만 안전하게 뽑고,
토큰·인증 헤더·요청 본문은 절대 캡션에 넣지 않는다. 음성 대화(녹음·재생) 캡션이
살아 있으면 그 단계를 덮어쓰지 않는다.
"""
from __future__ import annotations

import re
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


class McpCaption:
    """MCP 이벤트를 공유 캡션으로 내보낸다. 캡션 실패는 예외를 밖으로 내지 않는다."""

    def __init__(self, enabled=True, base_dir=None, spawn_window=None, clock=None):
        self.enabled = bool(enabled)
        self.base_dir = base_dir
        self._spawn = spawn_window if spawn_window is not None else self._spawn_shared_window
        self._clock = clock or time.time
        self._lock = threading.Lock()

    def _spawn_shared_window(self):
        """wakeword와 같은 공용 헬퍼로 캡션 오버레이를 띄운다(PID 파일로 이전 창을 닫는다)."""
        return core.spawn_caption_window(base_dir=self.base_dir)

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
