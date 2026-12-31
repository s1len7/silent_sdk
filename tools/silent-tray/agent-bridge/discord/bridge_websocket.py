"""표준 라이브러리만으로 만든 RFC 6455 웹소켓 클라이언트 최소 구현.

기존 discord/bridge.py에서 분리한 모듈이다. 핸드셰이크·프레임·텍스트 메시지
조립만 맡고, Gateway 프로토콜은 bridge_gateway.py에 있다.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import ssl
import struct
import threading
import urllib.parse

from bridge_config import USER_AGENT


_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
OP_CONTINUATION = 0x0
OP_TEXT = 0x1
OP_BINARY = 0x2
OP_CLOSE = 0x8
OP_PING = 0x9
OP_PONG = 0xA


class GatewayClosed(Exception):
    """Gateway 연결이 닫혔다. code가 종료 코드다."""

    def __init__(self, code: int | None, reason: str = ""):
        super().__init__(f"gateway closed code={code} {reason}".strip())
        self.code = code
        self.reason = reason


def encode_frame(opcode: int, payload: bytes, *, mask_key: bytes | None = None) -> bytes:
    """클라이언트 프레임 하나를 만든다. 클라이언트 프레임은 항상 마스킹한다."""
    if mask_key is None:
        mask_key = os.urandom(4)
    header = bytearray([0x80 | opcode])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length <= 0xFFFF:
        header.append(0x80 | 126)
        header += struct.pack("!H", length)
    else:
        header.append(0x80 | 127)
        header += struct.pack("!Q", length)
    header += mask_key
    masked = bytes(byte ^ mask_key[index % 4] for index, byte in enumerate(payload))
    return bytes(header) + masked


def decode_frame_header(first: int, second: int) -> tuple[bool, int, bool, int]:
    """프레임 앞 2바이트에서 (fin, opcode, masked, length_code)를 뽑는다."""
    return bool(first & 0x80), first & 0x0F, bool(second & 0x80), second & 0x7F


class WebSocketConnection:
    """소켓 하나를 감싼 웹소켓 연결. 텍스트 메시지 단위로 주고받는다."""

    def __init__(self, sock: socket.socket, buffered):
        self._sock = sock
        self._buffered = buffered
        self._send_lock = threading.Lock()
        self._closed = False

    @classmethod
    def connect(cls, url: str, *, timeout_sec: int = 30) -> "WebSocketConnection":
        parsed = urllib.parse.urlparse(url)
        if parsed.scheme not in ("ws", "wss"):
            raise ValueError(f"Unsupported gateway URL scheme: {parsed.scheme}")
        host = parsed.hostname or ""
        port = parsed.port or (443 if parsed.scheme == "wss" else 80)
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"
        sock = socket.create_connection((host, port), timeout=timeout_sec)
        try:
            if parsed.scheme == "wss":
                context = ssl.create_default_context()
                sock = context.wrap_socket(sock, server_hostname=host)
            sock.settimeout(timeout_sec)
            buffered = sock.makefile("rb")
            key = base64.b64encode(os.urandom(16)).decode("ascii")
            request = (
                f"GET {path} HTTP/1.1\r\n"
                f"Host: {host}:{port}\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Key: {key}\r\n"
                "Sec-WebSocket-Version: 13\r\n"
                f"User-Agent: {USER_AGENT}\r\n"
                "\r\n"
            )
            sock.sendall(request.encode("ascii"))
            status_line = buffered.readline(8192).decode("iso-8859-1").strip()
            headers: dict[str, str] = {}
            while True:
                line = buffered.readline(8192).decode("iso-8859-1")
                if line in ("\r\n", "\n", ""):
                    break
                name, _, value = line.partition(":")
                headers[name.strip().lower()] = value.strip()
            if " 101" not in status_line:
                raise GatewayClosed(None, f"handshake failed: {status_line}")
            expected = base64.b64encode(
                hashlib.sha1((key + _WS_GUID).encode("ascii")).digest()
            ).decode("ascii")
            if headers.get("sec-websocket-accept") != expected:
                raise GatewayClosed(None, "handshake failed: bad Sec-WebSocket-Accept")
            sock.settimeout(None)
            return cls(sock, buffered)
        except BaseException:
            try:
                sock.close()
            except OSError:  # 정리 실패와 무관하게 원래 예외를 올린다
                pass
            raise

    def set_timeout(self, timeout_sec: float | None) -> None:
        self._sock.settimeout(timeout_sec)

    def _read_exact(self, count: int) -> bytes:
        chunks = []
        remaining = count
        while remaining > 0:
            chunk = self._buffered.read(remaining)
            if not chunk:
                raise GatewayClosed(None, "connection closed by peer")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def send_frame(self, opcode: int, payload: bytes) -> None:
        frame = encode_frame(opcode, payload)
        with self._send_lock:
            self._sock.sendall(frame)

    def send_json(self, payload: dict) -> None:
        self.send_frame(OP_TEXT, json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def recv_json(self) -> dict:
        """텍스트 메시지 하나를 받아 JSON으로 돌려준다. ping에는 pong으로 답한다."""
        assembled = bytearray()
        while True:
            first, second = self._read_exact(2)
            fin, opcode, masked, length_code = decode_frame_header(first, second)
            if length_code == 126:
                length = struct.unpack("!H", self._read_exact(2))[0]
            elif length_code == 127:
                length = struct.unpack("!Q", self._read_exact(8))[0]
            else:
                length = length_code
            mask_key = self._read_exact(4) if masked else None
            payload = self._read_exact(length) if length else b""
            if mask_key:
                payload = bytes(
                    byte ^ mask_key[index % 4] for index, byte in enumerate(payload)
                )
            if opcode == OP_PING:
                self.send_frame(OP_PONG, payload)
                continue
            if opcode == OP_PONG:
                continue
            if opcode == OP_CLOSE:
                code = struct.unpack("!H", payload[:2])[0] if len(payload) >= 2 else None
                reason = payload[2:].decode("utf-8", "replace") if len(payload) > 2 else ""
                raise GatewayClosed(code, reason)
            if opcode in (OP_TEXT, OP_BINARY, OP_CONTINUATION):
                assembled += payload
                if fin:
                    return json.loads(bytes(assembled).decode("utf-8"))
                continue
            raise GatewayClosed(None, f"unknown websocket opcode {opcode}")

    def close(self, code: int = 4000) -> None:
        """연결을 닫는다. resume하려면 1000·1001이 아닌 코드를 쓴다."""
        if self._closed:
            return
        self._closed = True
        try:
            self.send_frame(OP_CLOSE, struct.pack("!H", code))
        except OSError:  # 닫기 전송 실패는 아래 소켓 정리를 계속한다
            pass
        try:
            self._sock.shutdown(socket.SHUT_RDWR)
        except OSError:  # 이미 끊긴 소켓이어도 닫기를 계속한다
            pass
        try:
            self._sock.close()
        except OSError:  # 소켓 닫기 실패는 버퍼 정리를 막지 않는다
            pass
        try:
            self._buffered.close()
        except (OSError, ValueError):  # 버퍼가 이미 닫혔으면 여기서 정리를 마친다
            pass
