# Core service/process/SSH management logic for tools/silent-tray.
# silent-log-exception: CLI 출력·오류 표시는 print 사용
# Python standard library only. Shared by CLI/TUI (cli.py), web add-on
# (monitor-server.py), and future silent-manager add-ons.
import sys
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

if os.name == "nt":
    import ctypes
    import ctypes.wintypes as wt
else:
    ctypes = None
    wt = None

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(HERE, "tray-config.json")
TRAY_STATUS_PS1 = os.path.join(HERE, "platform-windows", "tray-status.ps1")


def load_meta(config_path=None):
    """Read display/task names from the single source of truth (tray-config.json)."""
    path = config_path or DEFAULT_CONFIG_PATH
    app_name = ""
    task_name = ""
    try:
        with open(path, encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
        app_name = str(cfg.get("appName") or "").strip()
        task_name = str(cfg.get("taskName") or "").strip()
    except Exception as exc:  # 설정 파싱 실패 시 기본값 사용, 단 로그는 남김
        print(f"[core] config load failed: {exc}", file=sys.stderr)
    return {"appName": app_name or "silent-manager", "taskName": task_name}


_DEFAULT_META = load_meta(DEFAULT_CONFIG_PATH)
APP_NAME = _DEFAULT_META["appName"]
TASK_NAME = _DEFAULT_META["taskName"]
PROTECTED_TASKS = {TASK_NAME} if TASK_NAME else set()
CACHE_SECONDS = 1.0
TASK_CACHE_SECONDS = 5.0

_cache = {"at": 0.0, "data": None}
_tasks = {"at": 0.0, "data": {}, "refreshing": False}
_overview = {"at": 0.0, "data": {"tasks": [], "processes": []}, "refreshing": False}
_version_cache = {}
_lock = threading.Lock()


def _read_git_version(directory, ref=None):
    info = {"version": "unknown", "commit": "", "label": "unknown"}
    try:
        env = dict(os.environ)
        env["TZ"] = "Asia/Seoul"
        cmd = ["git", "log", "-1"]
        if ref:
            cmd.append(ref)
        cmd.extend(["--format=%cd %h", "--date=format-local:%Y.%m.%d.%H%M", "--", "."])
        kwargs = {
            "capture_output": True,
            "text": True,
            "timeout": 5,
            "env": env,
            "cwd": directory,
        }
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000
        res = subprocess.run(cmd, **kwargs)
        if res.returncode == 0:
            parts = res.stdout.strip().split()
            if len(parts) == 2:
                calver, sha = parts
                info = {
                    "version": calver,
                    "commit": sha,
                    "label": f"v{calver} ({sha})",
                }
    except Exception as exc:  # 버전 정보는 부가 정보, 실패 시 로그만 남김
        print(f"[core] version info failed: {exc}", file=sys.stderr)
    return info


def get_version(target_dir=None, fresh=False):
    """Return CalVer + short hash from git history for target_dir (matches version-tag.yml)."""
    directory = os.path.abspath(target_dir or HERE)
    if not fresh:
        with _lock:
            if directory in _version_cache:
                return _version_cache[directory]
    info = _read_git_version(directory)
    if not fresh:
        with _lock:
            _version_cache[directory] = info
    return info


def check_update(target_dir=None, fetch=False, running_commit=None):
    """Compare running commit against local HEAD and origin/main for target_dir."""
    directory = os.path.abspath(target_dir or HERE)
    fetch_error = ""
    if fetch:
        try:
            kwargs = {
                "capture_output": True,
                "text": True,
                "timeout": 15,
                "cwd": directory,
            }
            if os.name == "nt":
                kwargs["creationflags"] = 0x08000000
            res = subprocess.run(["git", "fetch", "origin", "main"], **kwargs)
            if res.returncode != 0:
                fetch_error = (res.stderr or res.stdout).strip()[:200]
        except Exception as err:
            fetch_error = str(err)[:200]

    running = get_version(directory, fresh=False)
    active_commit = running_commit if running_commit is not None else running["commit"]
    local = _read_git_version(directory)
    remote = _read_git_version(directory, ref="origin/main")
    local_differs = bool(active_commit and local["commit"] and local["commit"] != active_commit)
    remote_differs = bool(active_commit and remote["commit"] and remote["commit"] != active_commit)
    return {
        "running": {"version": running["version"], "commit": active_commit, "label": running["label"]},
        "local": local,
        "remote": remote,
        "local_differs": local_differs,
        "remote_differs": remote_differs,
        "update_available": local_differs or remote_differs,
        "fetch_error": fetch_error,
    }


def apply_update(target_dir=None, dry_run=False):
    """Safely fast-forward pull origin/main for target_dir if working tree is clean."""
    directory = os.path.abspath(target_dir or HERE)
    before = _read_git_version(directory)
    kwargs = {
        "capture_output": True,
        "text": True,
        "timeout": 20,
        "cwd": directory,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000
    try:
        st = subprocess.run(["git", "status", "--porcelain", "--", "."], **kwargs)
        if st.returncode != 0:
            return {
                "ok": False,
                "updated": False,
                "restart_needed": False,
                "before": before,
                "after": before,
                "message": (st.stderr or st.stdout).strip()[:200] or "git status failed",
            }
        has_local_changes = bool(st.stdout.strip())
        if dry_run:
            return {
                "ok": True,
                "updated": False,
                "restart_needed": False,
                "before": before,
                "after": before,
                "message": "dry-run: dirty working tree (would stash -> pull -> pop)" if has_local_changes else "dry-run: clean working tree",
            }
        stashed = False
        if has_local_changes:
            sp = subprocess.run(
                ["git", "stash", "push", "--include-untracked", "-m", "silent-tray-auto-update"],
                **kwargs,
            )
            if sp.returncode != 0:
                return {
                    "ok": False,
                    "updated": False,
                    "restart_needed": False,
                    "before": before,
                    "after": before,
                    "message": (sp.stderr or sp.stdout).strip()[:200] or "git stash failed",
                }
            stashed = True
        pull = subprocess.run(["git", "pull", "--ff-only", "origin", "main"], **kwargs)
        if pull.returncode != 0:
            if stashed:
                subprocess.run(["git", "stash", "pop"], **kwargs)
            return {
                "ok": False,
                "updated": False,
                "restart_needed": False,
                "before": before,
                "after": before,
                "message": (pull.stderr or pull.stdout).strip()[:200] or "git pull failed",
            }
        if stashed:
            pop = subprocess.run(["git", "stash", "pop"], **kwargs)
            if pop.returncode != 0:
                return {
                    "ok": False,
                    "updated": True,
                    "restart_needed": False,
                    "before": before,
                    "after": get_version(directory, fresh=True),
                    "message": "업데이트 후 로컬 변경 충돌이 발생했습니다. git stash에 안전하게 보관되어 있습니다.",
                }
        after = get_version(directory, fresh=True)
        updated = bool(before["commit"] and after["commit"] and before["commit"] != after["commit"])
        suffix = " (로컬 변경 자동 복원)" if stashed else ""
        return {
            "ok": True,
            "updated": updated,
            "restart_needed": updated,
            "before": before,
            "after": after,
            "message": (f"업데이트 완료{suffix} ({before['label']} → {after['label']})" if updated else f"이미 최신 버전{suffix} ({after['label']})"),
        }
    except Exception as err:
        return {
            "ok": False,
            "updated": False,
            "restart_needed": False,
            "before": before,
            "after": before,
            "message": str(err)[:200],
        }


def get_pair_urls(port=8777, token=None, tailscale_ip=None, lan_ip=None):
    """Return Tailscale/LAN pairing URLs for opening the mobile web UI from a phone."""
    import socket
    from urllib.parse import quote

    urls = []
    seen = set()
    suffix = f"/?t={quote(token, safe='')}" if token else "/"

    ts_ip = tailscale_ip
    if ts_ip is None:
        exe = shutil.which("tailscale") if "shutil" in globals() else None
        if exe is None:
            import shutil as _sh
            exe = _sh.which("tailscale")
        if exe:
            try:
                kwargs = {"capture_output": True, "text": True, "timeout": 3}
                if os.name == "nt":
                    kwargs["creationflags"] = 0x08000000
                res = subprocess.run([exe, "ip", "-4"], **kwargs)
                if res.returncode == 0:
                    first = (res.stdout or "").strip().splitlines()
                    if first:
                        ts_ip = first[0].strip()
            except Exception:
                ts_ip = None

    if ts_ip and ts_ip not in seen:
        seen.add(ts_ip)
        urls.append({"kind": "tailscale", "ip": ts_ip, "url": f"http://{ts_ip}:{int(port)}{suffix}"})

    l_ip = lan_ip
    if l_ip is None:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect(("10.255.255.255", 1))
            l_ip = sock.getsockname()[0]
        except Exception:
            l_ip = None
        finally:
            sock.close()

    if l_ip and l_ip not in seen and not l_ip.startswith("127."):
        seen.add(l_ip)
        urls.append({"kind": "lan", "ip": l_ip, "url": f"http://{l_ip}:{int(port)}{suffix}"})

    return urls


def ps_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def run_ps(script, timeout=20):
    # CREATE_NO_WINDOW: this core can run under pythonw in the interactive
    # session, so a plain powershell child would pop a console window.
    if os.name != "nt":
        raise OSError("PowerShell execution is only available on Windows")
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
            "launch": svc.get("launch") or None,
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
    Raises OSError on failure or non-Windows so callers can fall back.
    """
    if os.name != "nt" or ctypes is None or wt is None:
        raise OSError("Win32 process listing is only available on Windows")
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


def read_ssh_status(config_path, base_dir=None):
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
    except Exception as exc:  # sshStatus 설정 실패 시 기본값 사용, 단 로그는 남김
        print(f"[core] sshStatus config failed: {exc}", file=sys.stderr)
    root = base_dir if base_dir is not None else HERE
    path = status_file if os.path.isabs(status_file) else os.path.join(
        root, status_file)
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


def refresh_overview():
    script = (
        "$keep=@('bw-session-unlock','control-chat-ui worker','pickle-chat worker','OpenUltron Server');"
        "$tasks=@(Get-ScheduledTask | Where-Object { $_.TaskPath -eq '\\' } |"
        "ForEach-Object { $info=$_ | Get-ScheduledTaskInfo -ErrorAction SilentlyContinue;"
        "$trig=@($_.Triggers | ForEach-Object { $_.CimClass.CimClassName });"
        "$oneShot=($trig.Count -eq 0 -or @($trig | Where-Object { $_ -ne 'MSFT_TaskTimeTrigger' }).Count -eq 0);"
        "$keepTask=($keep -contains $_.TaskName);"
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
                    # 조회가 일시 실패해 빈 목록이 오면 이전 목록을 유지한다 (깜빡임 방지)
                    old = _overview["data"]
                    if old.get("tasks") and not fresh.get("tasks"):
                        fresh["tasks"] = old["tasks"]
                    if old.get("processes") and not fresh.get("processes"):
                        fresh["processes"] = old["processes"]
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


def build_status(config_path, force=False, base_dir=None, include_overview=True):
    now = time.monotonic()
    with _lock:
        if not force and _cache["data"] and now - _cache["at"] < CACHE_SECONDS:
            return _cache["data"]
    services = load_config(config_path)
    try:
        procs = list_processes([s["process"] for s in services if s["process"]])
        if os.name == "nt" and any(not p.get("cmd") for p in procs):
            # 세션 0에서는 사용자 프로세스 명령줄을 못 읽어 CIM으로 보완한다
            cim, _ = query_system(services)
            by_pid = {p["pid"]: p for p in cim}
            for p in procs:
                if not p.get("cmd") and p["pid"] in by_pid:
                    p["cmd"] = by_pid[p["pid"]].get("cmd", "")
        tasks = task_states(services)
    except Exception:
        if os.name == "nt":
            procs, tasks = query_system(services)
        else:
            procs, tasks = [], {}
    out = []
    for svc in services:
        matches = find_matches(svc, procs)
        has_port = svc["port"] > 0
        port_ready = port_ok(svc["port"]) if has_port else True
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
    data = {
        "appName": load_meta(config_path)["appName"],
        "version": get_version(base_dir or HERE),
        "services": out,
        "overview": overview(),  # 캐시된 값이라 include_overview와 무관하게 채운다 (빈 목록 캐시 덮어쓰기 방지)
        "ssh": read_ssh_status(config_path, base_dir=base_dir),
        "at": int(time.time()),
    }
    with _lock:
        _cache["at"] = now
        _cache["data"] = data
    return data


def find_service(config_path, name):
    for svc in load_config(config_path):
        if svc["name"] == name:
            return svc
    return None


def _runtime_tmp_dir():
    # 실행 중 상태 파일은 저장소 tmp/에만 둔다 (git 추적 대상 아님)
    return Path(__file__).resolve().parents[2] / "tmp"


def _stopped_flag(svc):
    import re
    name = re.sub(r"[^A-Za-z0-9_-]", "_", svc["name"])
    return _runtime_tmp_dir() / ("stopped-%s.flag" % name)


def start_service(svc):
    # 감독 모듈: 정지 표시를 지우면 트레이가 다음 폴링에 다시 띄운다.
    if svc.get("launch"):
        flag = _stopped_flag(svc)
        if flag.exists():
            flag.unlink()
        return "started"
    if not svc["task"]:
        raise RuntimeError("no scheduled task for this service")
    if svc["task"] in PROTECTED_TASKS:
        raise RuntimeError("protected task")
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
    if svc.get("launch"):
        flag = _stopped_flag(svc)
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("stopped", encoding="utf-8")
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


VOICE_STATES = ("IDLE", "LISTENING", "PROCESSING")


def voice_state_path(base_dir=None):
    """Return the shared voice-state file path (repo tmp/voice-state.txt)."""
    base = base_dir or HERE
    return os.path.normpath(os.path.join(base, "..", "..", "tmp", "voice-state.txt"))


def write_voice_state(state, base_dir=None):
    """Persist the current voice state (IDLE/LISTENING/PROCESSING) to the shared file."""
    state = str(state or "").strip().upper()
    if state not in VOICE_STATES:
        raise ValueError(f"unsupported voice state: {state!r} (expected one of {VOICE_STATES})")
    path = voice_state_path(base_dir)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(state)
        fh.flush()
    return path


def read_voice_state(base_dir=None, max_age=30.0):
    """Return the shared voice state, or IDLE when missing, stale or unknown."""
    path = voice_state_path(base_dir)
    try:
        if max_age is not None and time.time() - os.path.getmtime(path) > max_age:
            return "IDLE"
        with open(path, encoding="utf-8") as fh:
            state = fh.read().strip().upper()
    except OSError:
        return "IDLE"
    return state if state in VOICE_STATES else "IDLE"


# --- 음성 진단 공유 파일 ---------------------------------------------------
# 웨이크워드가 tmp/voice-diagnostics.json에 마지막 점수·감지·마이크 생존을 쓰고,
# Nexus가 읽어 진단 한 줄로 보여 준다. 안 될 때 이유를 구분하기 위한 것이다.
VOICE_DIAGNOSTICS_FILENAME = "voice-diagnostics.json"


def voice_diagnostics_path(base_dir=None):
    base = base_dir or HERE
    return Path(os.path.normpath(os.path.join(base, "..", "..", "tmp", VOICE_DIAGNOSTICS_FILENAME)))


def write_voice_diagnostics(data, base_dir=None):
    path = voice_diagnostics_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return path


def read_voice_diagnostics(base_dir=None):
    try:
        return json.loads(voice_diagnostics_path(base_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# --- 음성 캡션 공유 계약 (윈도우 하단 오버레이 + TUI 내부 캡션) -----------------
# wakeword가 tmp/voice-caption.json에 한 줄 캡션(문구·점 색·만료 시각)을 원자적으로
# 쓰고, 윈도우 오버레이(caption.ps1)와 TUI(tui.render_nexus_frame)가 같은 파일을 읽는다.
# 문구·정규화·최대 길이·단계별 표시 시간은 이 절 한 곳에만 둔다.
VOICE_CAPTION_FILENAME = "voice-caption.json"
CAPTION_MAX_CHARS = 64
CAPTION_ELLIPSIS = "…"
CAPTION_TONE_NORMAL = "normal"
CAPTION_TONE_RECORDING = "recording"
CAPTION_DEFAULT_TTL = 3.0
CAPTION_SPEECH_SECONDS_PER_CHAR = 0.18
CAPTION_SPEECH_MIN_SECONDS = 3.0
CAPTION_SPEECH_MAX_SECONDS = 180.0

CAPTION_STAGES = {
    "listening": "듣는 중",
    "recording": "녹음 중",
    "speech_ended": "발화 종료",
    "recognizing": "인식 중",
    "recognized": "인식",
    "asking": "답변 대기 중",
    "speaking": "답변 재생 중",
    "no_speech": "음성이 감지되지 않았습니다",
    "uncertain": "인식된 말이 없습니다",
    "no_reply": "답변 없음",
    "unavailable": "대화할 수 없습니다",
    "error": "처리 오류",
    "mcp_connected": "MCP 연결됨",
    "mcp_running": "MCP 실행 중",
    "mcp_disconnected": "MCP 연결 해제",
}

# 단계별 기본 표시 시간(초). 호출이 seconds를 주면 그 값을 쓴다.
CAPTION_TTL = {
    "listening": 3.0,
    "recording": 12.0,
    "speech_ended": 3.0,
    "recognizing": 10.0,
    "recognized": 5.0,
    "asking": 120.0,
    "speaking": 30.0,
    "no_speech": 4.0,
    "uncertain": 4.0,
    "no_reply": 4.0,
    "unavailable": 6.0,
    "error": 6.0,
    "mcp_connected": 15.0,
    "mcp_running": 30.0,
    "mcp_disconnected": 5.0,
}

# 이 단계들은 본문(text, 보통 인식된 말·실행 중인 도구 이름)을 캡션 뒤에 함께 보여 준다.
CAPTION_DETAIL_STAGES = ("recognized", "asking", "speaking", "mcp_running")
# 음성 대화가 진행 중일 때는 다른 출처(MCP 등)의 캡션이 이 단계들을 덮어쓰지 않는다.
CAPTION_VOICE_PRIORITY_STAGES = ("recording", "speaking")
_CAPTION_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f]+")


def voice_caption_path(base_dir=None):
    """Return the shared caption state path (repo tmp/voice-caption.json)."""
    base = base_dir or HERE
    return Path(os.path.normpath(os.path.join(base, "..", "..", "tmp", VOICE_CAPTION_FILENAME)))


def normalize_caption_text(value):
    """캡션 한 줄 규칙: 줄바꿈·제어문자를 공백으로 접고 앞뒤 공백을 지운다."""
    text = _CAPTION_CONTROL_RE.sub(" ", str(value or ""))
    return " ".join(text.split())


def clip_caption_text(text, max_chars=CAPTION_MAX_CHARS):
    """캡션 최대 길이로 줄이고 잘린 경우 말줄임표를 붙인다."""
    text = normalize_caption_text(text)
    if max_chars <= 0:
        return ""
    if len(text) <= max_chars:
        return text
    if max_chars <= len(CAPTION_ELLIPSIS):
        return text[:max_chars]
    return text[:max_chars - len(CAPTION_ELLIPSIS)].rstrip() + CAPTION_ELLIPSIS


def caption_tone(stage):
    """오버레이 점 색 구분: 녹음 중만 recording(빨강), 나머지는 normal(초록)."""
    return CAPTION_TONE_RECORDING if str(stage or "").strip() == "recording" else CAPTION_TONE_NORMAL


def caption_ttl(stage, seconds=None):
    """표시 시간(초). 잘못된 값이면 단계별 기본값을 쓴다."""
    if seconds is not None:
        try:
            value = float(seconds)
        except (TypeError, ValueError):
            value = 0.0
        if math.isfinite(value) and value > 0:
            return value
    return CAPTION_TTL.get(str(stage or "").strip(), CAPTION_DEFAULT_TTL)


def caption_speech_seconds(text):
    """TTS 재생 예상 시간(초). 너무 짧거나 길지 않게 자른다."""
    length = len(normalize_caption_text(text))
    estimate = CAPTION_SPEECH_MIN_SECONDS + length * CAPTION_SPEECH_SECONDS_PER_CHAR
    return max(CAPTION_SPEECH_MIN_SECONDS, min(CAPTION_SPEECH_MAX_SECONDS, estimate))


def format_caption(stage, speaker="", text=""):
    """단계·발화자·본문을 윈도우 오버레이와 TUI가 함께 쓰는 한 줄 문구로 만든다."""
    stage = str(stage or "").strip()
    base = CAPTION_STAGES.get(stage)
    if base is None:
        return ""
    detail = normalize_caption_text(text)
    if stage == "recognized" and detail:
        body = f"{base}: {detail}"
    elif stage in CAPTION_DETAIL_STAGES and detail:
        body = f"{base} · {detail}"
    else:
        body = base
    who = normalize_caption_text(speaker)
    line = f"{who} {body}" if who else body
    return clip_caption_text(line)


def write_voice_caption(stage, speaker="", text="", seconds=None, now=None, base_dir=None):
    """캡션 상태를 tmp/voice-caption.json에 원자적으로 쓴다. 모르는 단계면 캡션을 지운다."""
    stage = str(stage or "").strip()
    label = format_caption(stage, speaker, text)
    if not label:
        clear_voice_caption(base_dir)
        return None
    now = time.time() if now is None else float(now)
    ttl = caption_ttl(stage, seconds)
    record = {
        "stage": stage,
        "speaker": normalize_caption_text(speaker),
        "text": normalize_caption_text(text),
        "label": label,
        "tone": caption_tone(stage),
        "ttl": ttl,
        "updated_at": now,
        "expires_at": now + ttl,
    }
    path = voice_caption_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return record


def read_voice_caption(now=None, base_dir=None):
    """만료되지 않은 공유 캡션 기록을 돌려준다. 없거나 모양이 틀리면 None."""
    try:
        record = json.loads(voice_caption_path(base_dir).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict):
        return None
    label = record.get("label")
    if not isinstance(label, str) or not label.strip():
        return None
    now = time.time() if now is None else float(now)
    try:
        expires_at = float(record.get("expires_at") or 0)
    except (TypeError, ValueError):
        return None
    if expires_at <= now:
        return None
    record = dict(record)
    record["label"] = label.strip()
    return record


def clear_voice_caption(base_dir=None):
    """공유 캡션을 지운다. 이미 없으면 아무 일도 하지 않는다."""
    try:
        voice_caption_path(base_dir).unlink()
    except FileNotFoundError:
        pass


def voice_caption(now=None, base_dir=None):
    """TUI 캡션 한 줄. 공유 캡션 기록이 살아 있을 때만 보여 준다."""
    record = read_voice_caption(now=now, base_dir=base_dir)
    return record["label"] if record else ""


def caption_voice_active(now=None, base_dir=None):
    """지금 만료 전인 음성 우선 단계(recording·speaking) 캡션이 떠 있는지."""
    record = read_voice_caption(now=now, base_dir=base_dir)
    return bool(record and record.get("stage") in CAPTION_VOICE_PRIORITY_STAGES)


def voice_diagnostics_line(now=None, base_dir=None):
    """진단 한 줄. 기록이 없으면 그 사실을 그대로 말한다."""
    d = read_voice_diagnostics(base_dir)
    if not d:
        return "voice diag: no record (wakeword not running?)"
    now = time.time() if now is None else now
    age = max(0, int(now - float(d.get("updated_at") or now)))
    mic = "mic ok" if age <= 10 else f"mic stale {age}s"
    last = d.get("last_detected_at")
    last_txt = time.strftime("%H:%M:%S", time.localtime(last)) if last else "never"
    stage = d.get("stage") or "-"
    text = (d.get("text") or "").strip()
    if text:
        return f"voice diag: stage={stage} text={text}"
    return (f"voice diag: stage={stage} {mic} score={d.get('last_score')} thr={d.get('threshold')} "
            f"last={last_txt} backend={d.get('backend', 'builtin')}")


# --- 음성 에너지(실측 레벨·스펙트럼) 공유 파일 ---------------------------------
# 음성 인식 쪽이 tmp/voice-level.json에 실측 레벨(0.0~1.0)과 대역 배열을 원자적으로
# 쓰고, TUI·웹 Nexus가 core.resolve_voice_energy()로 읽어 오브 밝기·크기와
# 스펙트럼 애널라이저에 같이 쓴다. 실측이 없거나 오래되면 결정론적 파형으로 대체한다.
VOICE_LEVEL_FILENAME = "voice-level.json"
VOICE_LEVEL_MAX_AGE = 2.0
VOICE_LEVEL_MIN_BARS = 1
VOICE_IDLE_NOISE_CEILING = 0.05
_voice_level_cache = {}
_voice_level_cache_lock = threading.Lock()


def voice_level_path(base_dir=None):
    """Return the shared voice-level file path (repo tmp/voice-level.json)."""
    base = base_dir or HERE
    return Path(os.path.normpath(os.path.join(base, "..", "..", "tmp", VOICE_LEVEL_FILENAME)))


def _clamp_voice_unit(value):
    """0.0~1.0 실수로 변환한다. 숫자가 아니면 ValueError."""
    if isinstance(value, bool):
        raise ValueError(f"voice level must be a number: {value!r}")
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"voice level must be a number: {value!r}")
    if not math.isfinite(num):
        raise ValueError(f"voice level must be finite: {value!r}")
    return max(0.0, min(1.0, num))


def write_voice_level(level, bands=None, base_dir=None):
    """Persist measured voice energy (clamped 0.0~1.0) and band values atomically."""
    value = _clamp_voice_unit(level)
    clean_bands = []
    if bands is not None:
        if isinstance(bands, (str, bytes)):
            raise ValueError("voice bands must be a sequence of numbers")
        for band in bands:
            clean_bands.append(_clamp_voice_unit(band))
    payload = {"ts": time.time(), "level": value, "bands": clean_bands}
    path = voice_level_path(base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    return path


def _parse_voice_level(raw):
    """voice-level.json 내용을 검증한다. 파손·형식 오류면 None."""
    if not isinstance(raw, dict):
        return None
    try:
        ts = float(raw.get("ts"))
        level = _clamp_voice_unit(raw.get("level"))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(ts):
        return None
    bands_raw = raw.get("bands", [])
    if bands_raw is None:
        bands_raw = []
    if not isinstance(bands_raw, list):
        return None
    bands = []
    for band in bands_raw:
        try:
            bands.append(_clamp_voice_unit(band))
        except ValueError:
            return None
    return {"ts": ts, "level": level, "bands": bands}


def read_voice_level(max_age=VOICE_LEVEL_MAX_AGE, base_dir=None):
    """Return a fresh measured voice level dict, or None when missing/stale/corrupt."""
    path = voice_level_path(base_dir)
    try:
        st = path.stat()
        raw_bytes = path.read_bytes()
    except OSError:
        return None
    with _voice_level_cache_lock:
        cached = _voice_level_cache.get(str(path))
    if cached is not None and cached[0] == raw_bytes:
        parsed = cached[1]
    else:
        try:
            raw = json.loads(raw_bytes.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raw = None
        parsed = _parse_voice_level(raw)
        with _voice_level_cache_lock:
            _voice_level_cache[str(path)] = (raw_bytes, parsed)
    if parsed is None:
        return None
    now = time.time()
    if max_age is not None:
        if now - parsed["ts"] > max_age:
            return None
        if now - st.st_mtime > max_age:
            return None
    return {"ts": parsed["ts"], "level": parsed["level"], "bands": list(parsed["bands"])}


def _resample_voice_bands(bands, num_bars):
    """Resample a band list to exactly num_bars values by linear interpolation."""
    n = max(VOICE_LEVEL_MIN_BARS, int(num_bars))
    if not bands:
        return []
    if len(bands) == n:
        return list(bands)
    if len(bands) == 1:
        return [bands[0]] * n
    out = []
    last = len(bands) - 1
    for i in range(n):
        pos = i * last / (n - 1) if n > 1 else 0.0
        lo = int(math.floor(pos))
        hi = min(last, lo + 1)
        frac = pos - lo
        out.append(bands[lo] * (1.0 - frac) + bands[hi] * frac)
    return out


def _live_bands_from_level(level, frame, num_bars):
    """When a live level arrives without bands, draw a deterministic shape at that level."""
    n = max(VOICE_LEVEL_MIN_BARS, int(num_bars))
    t = float(frame or 0.0)
    bands = []
    for i in range(n):
        pos = (i / (n - 1)) if n > 1 else 0.5
        envelope = 0.4 + 0.6 * math.sin(math.pi * pos)
        wave = 0.65 + 0.35 * math.sin(t * 0.9 + i * 0.55)
        bands.append(_clamp_voice_unit(level * envelope * wave))
    return bands


def _simulated_voice_energy(state, frame, num_bars):
    """Deterministic fallback wave when no fresh live measurement exists."""
    n = max(VOICE_LEVEL_MIN_BARS, int(num_bars))
    t = float(frame or 0.0)
    name = str(state or "").strip().upper()
    if name == "IDLE":
        # 마이크가 꺼져 소리가 없을 때는 바닥 물결조차 그리지 않는다(완전 무음).
        return 0.0, [0.0] * n
    # LISTENING / PROCESSING / SPEAKING: 활발하지만 부드럽게 이어지는 결정론적 파형
    if name == "LISTENING":
        speed, base, amp = 0.55, 0.42, 0.42
    elif name == "PROCESSING":
        speed, base, amp = 0.85, 0.52, 0.42
    elif name == "SPEAKING":
        speed, base, amp = 0.95, 0.58, 0.46
    else:
        speed, base, amp = 0.70, 0.46, 0.42
    bands = []
    for i in range(n):
        pos = (i / (n - 1)) if n > 1 else 0.5
        envelope = 0.45 + 0.55 * math.sin(math.pi * pos)
        wave = 0.5 + 0.5 * (math.sin(t * speed + i * 0.55)
                            * math.cos(t * speed * 0.37 + i * 0.21))
        bands.append(_clamp_voice_unit(base * envelope * 0.55 + amp * envelope * wave))
    level = _clamp_voice_unit(sum(bands) / len(bands)) if bands else 0.0
    return level, bands


def resolve_voice_energy(state, frame, num_bars=16, base_dir=None):
    """Return (level, bands, source) for the Nexus orb and spectrum analyzer.

    A fresh live measurement (tmp/voice-level.json) wins with source="live"
    (a live 0.0 stays 0.0). Otherwise a deterministic wave is derived from
    state/frame with source="simulated": IDLE is silent (level 0.0, all bands
    0.0), while LISTENING/PROCESSING/SPEAKING produce an active smooth waveform.
    """
    n = max(VOICE_LEVEL_MIN_BARS, int(num_bars))
    live = read_voice_level(base_dir=base_dir)
    if live is not None:
        level = live["level"]
        bands = _resample_voice_bands(live["bands"], n)
        if not bands:
            bands = _live_bands_from_level(level, frame, n)
        return level, bands, "live"
    level, bands = _simulated_voice_energy(state, frame, n)
    return level, bands, "simulated"


DEFAULT_AGENT_CHAT_MODEL = "agent-bridge.local/junie-lite"


def load_agent_bridge_target(base_dir=None):
    """Return (chat_url, token, default_model) for the local agent-bridge.

    Token priority matches agent-bridge/middleware.py and remote-mcp/hermes_session.py:
    AGENT_BRIDGE_TOKEN env, agent-bridge/secrets.local.json token, then config.json token.
    """
    bridge_dir = os.path.join(os.path.abspath(base_dir or HERE), "agent-bridge")
    config_path = os.path.join(bridge_dir, "config.json")
    with open(config_path, encoding="utf-8-sig") as fh:
        raw = json.load(fh)
    if not isinstance(raw, dict):
        raise ValueError("agent-bridge config.json must be a JSON object")
    try:
        port = int(raw.get("port") or 0)
    except (TypeError, ValueError):
        port = 0
    if not port:
        raise RuntimeError("agent-bridge port is not set in config.json")
    token = os.environ.get("AGENT_BRIDGE_TOKEN", "").strip()
    if not token:
        secrets_path = os.path.join(bridge_dir, "secrets.local.json")
        if os.path.isfile(secrets_path):
            with open(secrets_path, encoding="utf-8-sig") as fh:
                secrets = json.load(fh)
            if isinstance(secrets, dict):
                token = str(secrets.get("token") or "").strip()
    if not token:
        token = str(raw.get("token") or "").strip()
    if not token:
        raise RuntimeError("agent-bridge token is not available")
    default_model = str(raw.get("default_model") or "").strip() or DEFAULT_AGENT_CHAT_MODEL
    return f"http://127.0.0.1:{port}/v1/chat/completions", token, default_model


def send_agent_chat(message, model=None, base_dir=None, timeout=180):
    """Send one chat message to agent-bridge and return {'reply', 'model'}.

    HTTP and network errors propagate unchanged so callers can show the cause.
    """
    text = str(message or "").strip()
    if not text:
        raise ValueError("empty message")
    url, token, default_model = load_agent_bridge_target(base_dir=base_dir)
    used_model = str(model or default_model)
    body = json.dumps(
        {
            "model": used_model,
            "messages": [{"role": "user", "content": text}],
            "stream": False,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + token,
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    reply = data["choices"][0]["message"]["content"]
    return {"reply": reply, "model": used_model}


VOICE_BACKENDS = ("builtin", "glassist")
DEFAULT_VOICE_BACKENDS = {
    "builtin": {"service": "wakeword@control-chat-ui"},
    "glassist": {"service": "glassist"},
}


def _load_raw_config(config_path):
    with open(config_path, encoding="utf-8-sig") as fh:
        return json.load(fh) or {}


def _save_raw_config(config_path, data):
    target = Path(config_path)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)


def _voice_cfg(cfg):
    """Return (voice dict, backends dict), filling defaults when absent in config."""
    voice = cfg.get("voice")
    if not isinstance(voice, dict):
        voice = {}
    backends_cfg = voice.get("backends")
    if not isinstance(backends_cfg, dict):
        backends_cfg = {k: dict(v) for k, v in DEFAULT_VOICE_BACKENDS.items()}
    return voice, backends_cfg


def _voice_service_name(backends_cfg, name):
    return str((backends_cfg.get(name) or {}).get("service") or "").strip()


def get_voice_backend(config_path):
    """Return active voice backend ('builtin' or 'glassist') from tray-config.json."""
    cfg = _load_raw_config(config_path)
    voice, _ = _voice_cfg(cfg)
    backend = str(voice.get("backend") or "builtin").strip().lower()
    if backend not in VOICE_BACKENDS:
        raise ValueError(f"unsupported voice.backend: {backend!r} (expected one of {VOICE_BACKENDS})")
    return backend


def get_voice_status(config_path, *, procs=None):
    """Return active voice backend and per-backend service/running state."""
    active = get_voice_backend(config_path)
    cfg = _load_raw_config(config_path)
    _, backends_cfg = _voice_cfg(cfg)
    services = {s["name"]: s for s in load_config(config_path)}
    if procs is None:
        try:
            procs = list_processes([s["process"] for s in services.values() if s.get("process")])
        except Exception:
            try:
                procs, _ = query_system(list(services.values()))
            except Exception:
                procs = []
    backends = []
    for name in VOICE_BACKENDS:
        svc_name = _voice_service_name(backends_cfg, name)
        svc = services.get(svc_name) if svc_name else None
        backends.append({
            "name": name,
            "service": svc_name or None,
            "configured": svc is not None,
            "running": bool(svc and find_matches(svc, procs)),
            "active": name == active,
        })
    return {
        "backend": active,
        "allowed": list(VOICE_BACKENDS),
        "backends": backends,
    }


def switch_voice_backend(config_path, backend, *, stop_fn=None, start_fn=None):
    """Exclusively switch voice backend (stop other backend services first, then start target)."""
    target = str(backend or "").strip().lower()
    if target not in VOICE_BACKENDS:
        raise ValueError(f"unsupported voice.backend: {target!r} (expected one of {VOICE_BACKENDS})")

    cfg = _load_raw_config(config_path)
    voice, backends_cfg = _voice_cfg(cfg)

    services = {s["name"]: s for s in load_config(config_path)}
    stopper = stop_fn if stop_fn is not None else stop_service
    starter = start_fn if start_fn is not None else start_service

    stopped = []
    for name in VOICE_BACKENDS:
        if name == target:
            continue
        svc_name = _voice_service_name(backends_cfg, name)
        if svc_name and svc_name in services:
            stopper(config_path, services[svc_name])
            stopped.append(svc_name)

    started = None
    target_svc_name = _voice_service_name(backends_cfg, target)
    if target_svc_name and target_svc_name in services:
        starter(services[target_svc_name])
        started = target_svc_name

    voice["backend"] = target
    voice["backends"] = backends_cfg
    cfg["voice"] = voice
    _save_raw_config(config_path, cfg)
    return {
        "backend": target,
        "stopped": stopped,
        "started": started,
        "target_service_configured": bool(target_svc_name and target_svc_name in services),
    }


def ensure_voice_backend(config_path, *, procs=None, stop_fn=None, start_fn=None, respect_stopped_flag=True):
    """Ensure the active voice.backend process is running and opposing backends are stopped."""
    active = get_voice_backend(config_path)
    cfg = _load_raw_config(config_path)
    _, backends_cfg = _voice_cfg(cfg)
    services = {s["name"]: s for s in load_config(config_path)}
    if procs is None:
        try:
            procs = list_processes([s["process"] for s in services.values() if s.get("process")])
        except Exception:
            procs, _ = query_system(list(services.values()))

    stopper = stop_fn if stop_fn is not None else stop_service
    starter = start_fn if start_fn is not None else start_service

    stopped = []
    for name in VOICE_BACKENDS:
        if name == active:
            continue
        svc_name = _voice_service_name(backends_cfg, name)
        svc = services.get(svc_name)
        if svc and find_matches(svc, procs):
            stopper(config_path, svc)
            stopped.append(svc_name)

    target_svc_name = _voice_service_name(backends_cfg, active)
    target_svc = services.get(target_svc_name)
    if not target_svc:
        return {"backend": active, "service": target_svc_name or None, "action": "not-configured", "stopped": stopped}
    if find_matches(target_svc, procs):
        return {"backend": active, "service": target_svc_name, "action": "already-running", "stopped": stopped}
    if respect_stopped_flag and target_svc.get("launch") and _stopped_flag(target_svc).exists():
        return {"backend": active, "service": target_svc_name, "action": "skipped-manual-stop", "stopped": stopped}
    starter(target_svc)
    return {"backend": active, "service": target_svc_name, "action": "started", "stopped": stopped}


# --- TUI·웹 공통 화면 전환 설정 (tray-config.json tui.keybindings 단일 정본) ---
DEFAULT_TUI_KEYBINDINGS = {"prevView": "left", "nextView": "right"}
# 탭 화면 순환 순서(4탭): nexus → monitor → m11 → settings → (nexus)
# Storage는 Monitor 안의 하위 뷰(d 키/클릭)라 순환 목록에 없다.
# VUI(스크린세이버)는 Nexus 채팅창 최소화([_])와 같은 화면이라 순환 목록에서 뺐다.
VIEW_ORDER = ("nexus", "monitor", "m11", "settings")


def load_tui_keybindings(config_path=None, base_dir=None):
    """tray-config.json의 tui.keybindings를 기본값과 병합해 반환한다.

    설정이 없거나 잘못됐으면 안전하게 기본값(left/right)으로 폴백한다.
    """
    merged = dict(DEFAULT_TUI_KEYBINDINGS)
    path = config_path
    if not path:
        base = base_dir if base_dir is not None else HERE
        path = os.path.join(str(base), "tray-config.json")
    try:
        cfg = _load_raw_config(path)
    except Exception:
        return merged
    if not isinstance(cfg, dict):
        return merged
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        return merged
    kb = tui_cfg.get("keybindings")
    if not isinstance(kb, dict):
        return merged
    for name in DEFAULT_TUI_KEYBINDINGS:
        val = kb.get(name)
        if isinstance(val, str) and val.strip():
            merged[name] = val.strip()
    return merged


def step_view(view, step, order=None):
    """VIEW_ORDER에서 step만큼 이동한 화면 이름을 반환한다(끝→처음 순환)."""
    seq = tuple(order) if order else VIEW_ORDER
    if not seq:
        return view
    if view not in seq:
        return seq[0]
    return seq[(seq.index(view) + int(step)) % len(seq)]


# --- TUI·웹·CLI 공통 테마 (tray-config.json tui.theme 단일 정본) ---
# roles: RGB (r,g,b) 튜플 또는 RGB 튜플 목록. tui.py가 ANSI 24bit 코드로 바꿔 쓴다.
DEFAULT_TUI_THEME = "crt-green"
# 정통 IBM EGA 16색 (RGB). EGA 테마 팔레트는 이 집합 밖의 색을 쓰지 않는다.
EGA_16 = (
    (0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
    (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
    (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
    (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
)

THEMES = {
    # 기존 tui.py의 초록 CRT/레인/오브/모니터 팔레트를 그대로 승격 (기본 테마)
    "crt-green": {
        "label": "CRT GREEN",
        # 스펙트럼 기본은 레인보우가 아니라 현재 테마 팔레트 추종
        "spectrumRainbow": False,
        # 모니터(TUI Monitor) 공통
        "bg": (3, 8, 5),
        "border": (35, 133, 64),
        "border_bright": (64, 232, 112),
        "accent": (96, 255, 144),
        "ok": (94, 229, 148),
        "warn": (255, 196, 92),
        "off": (110, 150, 120),
        "down": (255, 104, 107),
        "text": (225, 255, 225),
        "text_dim": (170, 210, 180),
        "text_bright": (240, 255, 240),
        "top_bg": (9, 48, 22),
        "sel_bg": (14, 73, 33),
        "sel_fg": (240, 255, 240),
        "key_bg": (35, 133, 64),
        "key_fg": (240, 255, 240),
        "label_bg": (10, 28, 18),
        "label_fg": (200, 245, 210),
        "subtitle": (110, 190, 125),
        "message": (112, 214, 255),
        "banner": [(22, 92, 44), (35, 133, 64), (96, 255, 144), (225, 255, 225)],
        # 스크린세이버·VUI(오브 + 코드레인)
        "orb_core": (240, 255, 240),
        "orb_body": (96, 255, 144),
        "orb_body_idle": (44, 162, 78),
        "orb_ring": (56, 214, 104),
        "orb_ring_idle": (22, 118, 54),
        "orb_shades": [(22, 118, 54), (35, 160, 76), (56, 214, 104), (96, 255, 144), (180, 255, 200)],
        "orb_shades_idle": [(14, 73, 33), (22, 102, 48), (35, 133, 64), (44, 162, 78), (72, 190, 104)],
        "rain_head": (72, 138, 88),
        "rain_body": (22, 92, 44),
        "rain_tail": (9, 48, 22),
        "sil_eye": (210, 255, 215),
        "sil_body": (64, 232, 112),
        "clock": (165, 255, 190),
        "hint": (120, 245, 155),
        # 음성 HUD
        "voice_states": {
            "LISTENING": {"core": (255, 225, 195), "mid": (255, 115, 70),
                          "ring": (180, 62, 42), "dot": (255, 120, 70)},
            "IDLE": {"core": (255, 180, 160), "mid": (185, 62, 55),
                     "ring": (98, 36, 36), "dot": (185, 95, 90)},
            "default": {"core": (255, 240, 225), "mid": (255, 68, 52),
                        "ring": (140, 32, 30), "dot": (255, 64, 52)},
        },
        "voice_header": (255, 78, 60),
        "voice_sub": (175, 105, 105),
        "voice_footer": (165, 120, 120),
    },
    # 정통 IBM EGA 16색 — 모든 RGB 값이 EGA_16 안에 있어야 한다
    "ega": {
        "label": "EGA 16",
        # IBM EGA 16색 밖의 색을 쓰지 않는 테마 표시(오브 밝기·스펙트럼도 팔레트 색만 쓴다)
        "restrictedPalette": True,
        "spectrumRainbow": False,
        "bannerStyle": "steps",
        "bg": (0, 0, 0),
        "border": (0, 170, 170),
        "border_bright": (85, 255, 255),
        "accent": (255, 255, 85),
        "ok": (85, 255, 85),
        "warn": (255, 255, 85),
        "off": (170, 170, 170),
        "down": (255, 85, 85),
        "text": (255, 255, 255),
        "text_dim": (170, 170, 170),
        "text_bright": (255, 255, 255),
        "top_bg": (0, 0, 170),
        "sel_bg": (0, 0, 170),
        "sel_fg": (255, 255, 255),
        "key_bg": (0, 170, 170),
        "key_fg": (0, 0, 0),
        "label_bg": (85, 85, 85),
        "label_fg": (255, 255, 255),
        "subtitle": (170, 170, 170),
        "message": (85, 255, 255),
        "banner": [(0, 0, 170), (0, 170, 170), (85, 255, 255), (255, 255, 255)],
        "orb_core": (255, 255, 255),
        "orb_body": (85, 255, 85),
        "orb_body_idle": (0, 170, 0),
        "orb_ring": (85, 255, 255),
        "orb_ring_idle": (0, 170, 170),
        "orb_shades": [(0, 170, 0), (0, 170, 0), (85, 255, 85), (85, 255, 85), (255, 255, 255)],
        "orb_shades_idle": [(0, 0, 170), (0, 0, 170), (0, 170, 0), (0, 170, 0), (85, 255, 85)],
        "rain_head": (85, 255, 85),
        "rain_body": (0, 170, 0),
        "rain_tail": (0, 0, 170),
        "sil_eye": (255, 255, 255),
        "sil_body": (85, 255, 85),
        "clock": (85, 255, 255),
        "hint": (255, 255, 85),
        "voice_states": {
            "LISTENING": {"core": (255, 255, 255), "mid": (85, 255, 85),
                          "ring": (0, 170, 0), "dot": (85, 255, 85)},
            "IDLE": {"core": (170, 170, 170), "mid": (170, 0, 0),
                     "ring": (85, 85, 85), "dot": (170, 0, 0)},
            "default": {"core": (255, 255, 255), "mid": (255, 85, 85),
                        "ring": (170, 0, 0), "dot": (255, 85, 85)},
        },
        "voice_header": (255, 85, 85),
        "voice_sub": (170, 170, 170),
        "voice_footer": (170, 170, 170),
    },
    # 딥 청록 무전기 감성 — 민트 인광 와이어프레임 + 앰버/레드 경고
    "codec": {
        "label": "CODEC",
        "freq": "140.85",
        "prefix": "TX",
        "spectrumRainbow": False,
        "bannerStyle": "codec",
        "headerTag": "140.85 · PTT",
        "bg": (5, 19, 19),
        "border": (42, 176, 138),
        "border_bright": (40, 210, 175),
        "accent": (140, 255, 230),
        "ok": (90, 242, 176),
        "warn": (245, 200, 75),
        "off": (18, 120, 108),
        "down": (235, 72, 72),
        "text": (170, 255, 224),
        "text_dim": (42, 176, 138),
        "text_bright": (170, 255, 224),
        "top_bg": (12, 42, 42),
        "sel_bg": (22, 68, 66),
        "sel_fg": (170, 255, 224),
        "key_bg": (42, 176, 138),
        "key_fg": (5, 19, 19),
        "label_bg": (12, 42, 42),
        "label_fg": (170, 255, 224),
        "subtitle": (42, 176, 138),
        "message": (140, 255, 230),
        "banner": [(12, 42, 42), (40, 210, 175), (90, 242, 176), (185, 255, 232)],
        "orb_core": (185, 255, 232),
        "orb_body": (90, 242, 176),
        "orb_body_idle": (18, 120, 108),
        "orb_ring": (140, 255, 230),
        "orb_ring_idle": (18, 120, 108),
        "orb_shades": [(18, 120, 108), (40, 210, 175), (90, 242, 176), (140, 255, 230), (170, 255, 224)],
        "orb_shades_idle": [(12, 42, 42), (18, 120, 108), (18, 120, 108), (40, 210, 175), (40, 210, 175)],
        "rain_head": (90, 242, 176),
        "rain_body": (42, 176, 138),
        "rain_tail": (12, 42, 42),
        "sil_eye": (170, 255, 224),
        "sil_body": (90, 242, 176),
        "clock": (185, 255, 232),
        "hint": (140, 255, 230),
        "voice_states": {
            "LISTENING": {"core": (170, 255, 224), "mid": (140, 255, 230),
                          "ring": (40, 210, 175), "dot": (140, 255, 230)},
            "IDLE": {"core": (42, 176, 138), "mid": (18, 120, 108),
                     "ring": (12, 42, 42), "dot": (42, 176, 138)},
            "default": {"core": (185, 255, 232), "mid": (90, 242, 176),
                        "ring": (40, 210, 175), "dot": (140, 255, 230)},
        },
        "voice_header": (185, 255, 232),
        "voice_sub": (42, 176, 138),
        "voice_footer": (42, 176, 138),
    },
}
THEME_NAMES = tuple(THEMES.keys())


def _theme_config_path(config_path=None, base_dir=None):
    if config_path:
        return config_path
    base = base_dir if base_dir is not None else HERE
    return os.path.join(str(base), "tray-config.json")


def get_tui_theme(config_path=None, base_dir=None):
    """tray-config.json의 tui.theme을 반환한다. 누락·잘못된 값은 crt-green 폴백."""
    path = _theme_config_path(config_path, base_dir)
    try:
        cfg = _load_raw_config(path)
    except Exception:
        return DEFAULT_TUI_THEME
    if not isinstance(cfg, dict):
        return DEFAULT_TUI_THEME
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        return DEFAULT_TUI_THEME
    name = str(tui_cfg.get("theme") or "").strip().lower()
    return name if name in THEMES else DEFAULT_TUI_THEME


def set_tui_theme(theme, config_path=None, base_dir=None):
    """tui.theme을 검증·저장하고 테마 이름을 반환한다. 틀린 이름은 ValueError."""
    name = str(theme or "").strip().lower()
    if name not in THEMES:
        raise ValueError(f"unsupported tui.theme: {theme!r} (expected one of {THEME_NAMES})")
    path = _theme_config_path(config_path, base_dir)
    try:
        cfg = _load_raw_config(path)
    except FileNotFoundError:
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        tui_cfg = {}
    tui_cfg["theme"] = name
    cfg["tui"] = tui_cfg
    _save_raw_config(path, cfg)
    return name


def get_theme_palette(theme=None, config_path=None, base_dir=None):
    """테마 팔레트(dict). theme이 없으면 현재 설정 테마, 알 수 없는 값은 crt-green."""
    if isinstance(theme, dict):
        return theme
    if theme:
        name = str(theme).strip().lower()
    else:
        name = get_tui_theme(config_path=config_path, base_dir=base_dir)
    return THEMES.get(name, THEMES[DEFAULT_TUI_THEME])


# --- 저사양 코드레인 기본값·통합 설정 (tray-config.json tui.* 단일 정본) ---
DEFAULT_TUI_RAIN = True


def get_tui_rain(config_path=None, base_dir=None):
    """tray-config.json의 tui.rain(코드레인 기본값). 없거나 잘못되면 True."""
    path = _theme_config_path(config_path, base_dir)
    try:
        cfg = _load_raw_config(path)
    except Exception:
        return DEFAULT_TUI_RAIN
    if not isinstance(cfg, dict):
        return DEFAULT_TUI_RAIN
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        return DEFAULT_TUI_RAIN
    value = tui_cfg.get("rain")
    return value if isinstance(value, bool) else DEFAULT_TUI_RAIN


# --- 공통 앱 쉘 (tray-config.json tui.shell 단일 정본) ---
# menuBar가 True면 4단(메뉴바+탭바+본문+상태바), False면 3단(탭바+본문+상태바).
DEFAULT_TUI_SHELL = {"menuBar": True, "tabBar": True, "statusBar": True}


def get_tui_shell_config(config_path=None, base_dir=None):
    """tray-config.json의 tui.shell을 기본값과 병합해 반환한다.

    없는 키와 불리언이 아닌 값은 기본값(menuBar=True, tabBar=True, statusBar=True)을 쓴다.
    """
    merged = dict(DEFAULT_TUI_SHELL)
    path = _theme_config_path(config_path, base_dir)
    try:
        cfg = _load_raw_config(path)
    except Exception:
        return merged
    if not isinstance(cfg, dict):
        return merged
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        return merged
    shell_cfg = tui_cfg.get("shell")
    if not isinstance(shell_cfg, dict):
        return merged
    for key in DEFAULT_TUI_SHELL:
        value = shell_cfg.get(key)
        if isinstance(value, bool):
            merged[key] = value
    return merged


# --- Nexus 채팅창 높이 (tmp/tui-state.json chatHeight, None이면 자동 높이) ---
# 개인 런타임 상태라 추적 설정(tray-config.json)에 넣지 않는다.
DEFAULT_TUI_CHAT_HEIGHT = None
TUI_CHAT_HEIGHT_MIN = 4


def _is_valid_chat_height(value):
    """채팅창 높이로 저장할 수 있는 값인지: None(자동) 또는 4 이상 정수(bool 제외)."""
    if value is None:
        return True
    return isinstance(value, int) and not isinstance(value, bool) and value >= TUI_CHAT_HEIGHT_MIN


def _tui_state_path(config_path=None, base_dir=None):
    cfg = Path(_theme_config_path(config_path, base_dir))
    if cfg.resolve().parent == Path(__file__).resolve().parent:
        return _runtime_tmp_dir() / "tui-state.json"
    return cfg.parent / "tmp" / "tui-state.json"


def get_tui_chat_height(config_path=None, base_dir=None):
    """tmp/tui-state.json의 chatHeight를 반환한다. 없으면 옛 설정값을 읽는다."""
    try:
        state = _load_raw_config(str(_tui_state_path(config_path, base_dir)))
        value = state.get("chatHeight") if isinstance(state, dict) else None
        if _is_valid_chat_height(value) and value is not None:
            return value
        if isinstance(state, dict) and "chatHeight" in state:
            return DEFAULT_TUI_CHAT_HEIGHT
    except Exception:
        pass
    try:
        cfg = _load_raw_config(_theme_config_path(config_path, base_dir))
        tui_cfg = cfg.get("tui") if isinstance(cfg, dict) else None
        value = tui_cfg.get("chatHeight") if isinstance(tui_cfg, dict) else None
        return value if _is_valid_chat_height(value) and value is not None else DEFAULT_TUI_CHAT_HEIGHT
    except Exception:
        return DEFAULT_TUI_CHAT_HEIGHT


def save_tui_chat_height(height, config_path=None, base_dir=None):
    """chatHeight를 tmp/tui-state.json에 저장하고, 옛 설정값은 제거한다."""
    if not _is_valid_chat_height(height):
        raise ValueError(
            f"invalid chatHeight: {height!r} (expected null or integer >= {TUI_CHAT_HEIGHT_MIN})")
    state_path = _tui_state_path(config_path, base_dir)
    state_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        state = _load_raw_config(str(state_path))
    except Exception:
        state = {}
    if not isinstance(state, dict):
        state = {}
    state["chatHeight"] = height
    _save_raw_config(str(state_path), state)
    cfg_path = _theme_config_path(config_path, base_dir)
    try:
        cfg = _load_raw_config(cfg_path)
        tui_cfg = cfg.get("tui") if isinstance(cfg, dict) else None
        if isinstance(tui_cfg, dict) and "chatHeight" in tui_cfg:
            del tui_cfg["chatHeight"]
            _save_raw_config(cfg_path, cfg)
    except Exception:
        pass
    return height


def get_tui_settings(config_path=None, base_dir=None):
    """Settings 탭이 읽는 tray-config.json tui 설정 묶음(단일 정본)."""
    path = _theme_config_path(config_path, base_dir)
    return {
        "theme": get_tui_theme(config_path=path),
        "themes": list(THEME_NAMES),
        "themeLabels": {name: str(pal.get("label") or name) for name, pal in THEMES.items()},
        "keybindings": load_tui_keybindings(config_path=path),
        "rain": get_tui_rain(config_path=path),
        "shell": get_tui_shell_config(config_path=path),
        "chatHeight": get_tui_chat_height(config_path=path),
    }


def save_tui_settings(changes, config_path=None, base_dir=None):
    """tui 설정(theme·keybindings·rain)을 검증해 tray-config.json에 원자적 UTF-8 저장한다.

    변경 가능한 키만 받고, 하나라도 잘못되면 파일을 건드리지 않고 ValueError를 낸다.
    """
    if not isinstance(changes, dict):
        raise ValueError("settings payload must be an object")
    allowed = {"theme", "keybindings", "rain", "chatHeight"}
    unknown = sorted(set(changes) - allowed)
    if unknown:
        raise ValueError("unsupported settings: %s" % ", ".join(unknown))
    if not changes:
        raise ValueError("no settings to update")

    updates = {}
    if "theme" in changes:
        name = str(changes.get("theme") or "").strip().lower()
        if name not in THEMES:
            raise ValueError(f"unsupported tui.theme: {changes.get('theme')!r} (expected one of {THEME_NAMES})")
        updates["theme"] = name
    if "rain" in changes:
        if not isinstance(changes.get("rain"), bool):
            raise ValueError("tui.rain must be a boolean")
        updates["rain"] = changes["rain"]
    if "chatHeight" in changes:
        value = changes.get("chatHeight")
        if not _is_valid_chat_height(value):
            raise ValueError(
                f"invalid tui.chatHeight: {value!r} (expected null or integer >= {TUI_CHAT_HEIGHT_MIN})")
        updates["chatHeight"] = value  # 아래에서 상태 파일로 분리 저장
    path = _theme_config_path(config_path, base_dir)
    if "keybindings" in changes:
        kb_in = changes.get("keybindings")
        if not isinstance(kb_in, dict):
            raise ValueError("tui.keybindings must be an object")
        extra = sorted(set(kb_in) - set(DEFAULT_TUI_KEYBINDINGS))
        if extra:
            raise ValueError("unsupported tui.keybindings: %s" % ", ".join(extra))
        kb = load_tui_keybindings(config_path=path)
        for key in DEFAULT_TUI_KEYBINDINGS:
            if key in kb_in:
                val = kb_in.get(key)
                if not isinstance(val, str) or not val.strip():
                    raise ValueError(f"tui.keybindings.{key} must be a non-empty string")
                kb[key] = val.strip()
        updates["keybindings"] = kb

    try:
        cfg = _load_raw_config(path)
    except FileNotFoundError:
        cfg = {}
    if not isinstance(cfg, dict):
        cfg = {}
    tui_cfg = cfg.get("tui")
    if not isinstance(tui_cfg, dict):
        tui_cfg = {}
    chat_height = updates.pop("chatHeight", None) if "chatHeight" in updates else None
    has_chat_height = "chatHeight" in changes
    for key, value in updates.items():
        tui_cfg[key] = value
    cfg["tui"] = tui_cfg
    if updates or (isinstance(tui_cfg, dict) and "chatHeight" in tui_cfg):
        tui_cfg.pop("chatHeight", None)
        _save_raw_config(path, cfg)
    if has_chat_height:
        save_tui_chat_height(chat_height, config_path=path)
    return get_tui_settings(config_path=path)


# --- 크로스플랫폼 OS 어댑터(platform_ops.py) 얇은 연결 ---
# 공통 구현의 정본은 platform_ops.py이며 core는 재노출만 한다.
# (함수 정의가 끝난 뒤에 import해 순환 import를 피한다)
import platform_ops  # noqa: E402

get_platform_adapter = platform_ops.get_platform_adapter
find_listening_ports = platform_ops.find_listening_ports
iter_processes = platform_ops.iter_processes
has_psutil = platform_ops.has_psutil
get_system_resources = platform_ops.get_system_resources
SYSTEM_RESOURCE_KEYS = platform_ops.SYSTEM_RESOURCE_KEYS
