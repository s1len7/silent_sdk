"""remote-mcp MCP 클라이언트 연결·실행·해제 캡션.

`tools/silent-hub/core.py`의 공유 캡션 계약(`tmp/voice-caption.json`)에 기록하므로
윈도우 하단 오버레이(`control-chat-ui/caption.ps1`)와 TUI Nexus 캡션 줄이 같은 문구를
보여 준다. 클라이언트 라벨은 요청 헤더·initialize clientInfo에서만 안전하게 뽑고,
토큰·인증 헤더·요청 본문은 절대 캡션에 넣지 않는다. 음성 대화(녹음·재생) 캡션이
살아 있으면 그 단계를 덮어쓰지 않는다.

캡션에는 실제로 확보한 값만 싣는다: 누가/무엇(client 라벨·도구 이름), 어디서(신뢰하는
요청 헤더/소켓 주소에서 고른 접속 IP를 로컬·Tailscale·LAN·원격으로 구분하고 호스트
부분은 가린 최소 표기), 얼마나(세션 연결 시각부터 경과 시간). 경과 시간은 캡션이 떠 있는
동안 1초마다 갱신해 팝업과 TUI가 같이 늘어난다.

캡션과 별도로, 의미 있는 세션 전환(새 세션의 `initialize` 연결·알려진 세션의 `DELETE`
연결 해제)만 `tmp/mcp-session-event.json`에 단조 증가 seq와 같은 문구로 남긴다. 윈도우
트레이는 이 파일을 폴링해 새 이벤트를 정본 `Show-TrayNotice`(로그+풍선, Windows 알림음)
로 한 번만 띄운다. `tools/call`의 실행 종료나 1초 경과 시간 갱신 틱은 이 파일을 쓰지 않는다.
"""
from __future__ import annotations

import ipaddress
import math
import re
import sys
import threading
import time
import uuid
from pathlib import Path

TRAY_DIR = Path(__file__).resolve().parents[1]
if str(TRAY_DIR) not in sys.path:
    sys.path.insert(0, str(TRAY_DIR))
import core  # noqa: E402

DEFAULT_CLIENT_LABEL = "MCP client"
CAPTION_CLIENT_MAX_CHARS = 24
CAPTION_TOOL_MAX_CHARS = 40
CAPTION_TICK_STAGES = ("mcp_connected", "mcp_running")
_CLIENT_LABEL_RE = re.compile(r"[^\w .:@+\-]+", re.UNICODE)
_USER_AGENT_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._\-]*")
_TAILSCALE_V4 = ipaddress.ip_network("100.64.0.0/10")  # secret-ok: Tailscale CGNAT range, not a host IP
_TAILSCALE_V6 = ipaddress.ip_network("fd7a:115c:a1e0::/48")
_LAN_V4_NETS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("169.254.0.0/16"),
)
_LAN_V6_NETS = (
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
)
SOURCE_LOCAL = "로컬"
SOURCE_TAILSCALE = "TS"
SOURCE_LAN = "LAN"
SOURCE_REMOTE = "원격"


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


def _parse_ip(value):
    """IP 문자열을 정규화한다(대괄호·zone 제거, IPv4-mapped IPv6는 IPv4로). 실패 시 None."""
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not text:
        return None
    if text.startswith("[") and "]" in text:
        text = text[1:text.index("]")]
    text = text.split("%", 1)[0]
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        return None
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return addr


def _is_tailscale(addr):
    network = _TAILSCALE_V4 if addr.version == 4 else _TAILSCALE_V6
    return addr in network


def _is_lan(addr):
    networks = _LAN_V4_NETS if addr.version == 4 else _LAN_V6_NETS
    return any(addr in network for network in networks)


def _is_local_proxy_peer(addr):
    """전달 헤더를 신뢰할 수 있는 로컬/사설 프록시 peer인지 본다.

    Tailscale 클라이언트는 직접 붙는 클라이언트이므로 전달 헤더를 신뢰하지 않는다.
    """
    if addr.is_loopback or addr.is_link_local:
        return True
    return bool(_is_lan(addr) and not _is_tailscale(addr))


def resolve_client_ip(headers, peer_ip=""):
    """접속 IP를 고른다. 신뢰하는 peer(로컬·사설 프록시)면 X-Forwarded-For → X-Real-IP → 소켓 peer 순."""
    peer = _parse_ip(peer_ip)
    if peer is not None and _is_local_proxy_peer(peer):
        forwarded = header_value(headers, "X-Forwarded-For")
        for part in forwarded.split(","):
            ip = _parse_ip(part)
            if ip is not None:
                return str(ip)
        real_ip = _parse_ip(header_value(headers, "X-Real-IP"))
        if real_ip is not None:
            return str(real_ip)
    return str(peer) if peer is not None else ""


def mask_ip(addr):
    """호스트 식별 부분을 가리고 네트워크 앞부분만 남긴다(예: 100.64.*.*, fd7a:115c:*)."""
    if addr.version == 4:
        parts = str(addr).split(".")
        return f"{parts[0]}.{parts[1]}.*.*"
    groups = addr.exploded.split(":")
    return f"{groups[0]}:{groups[1]}:*"


def classify_ip(raw_ip):
    """IP를 로컬·Tailscale·LAN·원격으로 구분하고 최소 표기 문자열을 돌려준다. 잘못된 값은 빈 문자열."""
    addr = _parse_ip(raw_ip)
    if addr is None:
        return ""
    if addr.is_loopback:
        return f"{SOURCE_LOCAL} {addr}"
    if _is_tailscale(addr):
        return f"{SOURCE_TAILSCALE} {mask_ip(addr)}"
    if _is_lan(addr) or addr.is_link_local:
        return f"{SOURCE_LAN} {mask_ip(addr)}"
    return f"{SOURCE_REMOTE} {mask_ip(addr)}"


def caption_source(headers, peer_ip=""):
    """요청 헤더와 소켓 peer에서 캡션에 표시할 '어디서' 문자열을 만든다."""
    return classify_ip(resolve_client_ip(headers, peer_ip))


def caption_info(source="", since=None, now=None):
    """캡션 뒤에 붙는 추가 정보: 접속 위치와 경과 시간(있을 때만, 없는 값은 지어내지 않는다)."""
    parts = []
    source_text = core.normalize_caption_text(source)
    if source_text:
        parts.append(source_text)
    if since is not None:
        try:
            start = float(since)
        except (TypeError, ValueError):
            start = None
        if start is not None and math.isfinite(start):
            current = time.time() if now is None else float(now)
            elapsed = core.format_caption_elapsed(max(0.0, current - start))
            if elapsed:
                parts.append(elapsed)
    return " · ".join(parts)


def caption_enabled_from_config(config):
    """config의 caption_enabled를 해석한다. 없으면 켬, 문자열 "false" 같은 오타는 끈 것으로 본다."""
    if not isinstance(config, dict):
        return True
    if "caption_enabled" in config:
        return config.get("caption_enabled") is True
    return True


def prewarm_caption(config, base_dir=None):
    """서버 시작 시 캡션 오버레이를 미리 띄워 둔다(켜져 있을 때만, 실패는 삼킨다)."""
    if not caption_enabled_from_config(config):
        return None
    try:
        return core.spawn_caption_window(base_dir=base_dir)
    except Exception:
        return None


class ClientRegistry:
    """세션 ID별로 initialize 때 본 클라이언트 이름·연결 시각을 기억한다(오래된 것부터 버림)."""

    def __init__(self, max_sessions=64):
        self._lock = threading.Lock()
        self._sessions = {}
        self._max_sessions = max(1, int(max_sessions))

    def remember(self, session_id, label="", connected_at=None, source=""):
        if not session_id or not label:
            return
        with self._lock:
            previous = self._sessions.pop(session_id, None)
            previous_since = previous.get("connected_at") if previous else None
            since = previous_since if previous_since is not None else connected_at
            self._sessions[session_id] = {
                "label": label,
                "connected_at": since,
                "source": source or (previous.get("source") if previous else ""),
            }
            while len(self._sessions) > self._max_sessions:
                self._sessions.pop(next(iter(self._sessions)), None)

    def lookup(self, session_id):
        if not session_id:
            return ""
        with self._lock:
            entry = self._sessions.get(session_id)
            return entry.get("label", "") if entry else ""

    def connected_since(self, session_id):
        """세션 연결 시각(에폭 초). 모르는 세션이면 None(경과 시간을 지어내지 않는다)."""
        if not session_id:
            return None
        with self._lock:
            entry = self._sessions.get(session_id)
            return entry.get("connected_at") if entry else None

    def session_info(self, session_id):
        """세션 기록 사본(라벨·연결 시각·위치). 없으면 빈 dict."""
        if not session_id:
            return {}
        with self._lock:
            entry = self._sessions.get(session_id)
            return dict(entry) if entry else {}

    def forget(self, session_id):
        if not session_id:
            return
        with self._lock:
            self._sessions.pop(session_id, None)


class McpCaption:
    """MCP 이벤트를 공유 캡션으로 내보낸다. 캡션 실패는 예외를 밖으로 내지 않는다."""

    def __init__(self, enabled=True, base_dir=None, spawn_window=None, clock=None,
                 ticker=True, tick_interval=1.0):
        self.enabled = bool(enabled)
        self.base_dir = base_dir
        self._spawn = spawn_window if spawn_window is not None else self._spawn_shared_window
        self._clock = clock or time.time
        self._lock = threading.Lock()
        self._ticker = bool(ticker)
        self._tick_interval = max(0.05, float(tick_interval))
        self._tick_lock = threading.Lock()
        self._tick_record = None
        self._tick_thread = None
        self._event_seq = 0

    def now(self):
        """캡션 기록과 같은 시계(테스트에서 주입 가능)의 현재 시각."""
        return self._clock()

    def _spawn_shared_window(self):
        """wakeword와 같은 공용 헬퍼로 캡션 오버레이를 띄운다(살아 있으면 재사용)."""
        return core.spawn_caption_window(base_dir=self.base_dir)

    def _set_tick(self, record):
        """경과 시간을 갱신할 활성 레코드를 바꾼다. None이면 갱신을 멈춘다."""
        with self._tick_lock:
            self._tick_record = record
        if record is not None and self._ticker:
            self._ensure_tick_thread()

    def _ensure_tick_thread(self):
        with self._tick_lock:
            if self._tick_thread is not None and self._tick_thread.is_alive():
                return
            thread = threading.Thread(target=self._tick_loop, name="mcp-caption-ticker", daemon=True)
            self._tick_thread = thread
            thread.start()

    def _tick_loop(self):
        while True:
            time.sleep(self._tick_interval)
            with self._tick_lock:
                record = self._tick_record
            if record is None:
                continue
            try:
                updated = self._refresh_record(record)
            except Exception:
                updated = None
            if updated is None:
                with self._tick_lock:
                    if self._tick_record is record:
                        self._tick_record = None

    def _refresh_record(self, record):
        """활성 MCP 캡션의 경과 시간 문구를 다시 써서 갱신한다. 만료·다른 캡션이 덮으면 None."""
        if not isinstance(record, dict):
            return None
        now = self._clock()
        try:
            expires = float(record.get("expires_at") or 0)
        except (TypeError, ValueError):
            return None
        if now >= expires:
            return None
        meta = record.get("meta") if isinstance(record.get("meta"), dict) else {}
        token = meta.get("token")
        if not token:
            return None
        with self._lock:
            try:
                if core.caption_voice_active(now=now, base_dir=self.base_dir):
                    return None
                current = core.read_voice_caption(now=now, base_dir=self.base_dir)
            except Exception:
                return None
            current_meta = current.get("meta") if isinstance(current, dict) else None
            if not isinstance(current_meta, dict) or current_meta.get("token") != token:
                return None
            info = caption_info(meta.get("source", ""), meta.get("since"), now)
            try:
                updated = core.write_voice_caption(
                    record.get("stage", ""),
                    speaker=record.get("speaker", ""),
                    text=record.get("text", ""),
                    info=info,
                    meta=meta,
                    now=now,
                    expires_at=expires,
                    ttl=record.get("ttl"),
                    base_dir=self.base_dir,
                )
            except Exception:
                return None
        if not updated:
            return None
        record["label"] = updated["label"]
        record["updated_at"] = updated["updated_at"]
        record["expires_at"] = updated["expires_at"]
        return updated

    def _emit_event(self, kind, text, now=None):
        """세션 전환 이벤트를 단조 증가 seq로 tmp/mcp-session-event.json에 남긴다(실패는 삼킨다).

        self._lock 안에서만 부른다. 원격-mcp가 재시작돼도 파일의 마지막 seq 다음 번호를 써서
        트레이 폴링이 중복 없이 새 이벤트만 한 번 띄우게 한다.
        """
        try:
            current = core.read_mcp_session_event(base_dir=self.base_dir)
            file_seq = int(current["seq"]) if current else 0
            seq = max(file_seq, int(self._event_seq)) + 1
            record = core.write_mcp_session_event(
                kind, text, seq=seq, now=now, base_dir=self.base_dir
            )
        except Exception:
            return None
        if record:
            self._event_seq = seq
        return record

    def _write(self, stage, client, text="", source="", since=None, tick=False, notify=None):
        if not self.enabled:
            return None
        record = None
        with self._lock:
            try:
                now = self._clock()
                speaker = sanitize_client_label(client) or DEFAULT_CLIENT_LABEL
                detail = sanitize_tool_name(text) if text else ""
                source_text = core.normalize_caption_text(source)
                info = caption_info(source_text, since, now)
                if notify:
                    # 연결·해제 알림은 음성 우선 캡션 때문에 캡션 기록을 건너뛰어도 남긴다.
                    event_label = core.format_caption(stage, speaker, detail, info=info)
                    if event_label:
                        self._emit_event(notify, event_label, now=now)
                if core.caption_voice_active(now=now, base_dir=self.base_dir):
                    self._set_tick(None)
                    return None
                meta = None
                if source_text or since is not None:
                    meta = {"source": source_text, "since": since, "token": uuid.uuid4().hex}
                record = core.write_voice_caption(
                    stage,
                    speaker=speaker,
                    text=detail,
                    info=info,
                    meta=meta,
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
        if record and tick and record.get("meta"):
            self._set_tick(record)
        else:
            self._set_tick(None)
        return record

    def connected(self, client, source="", since=None, notify=True):
        return self._write(
            "mcp_connected", client, source=source, since=since, tick=True,
            notify="connected" if notify else None,
        )

    def running(self, client, tool_name="", source="", since=None):
        return self._write("mcp_running", client, text=tool_name or "", source=source, since=since, tick=True)

    def disconnected(self, client, source="", since=None, notify=False):
        return self._write(
            "mcp_disconnected", client, source=source, since=since, tick=False,
            notify="disconnected" if notify else None,
        )
