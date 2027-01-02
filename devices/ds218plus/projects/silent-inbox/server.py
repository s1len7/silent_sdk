#!/usr/bin/env python3
# silent-inbox 서버. 토큰 링크로만 접속하고, 메시지와 첨부를 파일로 저장한다.
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import struct
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# silent_log.py 복사본이 같은 폴더에 없으면 기존 print 출력으로 계속한다.
try:
    import silent_log
    silent_log.configure(module="server", file="")
except ImportError:
    silent_log = None


def log(level, msg):
    if silent_log is not None:
        silent_log.log(level, msg)
    else:
        print(msg, flush=True)


def _append_jsonl(path, item):
    """JSONL 기록을 공용 silent-log 상한(1 MB × 3개 보관, 회전본 14일)으로 회전하며 추가한다."""
    if silent_log is not None:
        silent_log.rotate_if_needed(str(path))
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as fh:  # silent-log-exception: JSONL record, not a logfmt log
        fh.write(json.dumps(item, ensure_ascii=False) + "\n")


BASE = Path(__file__).resolve().parent
DATA = BASE / "messages.jsonl"
UPLOADS = BASE / "uploads"
TOKEN_FILE = BASE / "token.txt"
LOGS = BASE / "logs"
LOG_TOKEN_FILE = BASE / "log-token.txt"
if LOG_TOKEN_FILE.exists():
    LOG_TOKEN = LOG_TOKEN_FILE.read_text().strip()
else:
    LOG_TOKEN = secrets.token_urlsafe(24)
    LOG_TOKEN_FILE.write_text(LOG_TOKEN)
    os.chmod(LOG_TOKEN_FILE, 0o600)
LOG_ATTEMPTS = {}  # ip -> [수신 횟수, 창 시작 시각]
LOG_GLOBAL = [0, time.time()]  # 전체 수신 횟수, 창 시작 시각
MAX_BODY = 5 * 1024 * 1024
# 셋업 로그 보관 정책 (docs/architecture/setup-log-reporting.md)
LOG_MAX_BYTES = 5 * 1024 * 1024
LOG_QUARANTINE_DAYS = 3
LOG_READ_DAYS = 30
LOG_TOTAL_MAX_BYTES = 500 * 1024 * 1024
LOG_STATES = ("quarantine", "confirmed", "read")
TELEGRAM_ENV = BASE / "telegram-notify.env"
LOG_NOTIFY_LAST = [0.0]  # 텔레그램 도착 알림 쿨다운(스팸 시 알림 폭주 방지)
LOG_NOTIFY_PENDING = [0]  # 쿨다운 동안 모아 둔 도착 건수(요약 알림용)
LOG_FULL_ALERT_LAST = [0.0]  # 용량 상한 거부 알림 쿨다운
LOG_LOCK = threading.Lock()  # 수신 중복 검사, 저장, GC, 용량 판정 직렬화
SESSIONS_FILE = BASE / "sessions.json"
SESSION_TTL = 24 * 3600  # 일회용 디버그 세션 만료(24시간)
SESSION_ATTEMPTS = {}  # ip -> [발급 횟수, 창 시작 시각]
SESSION_LOCK = threading.Lock()
SESSION_NOTIFY_LAST = [0.0]  # 세션 시작 알림 쿨다운
SESSION_MSG_ATTEMPTS = {}  # 세션 id -> [전송 횟수, 창 시작 시각]


def load_sessions():
    try:
        data = json.loads(SESSIONS_FILE.read_text())
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        # 세션 파일이 깨졌거나 읽을 수 없으면 빈 세션으로 계속하되 원인은 남긴다.
        log("warn", f"sessions load failed: {exc}")
        return {}


def save_sessions(sessions):
    tmp = SESSIONS_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(sessions, ensure_ascii=False))
    os.chmod(tmp, 0o600)
    tmp.rename(SESSIONS_FILE)


def prune_sessions(sessions):
    now = time.time()
    return {sid: item for sid, item in sessions.items()
            if isinstance(item, dict) and item.get("expires", 0) > now}


def find_session_by_code(code):
    """일회용 코드 해시가 맞는 살아 있는 세션 id를 돌려준다. 없으면 None."""
    if not code:
        return None
    digest = hashlib.sha256(code.encode()).hexdigest()
    with SESSION_LOCK:
        sessions = prune_sessions(load_sessions())
        for sid, item in sessions.items():
            if secrets.compare_digest(item.get("code_hash", ""), digest):
                return sid
    return None


def valid_session_cookie(value):
    """쿠키 값 '세션id.코드'가 살아 있는 세션과 맞으면 세션 id를 돌려준다."""
    sid, _, code = value.partition(".")
    if not sid or not code:
        return None
    digest = hashlib.sha256(code.encode()).hexdigest()
    with SESSION_LOCK:
        item = prune_sessions(load_sessions()).get(sid)
    if item and secrets.compare_digest(item.get("code_hash", ""), digest):
        return sid
    return None


def log_dirs():
    for state in LOG_STATES:
        (LOGS / state).mkdir(parents=True, exist_ok=True)


def gc_logs():
    """격리 3일, 읽은 로그 30일, 전체 500MB 상한. 확인됐지만 안 읽은 로그는 지우지 않는다."""
    log_dirs()
    now = time.time()
    removed = 0
    for state, days in (("quarantine", LOG_QUARANTINE_DAYS), ("read", LOG_READ_DAYS)):
        for path in (LOGS / state).glob("*.enc"):
            if now - path.stat().st_mtime > days * 86400:
                path.unlink(missing_ok=True)
                removed += 1
    files = []
    total = 0
    for state in LOG_STATES:
        for path in (LOGS / state).glob("*.enc"):
            size = path.stat().st_size
            files.append((state, path.stat().st_mtime, size, path))
            total += size
    if total > LOG_TOTAL_MAX_BYTES:
        # 격리 오래된 것부터, 그다음 읽은 것 오래된 순으로 지운다
        order = {"quarantine": 0, "read": 1, "confirmed": 2}
        for state, _, size, path in sorted(files, key=lambda f: (order[f[0]], f[1])):
            if total <= LOG_TOTAL_MAX_BYTES or state == "confirmed":
                break
            path.unlink(missing_ok=True)
            total -= size
            removed += 1
    if removed:
        log("info", f"gc removed={removed} total_bytes={total}")
    return removed


def gc_loop():
    while True:
        time.sleep(86400)
        try:
            gc_logs()
        except Exception as exc:
            log("error", f"gc failed: {exc}")


def notify_telegram(text):
    token = ""
    chat = ""
    if TELEGRAM_ENV.exists():
        env = {}
        for line in TELEGRAM_ENV.read_text(encoding="utf-8", errors="replace").splitlines():
            key, _, value = line.partition("=")
            if key.strip() and value.strip():
                env[key.strip()] = value.strip()
        token = env.get("TELEGRAM_BOT_TOKEN", "")
        chat = env.get("TELEGRAM_CHAT_ID", "")
    token = os.environ.get("TELEGRAM_BOT_TOKEN", token)
    chat = os.environ.get("TELEGRAM_CHAT_ID", chat)
    if not token or not chat:
        return
    data = json.dumps({"chat_id": chat, "text": text[:4096]}).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage",
        data=data, headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        urllib.request.urlopen(req, timeout=10).read()
    except Exception as exc:
        log("error", f"telegram notify failed: {exc}")


ARRIVALS = LOGS / "arrivals.jsonl"  # assistant 자동 알림용 도착 기록(메타만, 로그 본문 아님)


def record_arrival(code, host, user, local_ip, source_ip, saved, session=""):
    """도착 메타를 남긴다. VM 감시가 이 파일을 읽어 assistant에게 알린다."""
    log_dirs()
    item = {"ts": time.strftime("%Y-%m-%d %H:%M:%S"), "receipt": code,
            "host": host, "user": user, "local_ip": local_ip,
            "source_ip": source_ip, "file": saved, "session": session}
    _append_jsonl(ARRIVALS, item)


def notify_log_arrival(code, host, user="", local_ip="", source_ip="", session=""):
    """도착 알림. 접수 코드, 장비(호스트+IP), 사용자, 시각을 줄 단위로 보낸다.

    5분 쿨다운 동안 도착한 건은 모아 두었다가 요약 한 건으로 보낸다.
    """
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    now = time.time()
    if now - LOG_NOTIFY_LAST[0] <= 300:
        LOG_NOTIFY_PENDING[0] += 1
        return
    pending = LOG_NOTIFY_PENDING[0]
    LOG_NOTIFY_PENDING[0] = 0
    LOG_NOTIFY_LAST[0] = now
    ips = []
    if local_ip:
        ips.append(f"로컬 {local_ip}")
    if source_ip and source_ip != local_ip:
        ips.append(f"접속 {source_ip}")
    device_line = host + (f" ({', '.join(ips)})" if ips else "")
    lines = ["[silent-nas][silent-inbox] 셋업 로그 도착",
             f"접수 코드: {code}",
             f"장비: {device_line}"]
    if user:
        lines.append(f"사용자: {user}")
    if session:
        lines.append(f"세션 번호: {session}")
    lines.append(f"시각: {stamp}")
    if pending:
        lines.append(f"그 사이 {pending}건 더 도착")
    threading.Thread(target=notify_telegram, args=("\n".join(lines),), daemon=True).start()


def flush_log_notify():
    """쿨다운이 끝난 뒤 모아 둔 도착 건수를 요약 알림으로 보낸다."""
    while True:
        time.sleep(60)
        if LOG_NOTIFY_PENDING[0] and time.time() - LOG_NOTIFY_LAST[0] > 300:
            pending = LOG_NOTIFY_PENDING[0]
            LOG_NOTIFY_PENDING[0] = 0
            LOG_NOTIFY_LAST[0] = time.time()
            stamp = time.strftime("%Y-%m-%d %H:%M:%S")
            notify_telegram(
                "[silent-nas][silent-inbox] 셋업 로그 추가 도착\n"
                f"건수: {pending}건\n시각: {stamp}")


def valid_log_payload(body):
    """silent-log-v3 형식 검사. 옛 이름 SILENTSDK-LOG-3과 구형 1/2도 대기열 호환을 위해 받는다.

    3: 머리글, 감싼 키, IV, 암호문, HMAC-SHA256 태그(32바이트) 5줄.
    태그 검증은 복호화 도구(decrypt-log.py)가 개인키로 키를 푼 뒤 한다.
    서버는 개인키를 읽지 않는다.
    """
    try:
        lines = body.decode("ascii").strip().splitlines()
    except UnicodeDecodeError:
        return False
    if lines and lines[0] in ("silent-log-v3", "SILENTSDK-LOG-3"):
        if len(lines) != 5:
            return False
    elif len(lines) != 4 or not lines or lines[0] not in ("SILENTSDK-LOG-1", "SILENTSDK-LOG-2"):
        return False
    try:
        wrapped = base64.b64decode(lines[1], validate=True)
        iv = base64.b64decode(lines[2], validate=True)
        cipher = base64.b64decode(lines[3], validate=True)
        mac = base64.b64decode(lines[4], validate=True) if len(lines) == 5 else b""
    except Exception:  # noqa: BLE001 - 잘못된 base64는 형식 검증 실패(False)로 돌려준다.
        return False
    # NAS RSA key is 3072-bit, so the wrapped AES key is 384 bytes.
    if len(lines) == 5 and len(mac) != 32:
        return False
    return len(wrapped) in (256, 384, 512) and len(iv) == 16 and len(cipher) % 16 == 0 and len(cipher) > 0
TOTP_SECRET_FILE = BASE / "totp-secret.txt"
if TOTP_SECRET_FILE.exists():
    TOTP_SECRET = TOTP_SECRET_FILE.read_text().strip()
else:
    TOTP_SECRET = base64.b32encode(secrets.token_bytes(20)).decode().rstrip("=")
    TOTP_SECRET_FILE.write_text(TOTP_SECRET)
    os.chmod(TOTP_SECRET_FILE, 0o600)


def totp_code(counter):
    key = base64.b32decode(TOTP_SECRET + "=" * (-len(TOTP_SECRET) % 8))
    digest = hmac.new(key, struct.pack(">Q", counter), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    value = struct.unpack(">I", digest[offset:offset + 4])[0] & 0x7FFFFFFF
    return f"{value % 1000000:06d}"


def valid_totp(code):
    if not (len(code) == 6 and code.isdigit()):
        return False
    counter = int(time.time()) // 30
    return any(secrets.compare_digest(code, totp_code(counter + delta))
               for delta in (-1, 0, 1))
ATTEMPTS = {}  # ip -> [실패 횟수, 잠금 해제 시각]
CODE_FILE = BASE / "code.txt"
if CODE_FILE.exists():
    CODE = CODE_FILE.read_text().strip()
else:
    CODE = secrets.token_urlsafe(9)
    CODE_FILE.write_text(CODE)
    os.chmod(CODE_FILE, 0o600)

if TOKEN_FILE.exists():
    TOKEN = TOKEN_FILE.read_text().strip()
else:
    TOKEN = secrets.token_urlsafe(24)
    TOKEN_FILE.write_text(TOKEN)
    os.chmod(TOKEN_FILE, 0o600)

PAGE = """<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Muse silent-inbox</title>
<style>
body{font-family:system-ui,sans-serif;margin:0;background:#0f1115;color:#e8eaf0;font-size:15px;line-height:1.5}
header{position:fixed;top:0;left:0;right:0;background:#1c1f26;border-bottom:1px solid #2a2e38;padding:10px 14px;display:flex;align-items:center;gap:10px;z-index:10}
.avatar{width:40px;height:40px;border-radius:50%;background:#f3e9dc;color:#333;display:flex;align-items:center;justify-content:center;font-size:20px}
.hname{font-weight:700;font-size:17px}.hstatus{color:#9aa3b2;font-size:12px}
#log{padding:76px 12px 180px}
.meta{font-size:11px;color:#9aa3b2;margin:0 4px 2px}
.me .meta{color:#cfe0ff;text-align:right}
.attach{display:inline-block;margin-top:6px;padding:6px 10px;border:1px solid #555;border-radius:8px;font-size:13px}
.msg{margin:8px 0;padding:10px 12px;border-radius:12px;max-width:85%;white-space:pre-wrap;word-break:break-word}
.me{background:#2563eb;margin-left:auto}
.muse{background:#1c1f26;border:1px solid #2a2e38}
.cmd{background:#000;border:1px solid #555;padding:8px;border-radius:8px;font-family:monospace;white-space:pre-wrap}
button{cursor:pointer;padding:12px 20px;font-size:16px;border-radius:10px;border:0;background:#2563eb;color:#fff}
#file{flex:1;color:#e8eaf0}
#bar{position:fixed;bottom:0;left:0;right:0;background:#1c1f26;padding:10px;display:flex;flex-wrap:wrap;gap:8px;box-sizing:border-box}
textarea{flex:1 1 100%;height:90px;box-sizing:border-box;background:#0f1115;color:#e8eaf0;font-size:15px;line-height:1.5;border:1px solid #555;border-radius:8px;padding:8px}
</style></head><body>
<header><div class="avatar">M</div><div><div class="hname">Muse</div><div class="hstatus">silent-inbox · 로그와 명령 주고받기</div></div></header>
<div id="log"></div>
<div id="bar">
<textarea id="text" placeholder="메시지 입력"></textarea>
<input type="file" id="file">
<button id="send">보내기</button>
</div>
<script>
const token = new URLSearchParams(location.search).get('t') || '';
let lastJson = '';
async function copyText(text, btn){
  let ok = false;
  try{ await navigator.clipboard.writeText(text); ok = true; }
  catch(e){
    const t = document.createElement('textarea');
    t.value = text; t.readOnly = true;
    t.style.position = 'fixed'; t.style.opacity = '0';
    document.body.appendChild(t);
    t.focus(); t.select(); t.setSelectionRange(0, text.length);
    try{ ok = document.execCommand('copy'); }catch(e2){ ok = false; }
    t.remove();
  }
  btn.textContent = ok ? '복사됨' : '복사 실패, 명령을 길게 눌러 복사';
  setTimeout(() => { btn.textContent = '명령 복사'; }, 3000);
}
async function load(){
  const r = await fetch('/api/messages?t=' + encodeURIComponent(token));
  if(!r.ok) return;
  const raw = await r.text();
  if(raw === lastJson) return;
  const first = lastJson === '';
  lastJson = raw;
  const data = JSON.parse(raw);
  const nearBottom = window.innerHeight + window.scrollY >= document.body.scrollHeight - 200;
  const log = document.getElementById('log');
  log.innerHTML = '';
  for(const m of data){
    const d = document.createElement('div');
    d.className = 'msg ' + (m.from === 'me' ? 'me' : 'muse');
    d.textContent = m.text || '';
    if(m.file){ d.textContent += '\\n[첨부] ' + m.file; }
    if(m.cmd){
      const c = document.createElement('div'); c.className='cmd'; c.textContent=m.cmd; d.appendChild(c);
      const b=document.createElement('button'); b.textContent='명령 복사';
      b.onclick=() => copyText(m.cmd, b); d.appendChild(b);
    }
    log.appendChild(d);
  }
  if(first || nearBottom) window.scrollTo(0, document.body.scrollHeight);
}
document.getElementById('send').onclick = async () => {
  const btn = document.getElementById('send');
  const text = document.getElementById('text').value;
  const f = document.getElementById('file').files[0];
  if(!text.trim() && !f) return;
  btn.disabled = true;
  try{
    let fileName = '';
    if(f){
      const buf = await f.arrayBuffer();
      const r = await fetch('/api/upload?t=' + encodeURIComponent(token) + '&name=' + encodeURIComponent(f.name),
        {method:'POST', body: buf});
      if(!r.ok) throw new Error('upload ' + r.status);
      const j = await r.json(); fileName = j.saved || '';
      if(!fileName) throw new Error('upload empty');
    }
    const r = await fetch('/api/messages?t=' + encodeURIComponent(token), {method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({from:'me', text, file:fileName})});
    if(!r.ok) throw new Error('message ' + r.status);
    document.getElementById('text').value='';
    document.getElementById('file').value='';
    await load();
  }catch(e){
    alert('전송 실패: ' + e.message);
  }finally{
    btn.disabled = false;
  }
};
load(); setInterval(load, 5000);
</script></body></html>"""


LOGIN_PAGE = """<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Muse silent-inbox</title>
<style>body{font-family:system-ui,sans-serif;background:#0f1115;color:#e8eaf0;display:flex;align-items:center;justify-content:center;height:100vh;margin:0}
.box{text-align:center}input{font-size:28px;letter-spacing:8px;text-align:center;width:220px;padding:12px;border-radius:10px;border:1px solid #555;background:#1c1f26;color:#fff}
button{display:block;margin:16px auto;padding:12px 32px;font-size:17px;border:0;border-radius:10px;background:#2563eb;color:#fff}</style></head>
<body><div class="box"><h2>silent-inbox</h2><p>인증 앱의 6자리 숫자를 입력하세요</p>
<input id="pin" inputmode="numeric" maxlength="6" autocomplete="off">
<button id="go">들어가기</button><p id="err"></p></div>
<script>
document.getElementById('go').onclick=async()=>{
 const pin=document.getElementById('pin').value;
 const r=await fetch('/api/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({pin})});
 if(r.ok){location.href='/';}else{document.getElementById('err').textContent='숫자가 틀렸거나 잠겼습니다';}
};
</script></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def scope(self, query):
        """인증 범위. 전체 권한은 'full', 디버그 세션은 세션 id, 없으면 None."""
        if secrets.compare_digest(query.get("t", [""])[0], TOKEN):
            return "full"
        cookie = self.headers.get("Cookie", "")
        session_sid = None
        for part in cookie.split(";"):
            name, _, value = part.strip().partition("=")
            if name == "auth" and secrets.compare_digest(value, TOKEN):
                return "full"
            if name == "session":
                session_sid = valid_session_cookie(value) or session_sid
        return session_sid

    def authorized(self, query):
        return self.scope(query) is not None

    def client_ip(self):
        """속도 제한 키. 프록시 뒤(루프백 상대)에서는 X-Forwarded-For를 쓴다."""
        peer = self.client_address[0]
        if peer in ("127.0.0.1", "::1"):
            forwarded = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            if forwarded:
                return forwarded
        return peer

    def content_length(self, cap):
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            return -1
        return length if 0 <= length <= cap else -1

    def reply(self, code, body, content_type="application/json"):
        raw = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/healthz":
            return self.reply(200, "ok", "text/plain")
        if parsed.path.startswith("/s/"):
            ip = self.client_ip()
            fails, locked_until = ATTEMPTS.get(ip, [0, 0])
            if time.time() < locked_until:
                return self.reply(429, "locked", "text/plain")
            sid = find_session_by_code(parsed.path[3:])
            if sid:
                ATTEMPTS.pop(ip, None)
                # 일회용: 입장 코드 해시를 쿠키 토큰 해시로 교체해 코드 재사용을 막는다
                cookie_token = secrets.token_urlsafe(24)
                with SESSION_LOCK:
                    sessions = prune_sessions(load_sessions())
                    if sid in sessions:
                        sessions[sid]["code_hash"] = hashlib.sha256(cookie_token.encode()).hexdigest()
                        save_sessions(sessions)
                self.send_response(302)
                self.send_header("Location", "/")
                self.send_header("Set-Cookie",
                    f"session={sid}.{cookie_token}; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age={SESSION_TTL}")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if secrets.compare_digest(parsed.path[3:], CODE):
                ATTEMPTS.pop(ip, None)
                self.send_response(302)
                self.send_header("Location", "/")
                self.send_header("Set-Cookie", f"auth={TOKEN}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            fails += 1
            ATTEMPTS[ip] = [0, time.time() + 300] if fails >= 5 else [fails, 0]
            return self.reply(403, "forbidden", "text/plain")
        if parsed.path == "/" and not self.authorized(query):
            return self.reply(200, LOGIN_PAGE, "text/html; charset=utf-8")
        scope = self.scope(query)
        if scope is None:
            return self.reply(403, "forbidden", "text/plain")
        if parsed.path == "/":
            return self.reply(200, PAGE, "text/html; charset=utf-8")
        if parsed.path == "/api/messages":
            items = []
            if DATA.exists():
                for line in DATA.read_text().splitlines():
                    if line.strip():
                        item = json.loads(line)
                        # 디버그 세션은 자기 세션 메시지만 본다
                        if scope == "full" or item.get("session") == scope:
                            items.append(item)
            return self.reply(200, json.dumps(items, ensure_ascii=False))
        return self.reply(404, "not found", "text/plain")

    def do_POST(self):
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)
        if parsed.path == "/api/login":
            ip = self.client_ip()
            fails, locked_until = ATTEMPTS.get(ip, [0, 0])
            if time.time() < locked_until:
                return self.reply(429, "locked", "text/plain")
            length = self.content_length(1024)
            if length < 0:
                return self.reply(413, "too large", "text/plain")
            body = self.rfile.read(length)
            try:
                pin = str(json.loads(body or b"{}").get("pin", ""))
            except (ValueError, TypeError, AttributeError) as exc:
                log("warn", f"login body parse failed: {exc}")
                pin = ""
            if valid_totp(pin):
                ATTEMPTS.pop(ip, None)
                raw = b"{}"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Set-Cookie", f"auth={TOKEN}; Path=/; HttpOnly; SameSite=Lax; Max-Age=86400")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
                return
            fails += 1
            if fails >= 5:
                ATTEMPTS[ip] = [0, time.time() + 300]
            else:
                ATTEMPTS[ip] = [fails, 0]
            return self.reply(403, "wrong code", "text/plain")
        if parsed.path == "/api/session":
            # 장비가 만든 일회용 코드를 등록한다. 발급 권한은 로그 토큰과 같다.
            if not secrets.compare_digest(self.headers.get("X-Log-Token", ""), LOG_TOKEN):
                return self.reply(403, "forbidden", "text/plain")
            ip = self.client_ip()
            with SESSION_LOCK:
                count, window = SESSION_ATTEMPTS.get(ip, [0, time.time()])
                if time.time() - window > 3600:
                    count, window = 0, time.time()
                if count >= 10:
                    return self.reply(429, "rate limited", "text/plain")
                SESSION_ATTEMPTS[ip] = [count + 1, window]
            length = self.content_length(4096)
            if length < 0:
                return self.reply(413, "too large", "text/plain")
            body = self.rfile.read(length)
            try:
                req = json.loads(body or b"{}")
            except (ValueError, UnicodeDecodeError) as exc:
                log("warn", f"session body parse failed: {exc}")
                req = {}
            if not isinstance(req, dict):
                req = {}
            code = str(req.get("code", ""))
            if not re.fullmatch(r"[A-Za-z0-9_-]{16,64}", code):
                return self.reply(400, "bad code", "text/plain")
            host = re.sub(r"[^A-Za-z0-9_-]", "", str(req.get("host", "unknown")))[:40] or "unknown"
            device = re.sub(r"[^A-Za-z0-9_-]", "", str(req.get("device", "unknown")))[:40] or "unknown"
            with SESSION_LOCK:
                sessions = prune_sessions(load_sessions())
                if len(sessions) >= 50:
                    return self.reply(429, "too many sessions", "text/plain")
                digest = hashlib.sha256(code.encode()).hexdigest()
                if any(secrets.compare_digest(item.get("code_hash", ""), digest)
                       for item in sessions.values()):
                    return self.reply(409, "duplicate code", "text/plain")
                sid = secrets.token_hex(6).upper()
                while sid in sessions:
                    sid = secrets.token_hex(6).upper()
                sessions[sid] = {
                    "code_hash": digest,
                    "created": time.time(),
                    "expires": time.time() + SESSION_TTL,
                    "host": host, "device": device,
                }
                save_sessions(sessions)
            if time.time() - SESSION_NOTIFY_LAST[0] > 300:
                SESSION_NOTIFY_LAST[0] = time.time()
                stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                threading.Thread(target=notify_telegram, args=(
                    "[silent-nas][silent-inbox] 디버그 세션 시작\n"
                    f"세션 번호: {sid}\n장비: {device}/{host}\n시각: {stamp}",),
                    daemon=True).start()
            return self.reply(200, json.dumps({"session": sid, "expires_in": SESSION_TTL}))
        if parsed.path == "/api/log":
            # 쓰기 전용 수신: 로그 토큰으로는 보내기만 되고 읽을 수 없다
            if not secrets.compare_digest(self.headers.get("X-Log-Token", ""), LOG_TOKEN):
                return self.reply(403, "forbidden", "text/plain")
            ip = self.client_ip()
            count, window = LOG_ATTEMPTS.get(ip, [0, time.time()])
            if time.time() - window > 3600:
                count, window = 0, time.time()
            if count >= 10:
                return self.reply(429, "rate limited", "text/plain")
            LOG_ATTEMPTS[ip] = [count + 1, window]
            if time.time() - LOG_GLOBAL[1] > 3600:
                LOG_GLOBAL[0], LOG_GLOBAL[1] = 0, time.time()
            if LOG_GLOBAL[0] >= 60:
                return self.reply(429, "rate limited", "text/plain")
            LOG_GLOBAL[0] += 1
            length = int(self.headers.get("Content-Length", 0))
            if length <= 0 or length > LOG_MAX_BYTES:
                # 응답 전에 본문을 버리며 읽어야 클라이언트가 413을 받을 수 있다
                remaining = min(length, 64 * 1024 * 1024)
                while remaining > 0:
                    chunk = self.rfile.read(min(65536, remaining))
                    if not chunk:
                        break
                    remaining -= len(chunk)
                self.close_connection = True
                return self.reply(413, "too large", "text/plain")
            body = self.rfile.read(length)
            if len(body) != length or not valid_log_payload(body):
                return self.reply(400, "bad format", "text/plain")
            digest = hashlib.sha256(body).hexdigest()
            claimed = self.headers.get("X-Log-Sha256", "")
            if claimed and not secrets.compare_digest(claimed.lower(), digest):
                return self.reply(400, "hash mismatch", "text/plain")
            code = re.sub(r"[^A-Za-z0-9-]", "", self.headers.get("X-Log-Code", ""))[:16] or "legacy"
            host = re.sub(r"[^A-Za-z0-9_-]", "", self.headers.get("X-Log-Host", query.get("host", ["unknown"])[0]))[:40] or "unknown"
            device = re.sub(r"[^A-Za-z0-9_-]", "", self.headers.get("X-Log-Device", "unknown"))[:40] or "unknown"
            user = re.sub(r"[^A-Za-z0-9_.-]", "", self.headers.get("X-Log-User", ""))[:40]
            session = re.sub(r"[^A-Za-z0-9]", "", self.headers.get("X-Log-Session", ""))[:16]
            if session and session not in prune_sessions(load_sessions()):
                session = ""  # 살아 있는 세션이 아니면 번호를 믿지 않는다
            ip_re = r"\d{1,3}(?:\.\d{1,3}){3}"
            m = re.fullmatch(ip_re, self.headers.get("X-Log-Local-Ip", "").strip())
            local_ip = m.group(0) if m else ""
            forwarded = self.headers.get("X-Forwarded-For", "").split(",")[0].strip()
            source_ip = forwarded if re.fullmatch(ip_re, forwarded) else ip
            if source_ip in ("127.0.0.1", "::1"):
                source_ip = ""
            with LOG_LOCK:
                log_dirs()
                # 같은 해시가 이미 있으면 중복 저장 없이 같은 접수 응답을 돌려준다
                for state in LOG_STATES:
                    for existing in (LOGS / state).glob(f"*-{digest[:16]}.enc"):
                        return self.reply(200, json.dumps(
                            {"saved": existing.name, "receipt": code, "sha256": digest, "duplicate": True}))
                try:
                    gc_logs()
                except Exception as exc:
                    log("error", f"gc failed: {exc}")
                total = sum(f.stat().st_size for state in LOG_STATES
                            for f in (LOGS / state).glob("*.enc"))
                if total + len(body) > LOG_TOTAL_MAX_BYTES:
                    # 격리와 읽은 로그를 지운 뒤에도 상한을 넘으면 거부한다.
                    # 확인됐지만 안 읽은 로그는 지우지 않으므로 여기서 막는다.
                    if time.time() - LOG_FULL_ALERT_LAST[0] > 3600:
                        LOG_FULL_ALERT_LAST[0] = time.time()
                        stamp = time.strftime("%Y-%m-%d %H:%M:%S")
                        threading.Thread(target=notify_telegram, args=(
                            "[silent-nas][silent-inbox] 셋업 로그 수신 거부\n"
                            f"사유: 저장 공간 상한 초과\n시각: {stamp}",),
                            daemon=True).start()
                    return self.reply(507, "storage full", "text/plain")
                stamp = time.strftime("%Y%m%d-%H%M%S")
                saved = f"{stamp}-{code}-{digest[:16]}.enc"
                target = LOGS / "quarantine" / saved
                tmp = target.with_suffix(".tmp")
                with tmp.open("wb") as fh:
                    fh.write(body)
                    fh.flush()
                    os.fsync(fh.fileno())
                tmp.rename(target)
                item = {"ts": time.time(), "from": "setup",
                        "text": f"셋업 로그 도착: 접수 코드 {code}, 장비 {device}/{host}, {len(body)} bytes (격리)"}
                _append_jsonl(DATA, item)
                record_arrival(code, host, user, local_ip, source_ip, saved, session)
                notify_log_arrival(code, host, user, local_ip, source_ip, session)
                try:
                    gc_logs()
                except Exception as exc:
                    log("error", f"gc failed: {exc}")
                return self.reply(200, json.dumps({"saved": saved, "receipt": code, "sha256": digest}))
        scope = self.scope(query)
        if scope is None:
            return self.reply(403, "forbidden", "text/plain")
        length = self.content_length(MAX_BODY)
        if length < 0:
            return self.reply(413, "too large", "text/plain")
        body = self.rfile.read(length)
        if parsed.path == "/api/messages":
            try:
                item = json.loads(body or b"{}")
            except (ValueError, UnicodeDecodeError) as exc:
                log("warn", f"message body parse failed: {exc}")
                return self.reply(400, "bad json", "text/plain")
            if not isinstance(item, dict):
                return self.reply(400, "bad json", "text/plain")
            if scope != "full":
                count, window = SESSION_MSG_ATTEMPTS.get(scope, [0, time.time()])
                if time.time() - window > 3600:
                    count, window = 0, time.time()
                if count >= 100 or len(str(item.get("text", ""))) > 4000:
                    return self.reply(429, "rate limited", "text/plain")
                SESSION_MSG_ATTEMPTS[scope] = [count + 1, window]
            item["ts"] = time.time()
            if scope != "full":
                # 디버그 세션은 자기 이름으로만, 명령 없이 보낼 수 있다
                item["from"] = "me"
                item["session"] = scope
                item.pop("cmd", None)
            else:
                item.setdefault("from", "me")
            _append_jsonl(DATA, item)
            return self.reply(200, "{}")
        if parsed.path == "/api/upload":
            if scope != "full":
                return self.reply(403, "forbidden", "text/plain")
            name = Path(query.get("name", ["file"])[0]).name or "file"
            saved = f"{int(time.time())}-{name}"
            UPLOADS.mkdir(exist_ok=True)
            (UPLOADS / saved).write_bytes(body)
            return self.reply(200, json.dumps({"saved": saved}))
        return self.reply(404, "not found", "text/plain")


if __name__ == "__main__":
    # 기본은 역방향 프록시 뒤의 localhost 전용. 외부 공개는 DSM HTTPS 프록시가 맡는다.
    host = os.environ.get("SECRET_CHAT_HOST", "127.0.0.1")
    port = int(os.environ.get("SECRET_CHAT_PORT", "6874"))
    log_dirs()
    try:
        gc_logs()
    except Exception as exc:
        log("error", f"gc failed: {exc}")
    threading.Thread(target=gc_loop, daemon=True).start()
    threading.Thread(target=flush_log_notify, daemon=True).start()
    log("info", f"listening on {host}:{port} token_len={len(TOKEN)}")
    ThreadingHTTPServer((host, port), Handler).serve_forever()
