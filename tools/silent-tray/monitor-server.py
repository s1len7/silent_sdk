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
import silent_log  # noqa: E402

silent_log.configure(module="silent-tray", file="")

HERE = os.path.dirname(os.path.abspath(__file__))
PROTECTED_TASKS = {"Silent Tray"}
CACHE_SECONDS = 1.0
COOKIE_NAME = "tray_monitor_auth"
COOKIE_DAYS = 180
PBKDF2_ROUNDS = 200_000
TASK_CACHE_SECONDS = 5.0
_cache = {"at": 0.0, "data": None}
_tasks = {"at": 0.0, "data": {}, "refreshing": False}
_lock = threading.Lock()


def ps_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def run_ps(script, timeout=20):
    # CREATE_NO_WINDOW: this server runs under pythonw in the interactive
    # session, so a plain powershell child would pop a console window.
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-Command", script],
        capture_output=True, text=True, timeout=timeout,
        creationflags=0x08000000)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[:400])
    return result.stdout.strip()


def load_config(path):
    with open(path, encoding="utf-8-sig") as fh:
        cfg = json.load(fh)
    services = []
    for svc in cfg.get("services", []):
        services.append({
            "name": str(svc.get("name", "")),
            "process": str(svc.get("process", "")),
            "match": str(svc.get("match", "")),
            "port": int(svc.get("port") or 0),
            "task": str(svc.get("task", "")),
        })
    return services


def expand_proc_names(names):
    expanded = set()
    for n in names:
        low = n.lower()
        if low in ("python", "pythonw"):
            expanded.add("python.exe")
            expanded.add("pythonw.exe")
        elif low:
            expanded.add(low + ".exe")
    return expanded


def list_processes(names):
    """Process list with command lines via Win32 API (ctypes, no subprocess).

    Returns [{pid, name, cmd}] for the given exe base names (no .exe).
    Raises OSError on failure so the caller can fall back to PowerShell.
    """
    wanted = expand_proc_names(names)

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD),
                    ("th32ProcessID", wt.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
                    ("th32ParentProcessID", wt.DWORD),
                    ("pcPriClassBase", wt.LONG), ("dwFlags", wt.DWORD),
                    ("szExeFile", wt.WCHAR * 260)]

    kernel32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll
    snap = kernel32.CreateToolhelp32Snapshot(0x00000002, 0)  # TH32CS_SNAPPROCESS
    if snap == -1:
        raise OSError("CreateToolhelp32Snapshot failed")
    found = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = kernel32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            name = entry.szExeFile
            if name.lower() in wanted:
                cmd = ""
                handle = kernel32.OpenProcess(0x1000, False,  # QUERY_LIMITED
                                              entry.th32ProcessID)
                if handle:
                    try:
                        size = 8192
                        for _ in range(3):
                            buf = ctypes.create_string_buffer(size)
                            ret = wt.ULONG(0)
                            # 60 = ProcessCommandLineInformation
                            status = ntdll.NtQueryInformationProcess(
                                handle, 60, buf, size, ctypes.byref(ret))
                            if status == 0:
                                length = ctypes.cast(
                                    buf, ctypes.POINTER(wt.USHORT)).contents.value
                                # UNICODE_STRING: USHORT, USHORT, padding, PWSTR
                                ptr = ctypes.c_void_p.from_address(
                                    ctypes.addressof(buf) +
                                    (8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 4)).value
                                if ptr and length:
                                    cmd = ctypes.string_at(ptr, length).decode(
                                        "utf-16-le", "replace")
                                break
                            if ret.value > size:
                                size = ret.value
                                continue
                            break
                    finally:
                        kernel32.CloseHandle(handle)
                found.append({"pid": entry.th32ProcessID, "name": name,
                              "cmd": cmd})
            ok = kernel32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snap)
    return found


def refresh_task_states(task_names):
    tasks_ps = ",".join(ps_quote(t) for t in task_names)
    # One Get-ScheduledTask listing filtered in memory: ~0.8s measured,
    # versus ~7s for one -TaskName call per task.
    script = (
        "$names=@(%s);$tasks=@{};"
        "foreach($t in $names){$tasks[$t]='Missing'};"
        "Get-ScheduledTask | Where-Object { $names -contains $_.TaskName } |"
        "ForEach-Object { $tasks[$_.TaskName]=[string]$_.State };"
        "$tasks|ConvertTo-Json -Compress") % tasks_ps
    return json.loads(run_ps(script) or "{}")


def task_states(services):
    names = sorted({s["task"] for s in services if s["task"]})
    if not names:
        return {}
    now = time.monotonic()
    with _lock:
        stale = now - _tasks["at"] > TASK_CACHE_SECONDS
        if stale and not _tasks["refreshing"]:
            _tasks["refreshing"] = True
            spawn = True
        else:
            spawn = False
        data = dict(_tasks["data"])
    if spawn:
        def work():
            try:
                fresh = refresh_task_states(names)
                with _lock:
                    _tasks["data"] = fresh
                    _tasks["at"] = time.monotonic()
            except Exception:
                with _lock:
                    _tasks["at"] = time.monotonic()
            finally:
                with _lock:
                    _tasks["refreshing"] = False
        threading.Thread(target=work, daemon=True).start()
    return data


def query_system(services):
    """One PowerShell call: processes for the watched names + task states."""
    proc_names = sorted({n[:-4] for n in expand_proc_names(s["process"] for s in services if s["process"])})
    task_names = sorted({s["task"] for s in services if s["task"]})
    filt = " OR ".join("Name=%s" % ps_quote(n + ".exe") for n in proc_names)
    tasks_ps = ",".join(ps_quote(t) for t in task_names)
    script = (
        "$procs=@(Get-CimInstance Win32_Process -Filter %s "
        "-ErrorAction SilentlyContinue | ForEach-Object { "
        "@{pid=$_.ProcessId;name=$_.Name;cmd=[string]$_.CommandLine} });"
        "$tasks=@{};foreach($t in @(%s)){"
        "$task=Get-ScheduledTask -TaskName $t -ErrorAction SilentlyContinue;"
        "$tasks[$t]=if($task){[string]$task.State}else{'Missing'}};"
        "@{processes=$procs;tasks=$tasks}|ConvertTo-Json -Depth 4 -Compress"
    ) % (ps_quote(filt), tasks_ps)
    data = json.loads(run_ps(script) or "{}")
    procs = data.get("processes") or []
    if isinstance(procs, dict):
        procs = [procs]
    return procs, data.get("tasks") or {}


def port_ok(port):
    if port <= 0:
        return True
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.3):
            return True
    except OSError:
        return False


def find_matches(svc, procs):
    needle = svc["match"].lower()
    allowed_exes = expand_proc_names([svc["process"]]) if svc["process"] else set()
    found = []
    for proc in procs:
        if allowed_exes and proc.get("name", "").lower() not in allowed_exes:
            continue
        cmd = (proc.get("cmd") or "").lower()
        if not cmd or "monitor-server.py" in cmd or "tray-status.ps1" in cmd:
            continue
        if needle in cmd:
            found.append(proc)
    return found


def read_ssh_status(config_path):
    # vm-ssh-heartbeat.py on the Muse VM SSHes to each device every
    # minute and writes ssh-status.json here. If the VM -> desktop path
    # breaks, the file stops updating, so a stale file is itself the
    # disconnected signal (state "stale"); no file yet is "none".
    stale_seconds = 180
    status_file = "ssh-status.json"
    try:
        with open(config_path, encoding="utf-8-sig") as fh:
            cfg = json.load(fh).get("sshStatus") or {}
        stale_seconds = int(cfg.get("staleSeconds") or stale_seconds)
        status_file = str(cfg.get("file") or status_file)
    except Exception:
        pass
    path = status_file if os.path.isabs(status_file) else os.path.join(
        HERE, status_file)
    try:
        with open(path, encoding="utf-8-sig") as fh:
            raw = json.load(fh)
        updated_at = int(raw["updatedAt"])
        devices = [{
            "name": str(d.get("name", "")),
            "ok": bool(d.get("ok")),
            "ms": int(d.get("ms") or 0),
            "error": str(d.get("error", "")),
        } for d in raw.get("devices", [])]
    except Exception:
        return {"state": "none", "updatedAt": 0, "ageSeconds": None,
                "staleSeconds": stale_seconds, "devices": []}
    age = max(0, int(time.time()) - updated_at)
    return {"state": "stale" if age > stale_seconds else "fresh",
            "updatedAt": updated_at, "ageSeconds": age,
            "staleSeconds": stale_seconds, "devices": devices}


def build_status(config_path, force=False):
    now = time.monotonic()
    with _lock:
        if not force and _cache["data"] and now - _cache["at"] < CACHE_SECONDS:
            return _cache["data"]
    services = load_config(config_path)
    try:
        procs = list_processes([s["process"] for s in services if s["process"]])
        tasks = task_states(services)
    except Exception:
        procs, tasks = query_system(services)
    out = []
    for svc in services:
        matches = find_matches(svc, procs)
        # Port-first liveness: another session/privilege process may hide CommandLine.
        has_port = svc["port"] > 0
        port_ready = port_ok(svc["port"]) if has_port else True
        # CommandLine can be unreadable for processes at another integrity
        # level (interactive session vs elevated daemon): 11 of 34 procs
        # returned empty cmd there, so slack@agent-bridge looked dead
        # while running. A Running daemon task proves liveness too.
        task_running = tasks.get(svc["task"]) == "Running"
        alive = ((port_ready or bool(matches) or task_running)
                 if has_port else (bool(matches) or task_running))
        out.append({
            "name": svc["name"],
            "alive": alive,
            "port": svc["port"],
            "portOk": port_ready if alive else False,
            "task": svc["task"],
            "taskState": tasks.get(svc["task"], "") if svc["task"] else "",
            "expectedOff": (not alive and tasks.get(svc["task"]) == "Disabled"),
            "pids": [m["pid"] for m in matches],
        })
    data = {"services": out, "overview": overview(),
            "ssh": read_ssh_status(config_path), "at": int(time.time())}
    with _lock:
        _cache["at"] = now
        _cache["data"] = data
    return data


_overview = {"at": 0.0, "data": {"tasks": [], "processes": []}, "refreshing": False}


def refresh_overview():
    # Root-path scheduled tasks plus agent-related processes, one PS call.
    # Hide one-shot leftovers generally: Ready, no next run, and no trigger
    # other than a one-time time trigger. Keep-list covers manual-use tasks.
    script = (
        "$keep=@('bw-session-unlock','control-chat-ui worker','pickle-chat worker');"
        "$tasks=@(Get-ScheduledTask | Where-Object { $_.TaskPath -eq '\\' } |"
        "ForEach-Object { $info=$_ | Get-ScheduledTaskInfo -ErrorAction SilentlyContinue;"
        "$trig=@($_.Triggers | ForEach-Object { $_.CimClass.CimClassName });"
        "$oneShot=($trig.Count -eq 0 -or @($trig | Where-Object { $_ -ne 'MSFT_TaskTimeTrigger' }).Count -eq 0);"
        "$keepTask=($keep -contains $_.TaskName) -or $_.TaskName -like 'silent-*' -or $_.TaskName -like 'OpenUltron*';"
        "$hide=([string]$_.State -eq 'Ready' -and -not ($info -and $info.NextRunTime) -and $oneShot -and -not $keepTask);"
        "if(-not $hide){ @{name=$_.TaskName;state=[string]$_.State;"
        "last=if($info -and $info.LastRunTime){$info.LastRunTime.ToString('MM-dd HH:mm')}else{''}} } });"
        "$kw='silent_sdk|agent-bridge|junie|cline|aside|hermes|freebuff|kilo|opencode|devin|dosbox';"
        "$procs=@(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue |"
        "Where-Object { $_.CommandLine -match $kw } |"
        "ForEach-Object { @{name=$_.Name;pid=$_.ProcessId;"
        "mem=[math]::Round($_.WorkingSetSize/1MB)} });"
        "@{tasks=$tasks;processes=$procs}|ConvertTo-Json -Depth 4 -Compress")
    data = json.loads(run_ps(script, timeout=30) or "{}")
    for key in ("tasks", "processes"):
        if isinstance(data.get(key), dict):
            data[key] = [data[key]]
        data[key] = data.get(key) or []
    data["tasks"].sort(key=lambda t: (t["state"] != "Running", t["name"]))
    data["processes"].sort(key=lambda x: -x["mem"])
    return data


def overview():
    now = time.monotonic()
    with _lock:
        stale = now - _overview["at"] > 10
        spawn = stale and not _overview["refreshing"]
        if spawn:
            _overview["refreshing"] = True
        data = _overview["data"]
    if spawn:
        def work():
            try:
                fresh = refresh_overview()
                with _lock:
                    _overview["data"] = fresh
                    _overview["at"] = time.monotonic()
            except Exception:
                with _lock:
                    _overview["at"] = time.monotonic()
            finally:
                with _lock:
                    _overview["refreshing"] = False
        threading.Thread(target=work, daemon=True).start()
    return data


def find_service(config_path, name):
    for svc in load_config(config_path):
        if svc["name"] == name:
            return svc
    return None


def start_service(svc):
    if not svc["task"]:
        raise RuntimeError("no scheduled task for this service")
    if svc["task"] in PROTECTED_TASKS:
        raise RuntimeError("protected task")
    # A disabled task cannot be started at all. Enable only for the start,
    # then disable again so the logon autostart setting stays as the user
    # left it; the started instance keeps running.
    # Start-ScheduledTask on an already-running task is a silent no-op
    # (LastTaskResult 0x800710E0), which looked like "run does nothing".
    # Report that state instead so the page can say so.
    out = run_ps(
        "$t=Get-ScheduledTask -TaskName %s -ErrorAction Stop;"
        "if([string]$t.State -eq 'Running'){'already-running';return};"
        "$wasDisabled=-not $t.Settings.Enabled;"
        "if($wasDisabled){Enable-ScheduledTask -TaskName %s|Out-Null};"
        "try{Start-ScheduledTask -TaskName %s -ErrorAction Stop;'started'}"
        "finally{if($wasDisabled){Disable-ScheduledTask -TaskName %s|Out-Null}}"
        % ((ps_quote(svc["task"]),) * 4))
    return out.strip()


def stop_service(config_path, svc):
    if svc["task"] in PROTECTED_TASKS:
        raise RuntimeError("protected task")
    services = load_config(config_path)
    try:
        procs = list_processes([s["process"] for s in services if s["process"]])
    except Exception:
        procs, _ = query_system(services)
    pids = [m["pid"] for m in find_matches(svc, procs)
            if m["pid"] != os.getpid()]
    parts = []
    if svc["task"]:
        parts.append("Stop-ScheduledTask -TaskName %s "
                     "-ErrorAction SilentlyContinue" % ps_quote(svc["task"]))
    for pid in pids:
        parts.append("Stop-Process -Id %d -Force -ErrorAction SilentlyContinue"
                     % int(pid))
    if parts:
        run_ps(";".join(parts))
    return pids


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
