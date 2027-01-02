# GLaSSIST 애니메이션 웹소켓 상태 구독 (표준 라이브러리만 사용)
# 백엔드가 glassist일 때만 monitor-server가 배경 스레드로 돌린다.
# 빌트인 웨이크워드 경로(voice-state.txt 쓰기 주체)는 건드리지 않는다.
# 상태 매핑: listening->LISTENING, processing/responding->PROCESSING, 그 외->IDLE
import base64
import json
import os
import socket
import struct
import threading
import time

import core

GLASSIST_ANIMATION_PORT = 8766
RECONNECT_SECONDS = 5
MAX_RECONNECT_SECONDS = 60
IDLE_CHECK_SECONDS = 30
STATE_MAP = {
    "listening": "LISTENING",
    "processing": "PROCESSING",
    "responding": "PROCESSING",
}
_started = False
_lock = threading.Lock()


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    return buf


def _read_frame(sock):
    head = _recv_exact(sock, 2)
    length = head[1] & 0x7F
    if length == 126:
        length = struct.unpack(">H", _recv_exact(sock, 2))[0]
    elif length == 127:
        length = struct.unpack(">Q", _recv_exact(sock, 8))[0]
    return _recv_exact(sock, length) if length else b""


def _connect(port):
    sock = socket.create_connection(("127.0.0.1", port), timeout=5)
    key = base64.b64encode(os.urandom(16)).decode()
    req = (
        f"GET / HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
        "Upgrade: websocket\r\nConnection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n"
    )
    sock.sendall(req.encode())
    resp = b""
    while b"\r\n\r\n" not in resp:
        chunk = sock.recv(4096)
        if not chunk:
            raise ConnectionError("handshake closed")
        resp += chunk
    if b"101" not in resp.split(b"\r\n", 1)[0]:
        raise ConnectionError("handshake rejected")
    sock.settimeout(None)
    return sock


def _apply(state):
    core.write_voice_state(STATE_MAP.get(str(state).lower(), "IDLE"))
    core.write_voice_diagnostics({
        "updated_at": time.time(),
        "last_score": state,
        "threshold": "-",
        "last_detected_at": time.time() if state == "listening" else None,
        "backend": "glassist",
    })


def _backend_active(config_path):
    """활성 음성 백엔드가 glassist일 때만 상태 구독을 연결한다."""
    if config_path is None:
        return True
    try:
        return core.get_voice_backend(config_path) == "glassist"
    except Exception:  # 설정 없음·손상·잘못된 값은 비활성으로 보고 재연결하지 않는다
        return False


def next_backoff(seconds):
    """연결 실패 재시도 간격: 5초에서 시작해 2배씩 늘리고 최대 60초로 묶는다."""
    return min(max(seconds * 2, RECONNECT_SECONDS), MAX_RECONNECT_SECONDS)


def _loop(port, config_path=None):
    backoff = RECONNECT_SECONDS
    while True:
        if not _backend_active(config_path):
            # 백엔드가 builtin이면 GLaSSIST 연결을 시도하지 않고 가끔만 다시 확인한다.
            backoff = RECONNECT_SECONDS
            time.sleep(IDLE_CHECK_SECONDS)
            continue
        sock = None
        try:
            sock = _connect(port)
            backoff = RECONNECT_SECONDS
            while True:
                payload = _read_frame(sock)
                try:
                    data = json.loads(payload.decode("utf-8", "replace"))
                except ValueError:
                    continue
                if data.get("type") == "state_change":
                    _apply(data.get("state") or "hidden")
        except Exception:
            delay = backoff
            backoff = next_backoff(backoff)
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass  # 이미 닫힌 소켓 정리는 무시한다
        time.sleep(delay)


def start_glassist_state_loop(port=GLASSIST_ANIMATION_PORT, config_path=None):
    global _started
    with _lock:
        if _started:
            return False
        _started = True
    threading.Thread(target=_loop, args=(port, config_path), daemon=True,
                     name="glassist-state").start()
    return True
