# Monitor page server for tools/silent-hub.
# Python standard library only. Serves a mobile page listing the services
# from tray-config.json and lets a phone on the same Wi-Fi start/stop them
# through their scheduled tasks. Monitoring (page + status) is open on the
# LAN; start/stop needs authentication: the ?t=<token> from
# monitor-token.txt, an ID/password login (monitor-auth.json, hashed), or
# the remembered-device cookie issued after either login.
import argparse
import ipaddress
import base64
import getpass
import gzip
import hashlib
import ctypes
import ctypes.wintypes as wt
import hmac
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "silent-log"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402
import macros  # noqa: E402
import silent_log  # noqa: E402
from web import tui_page  # noqa: E402

silent_log.configure(module="silent-hub", file="")

# pythonw 헤드리스 실행에서는 stderr가 버려지므로 GET 실패 로그가 사라진다.
# 실제 서버 기동(main)에서만 트레이 로그와 같은 tmp/logs 아래 파일로 남긴다.
# import만 하는 테스트가 저장소 tmp/logs를 오염시키지 않게 분리한다 (이슈 #200).
LOG_FILE = Path(__file__).resolve().parents[2] / "tmp" / "logs" / "monitor-server.log"


def configure_log_file():
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"monitor-server log dir unavailable: {exc}", file=sys.stderr)
        return
    silent_log.configure(module="silent-hub", file=str(LOG_FILE))

HERE = core.HERE
PROTECTED_TASKS = core.PROTECTED_TASKS
CACHE_SECONDS = core.CACHE_SECONDS
COOKIE_NAME = "tray_monitor_auth"
COOKIE_DAYS = 180
PBKDF2_ROUNDS = 200_000
MACRO_NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
# M11 2단계 파일 쓰기 라우트(POST): 모두 authenticated(query) + Origin 검사를 통과해야 한다.
M11_WRITE_ROUTES = {
    "/api/m11/copy": "copy",
    "/api/m11/move": "move",
    "/api/m11/rename": "rename",
    "/api/m11/mkdir": "mkdir",
    "/api/m11/delete": "delete",
}
# M11 3단계 CLI 에이전트 라우트(POST): 쓰기 라우트와 같은 순서로 Origin → authenticated 검사.
M11_AGENT_ROUTES = {"/api/m11/agent": "agent"}
# 요청 경계 보호: 헤더만 보내고 멈춘 연결(slowloris)이 핸들러 스레드·FD를 무기한 잡지 않게
# 소켓 읽기 타임아웃을 두고(장기 스트림·SSE 라우트 없음), JSON 본문은 정상 요청 여유분
# 256 KiB(remote-mcp와 동일)까지만 읽는다. Content-Length가 잘못되면 400, 넘으면 413.
REQUEST_TIMEOUT_SECONDS = 15
MAX_BODY_BYTES = 256 * 1024
TASK_CACHE_SECONDS = core.TASK_CACHE_SECONDS


class RequestBodyError(Exception):
    """요청 본문 경계 오류(응답 코드와 메시지를 함께 가진다)."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message

ps_quote = core.ps_quote
run_ps = core.run_ps
load_config = core.load_config
expand_proc_names = core.expand_proc_names
list_processes = core.list_processes
refresh_task_states = core.refresh_task_states
task_states = core.task_states
query_system = core.query_system
port_ok = core.port_ok
find_matches = core.find_matches
refresh_overview = core.refresh_overview
overview = core.overview
find_service = core.find_service
start_service = core.start_service
stop_service = core.stop_service


def read_ssh_status(config_path):
    return core.read_ssh_status(config_path, base_dir=HERE)


def build_status(config_path, force=False):
    # /api/status는 5초마다 폴링되므로 overview를 강제로 다시 조회하지 않는다(캐시값 사용).
    return core.build_status(config_path, force=force, base_dir=HERE,
                             include_overview=False)


def load_auth(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_auth(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


def set_user(path, user_id, password):
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                 PBKDF2_ROUNDS)
    data = load_auth(path)
    users = data.setdefault("users", {})
    users[user_id] = {
        "salt": base64.b64encode(salt).decode("ascii"),
        "hash": base64.b64encode(digest).decode("ascii"),
        "rounds": PBKDF2_ROUNDS,
    }
    save_auth(path, data)


def remove_user(path, user_id):
    data = load_auth(path)
    users = data.get("users") or {}
    existed = users.pop(user_id, None) is not None
    if existed:
        data["users"] = users
        save_auth(path, data)
    return existed


def check_password(path, user_id, password):
    record = (load_auth(path).get("users") or {}).get(user_id)
    if not record:
        # Spend similar time so unknown IDs are not obvious from timing.
        hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"),
                            b"\0" * 16, PBKDF2_ROUNDS)
        return False
    try:
        salt = base64.b64decode(record["salt"])
        expected = base64.b64decode(record["hash"])
        rounds = int(record.get("rounds") or PBKDF2_ROUNDS)
    except (KeyError, ValueError):
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt,
                                 rounds)
    return hmac.compare_digest(digest, expected)


def make_cookie(secret):
    expiry = int(time.time()) + COOKIE_DAYS * 86400
    payload = "v1.%d" % expiry
    sig = hmac.new(secret.encode("utf-8"), payload.encode("ascii"),
                   hashlib.sha256).hexdigest()
    return "%s.%s" % (payload, sig)


def secure_equals(given, expected):
    """두 문자열을 상수 시간으로 비교한다. UTF-8 바이트로 인코딩해 비ASCII 입력에도 TypeError가 없다."""
    if not isinstance(given, str) or not isinstance(expected, str):
        return False
    return hmac.compare_digest(given.encode("utf-8"), expected.encode("utf-8"))


def cookie_ok(secret, value):
    try:
        version, expiry, sig = value.split(".", 2)
        if version != "v1" or int(expiry) < time.time():
            return False
    except (ValueError, AttributeError):
        return False
    expected = hmac.new(secret.encode("utf-8"),
                        ("v1." + expiry).encode("ascii"),
                        hashlib.sha256).hexdigest()
    return secure_equals(sig, expected)





def load_tailscale_allowed_users(config_path):
    """Return lowercased allowed Tailscale login emails (fail-closed if empty)."""
    raw_env = os.environ.get("TAILSCALE_ALLOWED_USERS", "").strip()
    if raw_env:
        return {u.strip().lower() for u in raw_env.split(",") if u.strip()}
    try:
        cfg = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
        users = ((cfg.get("monitor") or {}).get("tailscaleAllowedUsers")) or []
        return {str(u).strip().lower() for u in users if str(u).strip()}
    except (OSError, json.JSONDecodeError, AttributeError):
        return set()


def tailscale_user_ok(client_ip, header_value, allowed_users):
    """Only trust Tailscale-User-Login from loopback (tailscale serve proxy)."""
    if client_ip not in ("127.0.0.1", "::1"):
        return False
    user = (header_value or "").strip().lower()
    if not user or not allowed_users:
        return False
    return user in allowed_users


def load_os_auth_enabled(config_path):
    """Return True only when monitor.allowOsAuth is explicitly true."""
    try:
        cfg = json.loads(Path(config_path).read_text(encoding="utf-8-sig"))
        return bool((cfg.get("monitor") or {}).get("allowOsAuth", False))
    except (OSError, json.JSONDecodeError, AttributeError):
        return False


def verify_os_password(username, password, *, allow_os_auth=False):
    """Verify local Windows account credentials via advapi32.LogonUserW (opt-in)."""
    if not allow_os_auth or os.name != "nt":
        return False
    user = str(username or "").strip()
    pw = str(password or "")
    if not user or not pw:
        return False
    import ctypes
    domain = "."
    if "\\" in user:
        domain, _, user = user.partition("\\")
    advapi32 = ctypes.windll.advapi32
    kernel32 = ctypes.windll.kernel32
    handle = ctypes.c_void_p()
    ok = advapi32.LogonUserW(user, domain, pw, 2, 0, ctypes.byref(handle))
    if ok and handle.value:
        kernel32.CloseHandle(handle)
        return True
    return False


def _ha_url():
    if os.environ.get("HA_URL"):
        return os.environ["HA_URL"]
    env = Path(__file__).resolve().parents[2] / ".env"
    try:
        for line in env.read_text(encoding="utf-8", errors="ignore").splitlines():
            if line.startswith("HA_URL="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return "http://homeassistant.local:8123"


def _ha_chats():
    """Intentsity 기록을 HA 웹소켓으로 읽어 사용자·어시스턴트 문장만 돌려준다."""
    import base64, socket, ssl, struct
    global _ha_token
    try:
        token = _ha_token
    except NameError:
        token = os.environ.get("HA_SILENT_TRAY_TOKEN", "").strip()
        if not token:
            if os.name != "nt":
                raise RuntimeError(
                    "HA chat requires HA_SILENT_TRAY_TOKEN on this OS "
                    "(PowerShell secret lookup is Windows-only)")
            token = subprocess.check_output(
                ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-Command", f". '{Path(__file__).resolve().parents[1] / 'bw-session' / 'Get-SilentSecret.ps1'}'; Get-SilentSecret -Name 'HA_SILENT_TRAY_TOKEN'"],
                text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW).strip()
        _ha_token = token
    url = _ha_url()
    host = url.split("://", 1)[1].strip("/").split(":")[0]
    port = 443 if url.startswith("https") else 8123
    raw = socket.create_connection((host, port), timeout=10)
    sock = ssl.create_default_context().wrap_socket(raw, server_hostname=host) if port == 443 else raw
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall(f"GET /api/websocket HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n".encode())
    buf = b""
    while b"\r\n\r\n" not in buf:
        buf += sock.recv(4096)
    rest = [buf.split(b"\r\n\r\n", 1)[1]]
    def send(obj):
        data = json.dumps(obj).encode(); mask = os.urandom(4)
        head = bytearray([0x81]); n = len(data)
        if n < 126: head.append(0x80 | n)
        elif n < 65536: head.append(0x80 | 126); head += struct.pack(">H", n)
        else: head.append(0x80 | 127); head += struct.pack(">Q", n)
        sock.sendall(bytes(head) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))
    def recv():
        while len(rest[0]) < 2: rest[0] += sock.recv(65536)
        ln = rest[0][1] & 0x7f; off = 2
        if ln == 126: ln = struct.unpack(">H", rest[0][2:4])[0]; off = 4
        elif ln == 127: ln = struct.unpack(">Q", rest[0][2:10])[0]; off = 10
        while len(rest[0]) < off + ln: rest[0] += sock.recv(65536)
        payload, rest[0] = rest[0][off:off + ln], rest[0][off + ln:]
        return json.loads(payload)
    recv()
    send({"type": "auth", "access_token": token}); recv()
    send({"id": 1, "type": "intentsity/chats/list"})
    result = recv().get("result") or {}
    sock.close()
    entries = []
    for chat in result.get("chats") or []:
        for m in chat.get("messages") or []:
            if m.get("sender") in ("user", "assistant") and m.get("text"):
                entries.append({"id": str(m.get("id")), "role": m["sender"], "text": m["text"]})
    return entries[-20:]


# 미디어 키: NAS PhoneBox 위젯/단축키가 여는 /media 페이지 버튼이 호출한다.
# SendInput은 사용자 세션에서만 동작하므로 monitor-server(사용자 세션)에서 보낸다.
MEDIA_ACTIONS = ("play-pause", "next", "prev", "stop", "volume-up", "volume-down", "mute")
# 공통 로직: 트레이 메뉴와 같은 youtube/youtube-singleton.ps1을 호출한다.
# play-pause는 toggle 모드라 유튜브가 없으면 열고 재생한다.
def send_media_key(action):
    if action not in MEDIA_ACTIONS:
        raise ValueError("unknown media action: %r" % (action,))
    if os.name != "nt":
        raise RuntimeError("media keys are Windows-only")
    mode = "toggle" if action == "play-pause" else action
    script = os.path.join(HERE, "youtube", "youtube-singleton.ps1")
    config = os.path.join(HERE, "tray-config.json")
    subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-WindowStyle", "Hidden", "-File", script, "-Mode", mode,
         "-ConfigPath", config],
        check=True, timeout=30, capture_output=True,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return action

MEDIA_PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>
<title>YouTube 제어</title>
<style>body{font-family:sans-serif;background:#111;color:#eee;text-align:center}
button{font-size:28px;margin:10px;padding:24px 32px;border-radius:16px;border:0;background:#333;color:#fff}
button:active{background:#c00}</style>
<h2>▶ YouTube 제어</h2>
<div><button onclick="k('prev')">⏮</button><button onclick="k('play-pause')">⏯</button><button onclick="k('next')">⏭</button></div>
<div><button onclick="k('volume-down')">🔉</button><button onclick="k('mute')">🔇</button><button onclick="k('volume-up')">🔊</button></div>
<p id=s></p>
<script>async function k(a){const r=await fetch('/api/media-key?mt=__MT__',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:a})});
document.getElementById('s').textContent=r.ok?a+' 전송됨':'실패 '+r.status+' (로그인 필요)'}</script>"""


def _service_port(name):
    import json as _j
    cfg=_j.loads((Path(__file__).parent/"tray-config.json").read_text(encoding="utf-8-sig"))
    return next(int(s["port"]) for s in cfg["services"] if s.get("name")==name)
def make_handler(config_path, token, auth_path, port=None, repo_root=None, macros_config=None):
    # 재기동 후에도 Nexus 최근 대화를 이어 보여 주도록 영속 채팅 로그를 먼저 읽는다
    tui_page.configure_chat_log(config_path=config_path, base_dir=HERE)
    macros_path = Path(macros_config) if macros_config else macros.DEFAULT_CONFIG_PATH
    apply_lock = threading.Lock()
    m11_write_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        timeout = REQUEST_TIMEOUT_SECONDS  # 느린/유휴 연결이 스레드·FD를 무기한 잡지 않는다

        def log_message(self, *args):
            pass

        def parse_request(self):
            self._body_consumed = False
            return super().parse_request()

        def send_body(self, code, body, content_type, extra_headers=()):
            if (not getattr(self, "_body_consumed", False)
                    and self.command in ("POST", "PUT", "PATCH")):
                # 본문을 읽지 않은 채 응답한다(401·403·413 등): 남은 본문이 다음 요청으로
                # 오인되지 않게 HTTP/1.1 연결을 닫는다.
                self.close_connection = True
            raw = body.encode("utf-8") if isinstance(body, str) else body
            gz = len(raw) > 1024 and "gzip" in (self.headers.get("Accept-Encoding") or "")
            if gz:
                raw = gzip.compress(raw, 1)
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            if gz:
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            if self.close_connection:
                self.send_header("Connection", "close")
            for key, value in extra_headers:
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(raw)

        def send_json(self, code, obj, extra_headers=()):
            self.send_body(code, json.dumps(obj, ensure_ascii=False),
                           "application/json; charset=utf-8", extra_headers)

        def cookie_header(self):
            return ("Set-Cookie",
                    "%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Lax"
                    % (COOKIE_NAME, make_cookie(token), COOKIE_DAYS * 86400))

        def token_ok(self, query):
            given = (query.get("t") or [""])[0]
            return bool(given) and secure_equals(given, token)

        def media_token(self):
            return hmac.new(token.encode(), b"media-key", hashlib.sha256).hexdigest()[:32]

        def media_ok(self, query):
            given = (query.get("mt") or [""])[0]
            return bool(given) and secure_equals(given, self.media_token())

        def read_allowed(self, query):
            if self.client_address and self.client_address[0] in ("127.0.0.1", "::1"):
                return True
            if self.authenticated(query):
                return True
            try:
                return ipaddress.ip_address(self.client_address[0]) in ipaddress.ip_network("100.64.0.0/10")  # secret-ok: CGNAT 대역 판정
            except (ValueError, TypeError, IndexError):
                return False

        def authenticated(self, query):
            if self.token_ok(query):
                return True
            # 테일넷 안 기기는 이미 Tailscale 인증을 거쳤으므로 로그인 없이 허용한다
            try:
                if ipaddress.ip_address(self.client_address[0]) in ipaddress.ip_network("100.64.0.0/10"):  # secret-ok: CGNAT 대역 판정
                    return True
            except (ValueError, TypeError, IndexError):
                pass
            allowed_ts = load_tailscale_allowed_users(config_path)
            client_ip = (self.client_address[0] if self.client_address else "")
            if tailscale_user_ok(client_ip, self.headers.get("Tailscale-User-Login"), allowed_ts):
                return True
            for part in (self.headers.get("Cookie") or "").split(";"):
                name, _, value = part.strip().partition("=")
                if name == COOKIE_NAME and cookie_ok(token, value):
                    return True
            return False

        def read_json(self):
            header = (self.headers.get("Content-Length") or "").strip()
            if not header:
                length = 0
            elif not (header.isascii() and header.isdigit()):
                raise RequestBodyError(400, "invalid Content-Length")
            else:
                length = int(header)
                if length > MAX_BODY_BYTES:
                    raise RequestBodyError(413, "request body too large")
            if length:
                try:
                    raw = self.rfile.read(length)
                except (TimeoutError, OSError):
                    raise RequestBodyError(408, "request body timeout") from None
            else:
                raw = b""
            self._body_consumed = True
            try:
                data = json.loads(raw or b"{}")
                return data if isinstance(data, dict) else {}
            except ValueError:
                return {}

        def _origin_ok(self):
            """Origin 헤더가 있으면 Host와 같은 출처(http/https)인지 확인한다(CSRF 방지)."""
            origin = self.headers.get("Origin")
            if not origin:
                return True
            host = (self.headers.get("Host") or "").strip().lower()
            try:
                parsed_origin = urlparse(origin)
            except ValueError:
                return False
            return (parsed_origin.scheme in ("http", "https") and bool(host)
                    and parsed_origin.netloc.lower() == host)

        def do_GET(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            # A valid token URL also remembers this device via cookie.
            extra = [self.cookie_header()] if self.token_ok(query) else []
            if parsed.path == "/":
                self.send_response(302)
                self.send_header("Location", "/tui?view=nexus")
                for k, v in extra:
                    self.send_header(k, v)
                self.end_headers()
                return
            if parsed.path == "/tui":
                return self.send_body(200, tui_page.page_html(port, config_path),
                                      "text/html; charset=utf-8", extra)
            if parsed.path == "/api/ultron/history":
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    import urllib.request
                    with urllib.request.urlopen(
                            f"http://127.0.0.1:{_service_port('OpenUltron')}/v1/ultron/history",
                            timeout=5) as resp:
                        return self.send_json(200, json.loads(resp.read()), extra)
                except Exception as exc:
                    if isinstance(getattr(exc, "reason", exc), ConnectionRefusedError):
                        # 서비스가 꺼져 있으면 정상적인 빈 목록이며(2초 폴링) debug로만 남긴다
                        silent_log.log("debug", "ultron history unavailable",
                                       error=core.error_summary(exc))
                    else:
                        silent_log.log("error", "ultron history failed",
                                       error=core.error_summary(exc))
                    return self.send_json(200, {"entries": []}, extra)
            if parsed.path == "/api/ha/history":
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    return self.send_json(200, {"entries": _ha_chats()}, extra)
                except Exception as exc:
                    silent_log.log("error", "ha history failed", error=str(exc))
                    return self.send_json(200, {"entries": []}, extra)
            if parsed.path == "/api/chat":
                # Nexus 채팅 로그 조회(영속 JSONL, 최근 것부터 제한) — 쓰기는 POST /api/chat
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    limit = int((query.get("limit") or [core.CHAT_LOG_DISPLAY_LIMIT])[0])
                except (TypeError, ValueError):
                    limit = core.CHAT_LOG_DISPLAY_LIMIT
                limit = max(1, min(limit, core.CHAT_LOG_MAX_ENTRIES))
                try:
                    entries = core.chat_log_load(limit=limit, config_path=config_path, base_dir=HERE)
                except OSError as exc:
                    silent_log.log("warn", "chat history failed", error=str(exc))
                    entries = []
                return self.send_json(200, {"entries": entries}, extra)
            if parsed.path == "/api/connections":
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                import connections as conn_mod
                return self.send_json(200, {"connections": conn_mod.list_connections()}, extra)
            if parsed.path == "/connections":
                return self.send_body(200, _CONNECTIONS_HTML, "text/html; charset=utf-8", extra)
            if parsed.path == "/api/names":
                if not (self.read_allowed(query) or self.client_address[0] in ("127.0.0.1", "::1")):
                    return self.send_json(401, {"error": "unauthorized"})
                return self.send_json(200, {"names": tui_page.alive_names()}, extra)
            if parsed.path == "/api/repo-size":
                # 저장소 용량 드릴다운: 스캔·목록은 tui_page 단일 정본이 반환한다
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    data = tui_page.repo_size_payload(query, root=repo_root)
                except Exception as exc:
                    silent_log.log("error", "repo size failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)})
                return self.send_json(200, data, extra)
            if parsed.path == "/api/resources":
                # 시스템 리소스(CPU·RAM·Disk·UP): tui_page 캐시 우선, 단일 정본 core.get_system_resources()
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    data = tui_page.sys_payload(base_dir=HERE)
                except Exception as exc:
                    silent_log.log("error", "resources failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)})
                return self.send_json(200, data, extra)
            if parsed.path == "/api/m11/list":
                # M11 탭: REPO_ROOT 경계 안의 읽기 전용 목록. '..' 400, 경계 이탈 403.
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    data = tui_page.m11_payload(query, root=repo_root)
                except tui_page.M11PathError as exc:
                    return self.send_json(exc.status, {"error": exc.message})
                except Exception as exc:
                    silent_log.log("error", "m11 list failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)[:300]})
                return self.send_json(200, data, extra)
            if parsed.path == "/api/m11/preview":
                # M11 탭: 경계 안 일반 파일의 읽기 전용 미리보기(최대 64KB·200줄, 바이너리 거부)
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    data = tui_page.m11_preview_payload(query, root=repo_root)
                except tui_page.M11PathError as exc:
                    return self.send_json(exc.status, {"error": exc.message})
                except Exception as exc:
                    silent_log.log("error", "m11 preview failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)[:300]})
                return self.send_json(200, data, extra)
            if parsed.path == "/api/m11/agents":
                # M11 3단계: agent-bridge의 활성 별칭 목록(목록 조회는 read_allowed, 브리지가 없으면 bridge:false)
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    data = tui_page.m11_agents_payload(query, root=repo_root)
                except tui_page.M11PathError as exc:
                    return self.send_json(exc.status, {"error": exc.message})
                except Exception as exc:
                    silent_log.log("error", "m11 agents failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)[:300]})
                return self.send_json(200, data, extra)
            if parsed.path == "/api/macros":
                # Macros 탭: 설정 검증 상태와 매크로 요약(값·비밀값·ref 없음)만 반환한다
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                data = macros.load_summary(macros_path)
                data["webApply"] = macros.web_apply_enabled(config_path)
                data["authenticated"] = self.authenticated(query)
                return self.send_json(200, data, extra)
            if parsed.path == "/api/settings":
                # Settings 탭: tray-config.json 단일 정본 읽기(read_allowed → authenticated 검증 포함)
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    data = core.get_tui_settings(config_path=config_path)
                    data["authenticated"] = self.authenticated(query)
                    return self.send_json(200, data, extra)
                except Exception as exc:
                    silent_log.log("error", "settings load failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)[:300]})
            if parsed.path == "/api/frame":
                if not (self.read_allowed(query) or self.client_address[0] in ("127.0.0.1", "::1")):
                    return self.send_json(401, {"error": "unauthorized"})
                def num(name, default):
                    try:
                        return int((query.get(name) or [default])[0])
                    except (TypeError, ValueError):
                        return default
                try:
                    frame_no = float((query.get("frame") or [0])[0])
                except (TypeError, ValueError):
                    frame_no = 0
                try:
                    view = (query.get("view") or ["screensaver"])[0]
                    # 지금 보고 있는 웹 탭을 기록한다(그 탭만 상태 폴링 활성화).
                    tui_page.note_view_request(view)
                    fw, fh = num("w", 78), num("h", 24)
                    minimized = (query.get("min") or ["0"])[0] == "1"
                    focused = (query.get("focus") or ["1"])[0] != "0"
                    show_rain = (query.get("rain") or ["1"])[0] != "0"
                    sys_minimized = (query.get("sysmin") or ["0"])[0] == "1"
                    # 채팅창 높이(px 아님, 줄): ?ch=<정수>가 있으면 그 값, 없으면 자동(None)
                    chat_height = None
                    if (query.get("ch") or [""])[0] != "":
                        try:
                            chat_height = int((query.get("ch") or [""])[0])
                        except (TypeError, ValueError):
                            chat_height = None
                    # 테마: ?theme= 오버라이드가 없으면 tray-config.json의 현재 테마
                    theme_req = str((query.get("theme") or [""])[0]).strip().lower()
                    theme = (theme_req if theme_req in core.THEMES
                             else core.get_tui_theme(config_path=config_path, base_dir=HERE))
                    page_sel = max(0, num("sel", 0))
                    page_checked = tui_page.parse_page_checked((query.get("chk") or [""])[0])
                    # Services 탭 로그 꼬리 5줄(L 토글): ?logs=1일 때만 읽어 프레임에 싣는다
                    show_logs = (query.get("logs") or ["0"])[0] == "1"
                    ansi = tui_page.render(
                        view, frame_no, fw, fh,
                        (query.get("state") or ["IDLE"])[0],
                        chat_input=(query.get("input") or [""])[0][:200],
                        minimized=minimized, focused=focused, show_rain=show_rain,
                        theme=theme, sys_minimized=sys_minimized, chat_height=chat_height,
                        page_selected=page_sel, page_checked=page_checked, show_logs=show_logs)
                except Exception as exc:
                    silent_log.log("error", "frame render failed", view=view,
                                   error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)})
                payload = {"ansi": ansi, "voice_state": core.read_voice_state(base_dir=HERE)}
                page_meta = tui_page.page_sel_meta(view, page_sel, checked=page_checked)
                if page_meta:
                    payload["page"] = page_meta
                if view == "nexus":
                    payload["btn"] = tui_page.nexus_button(fw, fh, minimized, chat_height=chat_height)
                    payload["sys_btn"] = tui_page.nexus_sys_button(fw, fh, minimized, sys_minimized,
                                                                    chat_height=chat_height)
                return self.send_json(200, payload, extra)
            if parsed.path == "/api/theme":
                try:
                    active = core.get_tui_theme(config_path=config_path, base_dir=HERE)
                    data = {
                        "theme": active,
                        "themes": list(core.THEME_NAMES),
                        "palette": core.get_theme_palette(active),
                        "authenticated": self.authenticated(query),
                    }
                    return self.send_json(200, data, extra)
                except Exception as exc:
                    silent_log.log("error", "theme load failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)})
            if parsed.path == "/api/voice":
                try:
                    data = dict(core.get_voice_status(config_path))
                    data["voice_state"] = core.read_voice_state(base_dir=HERE)
                    data["authenticated"] = self.authenticated(query)
                    return self.send_json(200, data, extra)
                except Exception as exc:
                    silent_log.log("error", "voice status failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)})
            if parsed.path == "/api/status":
                try:
                    data = dict(build_status(config_path))
                    data["authenticated"] = self.authenticated(query)
                    return self.send_json(200, data, extra)
                except Exception as exc:  # keep the page usable on error
                    silent_log.log("error", "status build failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)})
            if parsed.path == "/media":
                body = MEDIA_PAGE.replace("__MT__", self.media_token()).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            if parsed.path == "/api/update-check":
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    return self.send_json(200, core.check_update(HERE, fetch=True), extra)
                except Exception as exc:
                    silent_log.log("error", "update check failed", error=core.error_summary(exc))
                    return self.send_json(500, {"error": str(exc)})
            return self.send_json(404, {"error": "not found"})

        def do_POST(self):
            try:
                return self._handle_post()
            except RequestBodyError as exc:
                return self.send_json(exc.status, {"error": exc.message})

        def _handle_post(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            if parsed.path.startswith("/api/macros/") and parsed.path.endswith("/run"):
                # Macros 탭: 기본 dry-run(비밀값 미해석·부작용 없음), apply는 3중 가드 뒤에만
                if not self._origin_ok():
                    return self.send_json(403, {"error": "bad origin"})
                name = unquote(parsed.path[len("/api/macros/"):-len("/run")])
                if not MACRO_NAME_RE.fullmatch(name):
                    return self.send_json(400, {"error": "invalid macro name"})
                body = self.read_json()
                apply = body.get("apply", False)
                if not isinstance(apply, bool):
                    return self.send_json(400, {"error": "apply must be boolean"})
                if apply:
                    if not self.authenticated(query):
                        return self.send_json(401, {"error": "unauthorized"})
                    if not macros.web_apply_enabled(config_path):
                        return self.send_json(403, {"error": "apply is disabled on web"})
                    if (self.headers.get("X-Silent-Tray-Action") or "") != "macros-apply":
                        return self.send_json(403, {"error": "apply confirmation header missing"})
                elif not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    loaded = macros.load_macros(macros_path)
                except macros.MacroError:
                    return self.send_json(409, {"error": "macro config not available"})
                if name not in loaded:
                    return self.send_json(404, {"error": "macro not found"})
                try:
                    if apply:
                        with apply_lock:
                            trace = macros.run_macro(name, loaded, apply=True)
                    else:
                        trace = macros.run_macro(name, loaded, apply=False)
                except macros.MacroError as exc:
                    return self.send_json(409, {"error": macros._safe_error_text(str(exc), macros_path)})
                except Exception as exc:
                    silent_log.log("error", "macro run failed", macro=name,
                                   applied=apply, error=str(exc)[:200])
                    return self.send_json(500, {"error": str(exc)[:300]})
                trace = macros.public_trace(trace)
                silent_log.log("info", "macro run via web", macro=name,
                               applied=apply, steps=len(trace))
                return self.send_json(200, {
                    "ok": True, "macro": name, "applied": apply,
                    "dryRun": not apply, "trace": trace,
                })
            if parsed.path == "/api/page/action":
                # 공용 페이지(scrcpy 등) 키 동작: Origin 검사 → 인증 → tui_pages 정본으로 해석
                if not self._origin_ok():
                    return self.send_json(403, {"error": "bad origin"})
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                try:
                    data = tui_page.page_action_payload(body)
                except tui_page.PageActionError as exc:
                    return self.send_json(exc.status, {"error": exc.message})
                except Exception as exc:
                    silent_log.log("error", "page action failed", view=str(body.get("view") or ""),
                                   error=str(exc)[:200])
                    return self.send_json(500, {"error": str(exc)[:300]})
                silent_log.log("info", "page action via web", view=str(body.get("view") or ""),
                               key=str(body.get("key") or ""), action=data.get("action"))
                return self.send_json(200, data)
            if parsed.path in M11_WRITE_ROUTES:
                # M11 2단계: 경계 안 파일 쓰기. 다른 변경 라우트와 같은 인증 + Origin 검사.
                if not self._origin_ok():
                    return self.send_json(403, {"error": "bad origin"})
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                op = M11_WRITE_ROUTES[parsed.path]
                try:
                    with m11_write_lock:
                        data = tui_page.m11_write_payload(op, body, root=repo_root)
                except tui_page.M11PathError as exc:
                    return self.send_json(exc.status, {"error": exc.message})
                except Exception as exc:
                    silent_log.log("error", "m11 write failed", op=op, error=str(exc)[:200])
                    return self.send_json(500, {"error": str(exc)[:300]})
                silent_log.log("info", "m11 write via web", op=op, count=data.get("count"))
                return self.send_json(200, data)
            if parsed.path in M11_AGENT_ROUTES:
                # M11 3단계: 선택 항목을 agent-bridge의 CLI 에이전트에 보낸다(쓰기 인증 + Origin 검사).
                if not self._origin_ok():
                    return self.send_json(403, {"error": "bad origin"})
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                try:
                    data = tui_page.m11_agent_payload(body, root=repo_root)
                except tui_page.M11PathError as exc:
                    return self.send_json(exc.status, {"error": exc.message})
                except Exception as exc:
                    silent_log.log("error", "m11 agent failed", error=str(exc)[:200])
                    return self.send_json(500, {"error": str(exc)[:300]})
                # 프롬프트·답변 본문, 브리지 토큰은 남기지 않는다(별칭·경로 수·소요 시간만)
                silent_log.log("info", "m11 agent via web", agent=data.get("agent"),
                               paths=len(data.get("paths") or []),
                               elapsed_ms=data.get("elapsed_ms"))
                return self.send_json(200, data)
            if parsed.path == "/api/muse-send":
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                text = str(body.get("message") or "").strip()
                profile = str(body.get("profile") or "muse")
                if profile not in ("muse", "pickle"):
                    return self.send_json(400, {"error": "bad profile"})
                if not text:
                    return self.send_json(400, {"error": "empty message"})
                try:
                    server_py = Path(HERE) / "control-chat-ui" / "server.py"
                    proc = subprocess.run(
                        [sys.executable, str(server_py), "--cli", "send",
                         "--profile", profile, "--text", text],
                        capture_output=True, text=True, timeout=120)
                    out = (proc.stdout or "").strip()
                    try:
                        result = json.loads(out[out.index("{"):])
                    except Exception:
                        result = {"sent": False, "raw": out[:300]}
                    return self.send_json(200, result)
                except Exception as exc:
                    return self.send_json(502, {"error": str(exc)[:300]})
            if parsed.path == "/api/media-key":
                if not (self.authenticated(query) or self.media_ok(query)):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                action = str(body.get("action") or "").strip().lower()
                try:
                    send_media_key(action)
                except ValueError as exc:
                    return self.send_json(400, {"error": str(exc)})
                except Exception as exc:
                    return self.send_json(500, {"error": str(exc)[:300]})
                return self.send_json(200, {"ok": True, "action": action})
            if parsed.path == "/api/chat":
                if not self.read_allowed(query):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                text = str(body.get("message") or "").strip()
                if not text:
                    return self.send_json(400, {"error": "empty message"})
                try:
                    result = core.send_agent_chat(text, model=body.get("model"), base_dir=HERE)
                    model = result["model"]
                    reply = result["reply"]
                    tui_page.add_chat("silent> " + text)
                    tui_page.add_chat(model + "> " + reply)
                    return self.send_json(200, {"reply": reply, "model": model})
                except Exception as exc:
                    return self.send_json(502, {"error": str(exc)[:300]})
            if parsed.path == "/api/login":
                body = self.read_json()
                given_token = str(body.get("token") or "")
                ok = bool(given_token) and secure_equals(given_token, token)
                if not ok:
                    ok = check_password(auth_path, str(body.get("id") or ""),
                                        str(body.get("password") or ""))
                if not ok and load_os_auth_enabled(config_path):
                    ok = verify_os_password(
                        str(body.get("id") or ""),
                        str(body.get("password") or ""),
                        allow_os_auth=True,
                    )
                if not ok:
                    time.sleep(0.5)
                    return self.send_json(401, {"error": "unauthorized"})
                return self.send_json(200, {"ok": True, "authenticated": True},
                                      [self.cookie_header()])
            if parsed.path == "/api/logout":
                self.read_json()
                clear = ("Set-Cookie", "%s=; Path=/; Max-Age=0; HttpOnly; "
                         "SameSite=Lax" % COOKIE_NAME)
                return self.send_json(200, {"ok": True}, [clear])
            if parsed.path == "/api/update":
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                self.read_json()
                res = core.apply_update(HERE)
                if res.get("restart_needed") and os.name == "nt":
                    try:
                        helper = core.RESTART_HUB_PS1
                        if os.path.isfile(helper):
                            # restart-hub.ps1이 공식 종료 확인, 이전 인스턴스 종료 대기
                            # (IgnoreNew·싱글톤 락 경합 회피), 예약 작업 재시작까지 맡는다.
                            cmd = ["conhost.exe", "--headless", "powershell", "-NoProfile",
                                   "-ExecutionPolicy", "Bypass", "-File", helper]
                            flags = 0x08000000 | 0x00000008 | 0x00000200
                            try:
                                # Break away from tray Job Object so stopping tray does not kill relaunch helper.
                                subprocess.Popen(
                                    cmd,
                                    creationflags=flags | 0x01000000,
                                    close_fds=True,
                                )
                            except OSError:
                                # Fallback for an older running tray without JOB_OBJECT_LIMIT_BREAKAWAY_OK.
                                subprocess.Popen(cmd, creationflags=flags, close_fds=True)
                        else:
                            res["restart_error"] = f"restart-hub.ps1 not found: {helper}"
                    except Exception as exc:
                        res["restart_error"] = str(exc)[:200]
                elif res.get("restart_needed"):
                    # POSIX: platform_ops.restart_tray가 실행 중인 tray.py를 재기동한다.
                    try:
                        res["restart"] = core.restart_tray(config_path=config_path)
                    except Exception as exc:
                        res["restart_error"] = str(exc)[:200]
                return self.send_json(200 if res.get("ok") else 409, res)
            if parsed.path == "/api/settings":
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                changes = {k: body[k] for k in ("theme", "keybindings", "rain", "chatHeight") if k in body}
                if not changes:
                    return self.send_json(400, {"error": "no settings to update"})
                try:
                    data = core.save_tui_settings(changes, config_path=config_path)
                except ValueError as exc:
                    return self.send_json(400, {"error": str(exc)})
                except Exception as exc:
                    silent_log.log("error", "settings save failed", error=str(exc))
                    return self.send_json(500, {"error": str(exc)[:300]})
                data["ok"] = True
                data["authenticated"] = True
                return self.send_json(200, data)
            if parsed.path == "/api/theme":
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                name = str(body.get("theme") or "").strip().lower()
                try:
                    active = core.set_tui_theme(name, config_path=config_path, base_dir=HERE)
                except ValueError as exc:
                    return self.send_json(400, {"error": str(exc)})
                except Exception as exc:
                    silent_log.log("error", "theme switch failed", theme=name, error=str(exc))
                    return self.send_json(500, {"error": str(exc)[:300]})
                return self.send_json(200, {
                    "ok": True, "theme": active,
                    "themes": list(core.THEME_NAMES),
                    "palette": core.get_theme_palette(active),
                })
            if parsed.path == "/api/voice":
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                body = self.read_json()
                backend = str(body.get("backend") or "").strip().lower()
                if backend not in core.VOICE_BACKENDS:
                    return self.send_json(400, {"error": "unsupported backend: %r (expected one of %s)"
                                              % (body.get("backend"), core.VOICE_BACKENDS)})
                try:
                    res = core.switch_voice_backend(config_path, backend)
                except ValueError as exc:
                    return self.send_json(400, {"error": str(exc)})
                except Exception as exc:
                    silent_log.log("error", "voice switch failed", backend=backend, error=str(exc))
                    return self.send_json(500, {"error": str(exc)[:300]})
                with core._lock:
                    core._cache["data"] = None
                result = {"ok": True}
                result.update(res)
                return self.send_json(200, result)
            if parsed.path not in ("/api/start", "/api/stop"):
                return self.send_json(404, {"error": "not found"})
            if not self.authenticated(query):
                return self.send_json(401, {"error": "unauthorized"})
            body = self.read_json()
            name = str(body.get("name") or "") or (query.get("name") or [""])[0]
            if name == core.SANDBOX_NAME:
                # 샌드박스는 tray-config services에 없고 예약 작업으로만 연다(TUI와 같은 규칙).
                if parsed.path == "/api/stop":
                    return self.send_json(400, {"error": "sandbox is closed from its own window"})
                try:
                    state = core.start_sandbox()
                except Exception as exc:
                    return self.send_json(500, {
                        "error": str(exc),
                        "log": os.path.join(str(core._runtime_tmp_dir()), "logs", "tray-events.log")})
                with core._lock:
                    core._cache["data"] = None
                return self.send_json(200, {"ok": True, "name": name, "action": "start",
                                            "state": state})
            svc = find_service(config_path, name)
            if svc is None:
                return self.send_json(404, {"error": "unknown service"})
            try:
                if parsed.path == "/api/start":
                    state = start_service(svc)
                    result = {"ok": True, "name": name, "action": "start",
                              "state": state}
                else:
                    pids = stop_service(config_path, svc)
                    result = {"ok": True, "name": name, "action": "stop",
                              "killed": pids}
            except Exception as exc:
                return self.send_json(500, {
                    "error": str(exc),
                    "log": os.path.join(str(core._runtime_tmp_dir()), "logs", "tray-events.log")})
            with core._lock:
                core._cache["data"] = None
            return self.send_json(200, result)

    return Handler


def load_token(path):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            token = fh.read().strip()
        if token:
            return token
    token = secrets.token_urlsafe(18)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(token + "\n")
    return token


_CONNECTIONS_HTML = """<!doctype html><meta charset=utf-8><title>접속 모니터링</title>
<body style="background:#0a0f0a;color:#c8f7c8;font-family:monospace">
<h2>실시간 접속</h2><pre id=o>불러오는 중</pre>
<script>
async function tick(){try{const r=await fetch('/api/connections');const d=await r.json();if(!d.connections)throw new Error(JSON.stringify(d));
document.getElementById('o').textContent=d.connections.map(c=>[c.service||'-',c.local,'<-',c.remote,'pid',c.pid].join(' ')).join('\n')||'접속 없음';}
}catch(e){document.getElementById('o').textContent='오류: '+e.message;}}
tick();setInterval(tick,2000);
</script></body>"""

def main():
    configure_log_file()
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--config", default=os.path.join(HERE, "tray-config.json"))
    parser.add_argument("--token-file",
                        default=os.path.join(HERE, "monitor-token.txt"))
    parser.add_argument("--auth-file",
                        default=os.path.join(HERE, "monitor-auth.json"))
    parser.add_argument("--macros-config",
                        default=str(macros.DEFAULT_CONFIG_PATH))
    parser.add_argument("--set-user", metavar="ID",
                        help="create/update a login ID (password prompt), "
                             "then exit")
    parser.add_argument("--remove-user", metavar="ID",
                        help="remove a login ID, then exit")
    args = parser.parse_args()
    if args.set_user:
        password = getpass.getpass("Password for %s: " % args.set_user)
        if not password or password != getpass.getpass("Again: "):
            silent_log.log("error", "passwords do not match")
            raise SystemExit(1)
        set_user(args.auth_file, args.set_user, password)
        silent_log.log("info", f"user saved: {args.set_user}")
        return
    if args.remove_user:
        if remove_user(args.auth_file, args.remove_user):
            silent_log.log("info", f"user removed: {args.remove_user}")
        else:
            silent_log.log("warn", f"no such user: {args.remove_user}")
        return
    token = load_token(args.token_file)
    try:
        task_states(load_config(args.config))  # warm the task-state cache
    except Exception:
        pass
    tui_page.start_snapshot_loop(args.config, HERE)
    try:
        import glassist_state
        glassist_state.start_glassist_state_loop(config_path=args.config)
    except Exception as exc:
        silent_log.log("warn", "glassist state loop failed", error=str(exc))
    tui_page.start_sys_loop(HERE)
    if args.port is None:
        args.port = core.MONITOR_PORT
    server = ThreadingHTTPServer(("0.0.0.0", args.port),
                                 make_handler(args.config, token, args.auth_file, args.port,
                                              macros_config=args.macros_config))
    server.daemon_threads = True
    silent_log.log("info", f"listening on http://0.0.0.0:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
