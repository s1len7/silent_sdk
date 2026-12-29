# Monitor page server for tools/silent-tray.
# Python standard library only. Serves a mobile page listing the services
# from tray-config.json and lets a phone on the same Wi-Fi start/stop them
# through their scheduled tasks. Monitoring (page + status) is open on the
# LAN; start/stop needs authentication: the ?t=<token> from
# monitor-token.txt, an ID/password login (monitor-auth.json, hashed), or
# the remembered-device cookie issued after either login.
import argparse
import base64
import getpass
import hashlib
import ctypes
import ctypes.wintypes as wt
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "silent-log"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import core  # noqa: E402
import silent_log  # noqa: E402

silent_log.configure(module="silent-tray", file="")

HERE = core.HERE
PROTECTED_TASKS = core.PROTECTED_TASKS
CACHE_SECONDS = core.CACHE_SECONDS
COOKIE_NAME = "tray_monitor_auth"
COOKIE_DAYS = 180
PBKDF2_ROUNDS = 200_000
TASK_CACHE_SECONDS = core.TASK_CACHE_SECONDS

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
    return core.build_status(config_path, force=force, base_dir=HERE)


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
    return hmac.compare_digest(sig, expected)



PAGE = """<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>백그라운드 모니터</title>
<style>
body{font-family:-apple-system,sans-serif;margin:0;padding:16px;
background:#f2f2f7;color:#111}
@media(prefers-color-scheme:dark){body{background:#000;color:#eee}
.row{background:#1c1c1e!important}}
h1{font-size:20px;margin:4px 0 12px}
.row{background:#fff;border-radius:12px;padding:12px 14px;margin:8px 0;
display:flex;align-items:center;gap:10px}
.dot{width:12px;height:12px;border-radius:50%;flex:none}
.on{background:#30d158}.half{background:#ff9f0a}.off{background:#8e8e93}
.bad{background:#ff453a}
.name{flex:1;font-size:16px;word-break:break-all}
.sub{font-size:12px;opacity:.6}
button{font-size:15px;padding:8px 14px;border:0;border-radius:9px;
background:#0a84ff;color:#fff}
button.stop{background:#ff453a}button:disabled{opacity:.35}
.spin{display:inline-block;width:14px;height:14px;border:2px solid #fff6;
border-top-color:#fff;border-radius:50%;vertical-align:-2px;margin-right:6px;
animation:sp .7s linear infinite}@keyframes sp{to{transform:rotate(360deg)}}
#msg{font-size:13px;opacity:.7;margin-top:10px}
#login{background:#fff;border-radius:12px;padding:12px 14px;margin:8px 0}
@media(prefers-color-scheme:dark){#login{background:#1c1c1e}}
#login input{font-size:16px;padding:8px;width:100%;box-sizing:border-box;
margin:4px 0;border:1px solid #8884;border-radius:8px;background:transparent;
color:inherit}
#login .hint{font-size:12px;opacity:.6;margin-bottom:6px}
</style></head><body>
<h1>백그라운드 모니터</h1>
<div id="updBox" hidden style="display:flex;gap:8px;align-items:center;margin:6px 0 10px;flex-wrap:wrap">
<span id="verTag" class="sub" style="flex:1"></span>
<button id="updBtn" style="background:#3a3a3c">업데이트 확인</button>
<div id="updMsg" class="sub" style="flex-basis:100%;margin-top:2px;min-height:1.2em"></div>
</div>
<div id="login" hidden>
<div class="hint">켜기/끄기는 인증 후 사용할 수 있습니다.</div>
<input id="uid" placeholder="아이디" autocomplete="username">
<input id="upw" type="password" placeholder="비밀번호" autocomplete="current-password">
<button id="loginBtn">로그인</button>
<input id="utoken" placeholder="토큰">
<button id="tokenBtn">토큰으로 인증</button>
</div>
<div id="list">불러오는 중…</div><div id="msg"></div>
<h1>장비별 SSH 상태</h1><div id="ssh">불러오는 중…</div>
<h1>예약 작업</h1><div id="tasks">불러오는 중…</div>
<h1>에이전트 프로세스</h1><div id="procs">불러오는 중…</div>
<script>
const t=new URLSearchParams(location.search).get('t')||'';
const list=document.getElementById('list'),msg=document.getElementById('msg');
const loginBox=document.getElementById('login');
const updBox=document.getElementById('updBox'),verTag=document.getElementById('verTag');
const updMsg=document.getElementById('updMsg');
const updBtn=document.getElementById('updBtn');
let updState='idle';
function setUpdState(state){
  updState=state;
  const busy=(state==='checking'||state==='applying');
  updBtn.disabled=busy;
  updBtn.style.opacity=busy?'.5':'1';
  if(state==='idle'){updBtn.textContent='업데이트 확인';updBtn.style.background='#3a3a3c';}
  else if(state==='checking'){updBtn.textContent='확인 중…';updBtn.style.background='#3a3a3c';}
  else if(state==='available'){updBtn.textContent='업데이트 적용';updBtn.style.background='#30d158';}
  else if(state==='applying'){updBtn.textContent='적용 중…';updBtn.style.background='#30d158';}
}
async function checkUpdate(){
  setUpdState('checking');
  updMsg.textContent='[1/1] 원격 버전 확인 중…';
  try{
    const r=await fetch('/api/update-check?t='+encodeURIComponent(t));
    const d=await r.json();
    if(!r.ok){updMsg.textContent=d.error||'확인 실패';setUpdState('idle');return;}
    verTag.textContent=(d.running&&d.running.label)||'';
    if(d.update_available){
      updMsg.textContent='업데이트 있음: '+(d.remote&&d.remote.label||'');
      setUpdState('available');
    }else{
      updMsg.textContent='최신 버전 ('+(d.running&&d.running.label||'')+')';
      setUpdState('idle');
    }
  }catch(e){updMsg.textContent='연결 실패';setUpdState('idle');}
}
async function waitForRestart(prevLabel){
  const maxTries=12;
  for(let i=1;i<=maxTries;i++){
    updMsg.textContent='[3/3] 재시작 복귀 확인 중… ('+i+'/'+maxTries+')';
    await new Promise(res=>setTimeout(res,1500));
    try{
      const r=await fetch('/api/update-check?t='+encodeURIComponent(t));
      if(!r.ok)continue;
      const d=await r.json();
      const next=(d.running&&d.running.label)||'';
      if(next)verTag.textContent=next;
      if(!prevLabel||next!==prevLabel||i>=3){
        updMsg.textContent=next&&next!==prevLabel
          ?('업데이트 완료: '+next)
          :('재시작 완료 ('+(next||'정상')+')');
        refresh();
        return;
      }
    }catch(e){}
  }
  updMsg.textContent='복귀 대기 시간 초과 — 잠시 후 새로고침하세요';
}
async function applyUpdate(){
  const prevLabel=verTag.textContent||'';
  setUpdState('applying');
  updMsg.textContent='[1/3] git pull 및 업데이트 적용 중…';
  let needPoll=false;
  try{
    const r=await fetch('/api/update?t='+encodeURIComponent(t),{method:'POST',
      headers:{'Content-Type':'application/json'},body:'{}'});
    const d=await r.json();
    if(!r.ok){updMsg.textContent=d.error||'업데이트 실패';setUpdState('available');return;}
    if(d.restart_needed){
      needPoll=true;
      updMsg.textContent='[2/3] 재시작 대기 중…';
    }else{
      updMsg.textContent=d.message||'최신 상태입니다.';
      refresh();
    }
  }catch(e){
    needPoll=true;
    updMsg.textContent='[2/3] 재시작 연결 전환 중…';
  }
  if(needPoll)await waitForRestart(prevLabel);
  setUpdState('idle');
}
updBtn.onclick=()=>{
  if(updState==='idle')checkUpdate();
  else if(updState==='available')applyUpdate();
};
async function login(body){
  try{
    const r=await fetch('/api/login',{method:'POST',
      headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    msg.textContent=r.ok?'인증됐습니다.':'인증 실패';
  }catch(e){msg.textContent='연결 실패';}
  refresh();
}
document.getElementById('loginBtn').onclick=()=>login({
  id:document.getElementById('uid').value,
  password:document.getElementById('upw').value});
document.getElementById('tokenBtn').onclick=()=>login({
  token:document.getElementById('utoken').value});
const pending={};
async function act(name,action){
  pending[name]=action;refresh();
  msg.textContent=name+' '+(action==='start'?'켜는 중…':'끄는 중…');
  try{
    const r=await fetch('/api/'+action+'?t='+encodeURIComponent(t),{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({name})});
    const d=await r.json();
    if(r.ok){
      msg.textContent=d.state==='already-running'
        ?name+' 이미 실행 중입니다':name+' 완료';
    }else{
      msg.textContent=name+' 실패';
      alert(name+' 실행 실패\\n\\n오류: '+(d.error||r.status)+
        '\\n로그: '+(d.log||'tools/silent-tray/tray-events.log'));
    }
  }catch(e){
    msg.textContent='연결 실패';
    alert(name+' 실행 실패\\n\\n오류: '+e+
      '\\n로그: tools/silent-tray/tray-events.log');
  }
  delete pending[name];
  setTimeout(refresh,1200);
}
async function refresh(){
  const ctl=new AbortController();
  const timer=setTimeout(()=>ctl.abort(),8000);
  try{
    const r=await fetch('/api/status?t='+encodeURIComponent(t),
      {signal:ctl.signal});
    if(!r.ok)throw new Error(r.status);
    const d=await r.json();list.innerHTML='';
    loginBox.hidden=!!d.authenticated;
    updBox.hidden=!d.authenticated;
    for(const s of d.services){
      const row=document.createElement('div');row.className='row';
      const dot=document.createElement('span');
      dot.className='dot '+(s.alive?(s.portOk?'on':'half'):'off');
      const name=document.createElement('span');name.className='name';
      name.textContent=s.name;
      const sub=document.createElement('div');sub.className='sub';
      sub.textContent=(s.alive?'켜짐':(s.expectedOff?'꺼짐(의도적)':'꺼짐'))+
        (s.port?' · 포트 '+s.port+(s.alive?(s.portOk?' 응답':' 무응답'):''):'')+
        (s.taskState?' · 작업 '+s.taskState:'');
      name.appendChild(sub);
      const btn=document.createElement('button');
      const pend=pending[s.name];
      if(pend){
        btn.innerHTML='<span class="spin"></span>'+
          (pend==='start'?'켜는 중…':'끄는 중…');
        btn.disabled=true;
      }else{
        btn.textContent=s.alive?'끄기':'켜기';
        btn.disabled=!s.task||!d.authenticated;
      }
      btn.className=s.alive?'stop':'';
      btn.onclick=()=>{if(!s.alive||confirm(s.name+' 끌까요?'))
        act(s.name,s.alive?'stop':'start');};
      row.append(dot,name,btn);list.appendChild(row);
    }

    const ssh=d.ssh||{state:'none',devices:[]};
    const sshEl=document.getElementById('ssh');sshEl.innerHTML='';
    const ageText=ssh.ageSeconds==null?''
      :(ssh.ageSeconds<90?ssh.ageSeconds+'초 전'
        :Math.round(ssh.ageSeconds/60)+'분 전');
    if(ssh.state!=='fresh'){
      const row=document.createElement('div');row.className='row';
      const dot=document.createElement('span');
      dot.className='dot '+(ssh.state==='stale'?'bad':'off');
      const name=document.createElement('span');name.className='name';
      name.textContent=ssh.state==='stale'
        ?'Muse VM 갱신 끊김 (SSH 연결 안 됨으로 추정)'
        :'Muse VM 갱신 기록 없음';
      const sub=document.createElement('div');sub.className='sub';
      sub.textContent=ageText?'마지막 갱신 '+ageText:'';
      name.appendChild(sub);row.append(dot,name);sshEl.appendChild(row);
    }
    for(const dev of ssh.devices){
      const row=document.createElement('div');row.className='row';
      const dot=document.createElement('span');
      dot.className='dot '+(ssh.state!=='fresh'?'off'
        :(dev.ok?'on':'bad'));
      const name=document.createElement('span');name.className='name';
      name.textContent=dev.name;
      const sub=document.createElement('div');sub.className='sub';
      sub.textContent=(dev.ok?'SSH 연결됨':'SSH 실패')+
        (dev.ms?' · '+dev.ms+'ms':'')+
        (!dev.ok&&dev.error?' · '+dev.error:'')+
        (ageText?' · 확인 '+ageText:'');
      name.appendChild(sub);row.append(dot,name);sshEl.appendChild(row);
    }
    if(!ssh.devices.length&&ssh.state==='fresh')
      sshEl.textContent='없음';
    const ov=d.overview||{tasks:[],processes:[]};
    const tasksEl=document.getElementById('tasks');tasksEl.innerHTML='';
    for(const tk of ov.tasks){
      const row=document.createElement('div');row.className='row';
      const dot=document.createElement('span');
      dot.className='dot '+(tk.state==='Running'?'on':'off');
      const name=document.createElement('span');name.className='name';
      name.textContent=tk.name;
      const sub=document.createElement('div');sub.className='sub';
      sub.textContent=tk.state+(tk.last?' · 마지막 '+tk.last:'');
      name.appendChild(sub);row.append(dot,name);tasksEl.appendChild(row);
    }
    if(!ov.tasks.length)tasksEl.textContent='없음';
    const procsEl=document.getElementById('procs');procsEl.innerHTML='';
    for(const pr of ov.processes){
      const row=document.createElement('div');row.className='row';
      const dot=document.createElement('span');dot.className='dot on';
      const name=document.createElement('span');name.className='name';
      name.textContent=pr.name;
      const sub=document.createElement('div');sub.className='sub';
      sub.textContent='PID '+pr.pid+' · '+pr.mem+'MB';
      name.appendChild(sub);row.append(dot,name);procsEl.appendChild(row);
    }
    if(!ov.processes.length)procsEl.textContent='없음';
  }catch(e){
    const note='연결 실패, 다시 시도 중…';
    list.textContent=note;
    document.getElementById('ssh').textContent=note;
    document.getElementById('tasks').textContent=note;
    document.getElementById('procs').textContent=note;
  }finally{clearTimeout(timer);}
}
refresh();setInterval(()=>{if(!document.hidden)refresh();},5000);
</script></body></html>"""


def load_tailscale_allowed_users(config_path):
    """Return lowercased allowed Tailscale login emails (fail-closed if empty)."""
    raw_env = os.environ.get("TAILSCALE_ALLOWED_USERS", "").strip()
    if raw_env:
        return {u.strip().lower() for u in raw_env.split(",") if u.strip()}
    try:
        cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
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
        cfg = json.loads(Path(config_path).read_text(encoding="utf-8"))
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


def make_handler(config_path, token, auth_path):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def send_body(self, code, body, content_type, extra_headers=()):
            raw = body.encode("utf-8") if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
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
            return bool(given) and hmac.compare_digest(given, token)

        def authenticated(self, query):
            if self.token_ok(query):
                return True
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
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            try:
                data = json.loads(raw or b"{}")
                return data if isinstance(data, dict) else {}
            except ValueError:
                return {}

        def do_GET(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            # A valid token URL also remembers this device via cookie.
            extra = [self.cookie_header()] if self.token_ok(query) else []
            if parsed.path == "/":
                return self.send_body(200, PAGE,
                                      "text/html; charset=utf-8", extra)
            if parsed.path == "/api/status":
                try:
                    data = dict(build_status(config_path))
                    data["authenticated"] = self.authenticated(query)
                    return self.send_json(200, data, extra)
                except Exception as exc:  # keep the page usable on error
                    return self.send_json(500, {"error": str(exc)})
            if parsed.path == "/api/update-check":
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                try:
                    return self.send_json(200, core.check_update(HERE, fetch=True), extra)
                except Exception as exc:
                    return self.send_json(500, {"error": str(exc)})
            return self.send_json(404, {"error": "not found"})

        def do_POST(self):
            parsed = urlparse(self.path)
            query = parse_qs(parsed.query)
            if parsed.path == "/api/login":
                body = self.read_json()
                given_token = str(body.get("token") or "")
                ok = bool(given_token) and hmac.compare_digest(given_token,
                                                               token)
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
                self.read_json()
                if not self.authenticated(query):
                    return self.send_json(401, {"error": "unauthorized"})
                res = core.apply_update(HERE)
                if res.get("restart_needed") and os.name == "nt":
                    try:
                        ps = os.path.join(HERE, "tray-status.ps1")
                        if os.path.isfile(ps):
                            cmd = (
                                "Start-Sleep -Seconds 1; "
                                "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like '*tray-status.ps1*' } | "
                                "ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }; "
                                "Start-Sleep -Milliseconds 600; "
                                f"Start-Process conhost.exe -ArgumentList '--headless','powershell','-NoProfile','-ExecutionPolicy','Bypass','-File','{ps}'"
                            )
                            flags = 0x08000000 | 0x00000008 | 0x00000200
                            try:
                                # Break away from tray Job Object so stopping tray does not kill relaunch helper.
                                subprocess.Popen(
                                    ["conhost.exe", "--headless", "powershell", "-NoProfile", "-Command", cmd],
                                    creationflags=flags | 0x01000000,
                                    close_fds=True,
                                )
                            except OSError:
                                # Fallback for an older running tray without JOB_OBJECT_LIMIT_BREAKAWAY_OK.
                                subprocess.Popen(
                                    ["conhost.exe", "--headless", "powershell", "-NoProfile", "-Command", cmd],
                                    creationflags=flags,
                                    close_fds=True,
                                )
                    except Exception as exc:
                        res["restart_error"] = str(exc)[:200]
                return self.send_json(200 if res.get("ok") else 409, res)
            if parsed.path not in ("/api/start", "/api/stop"):
                return self.send_json(404, {"error": "not found"})
            body = self.read_json()
            if not self.authenticated(query):
                return self.send_json(401, {"error": "unauthorized"})
            name = str(body.get("name") or "") or (query.get("name") or [""])[0]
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
                    "log": os.path.join(HERE, "tray-events.log")})
            with _lock:
                _cache["data"] = None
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8777)
    parser.add_argument("--config", default=os.path.join(HERE, "tray-config.json"))
    parser.add_argument("--token-file",
                        default=os.path.join(HERE, "monitor-token.txt"))
    parser.add_argument("--auth-file",
                        default=os.path.join(HERE, "monitor-auth.json"))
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
    server = ThreadingHTTPServer(("0.0.0.0", args.port),
                                 make_handler(args.config, token, args.auth_file))
    server.daemon_threads = True
    silent_log.log("info", f"listening on http://0.0.0.0:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
