# 공용 코어 상태 수집 — 프로세스·예약 작업·포트·SSH 상태와 캐시된 대시보드 스냅샷.
# silent-log-exception: CLI 출력·오류 표시는 print 사용
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time

from core_config import _log_core_failure
from core_errors import status_errors as canonical_errors

if os.name == "nt":
    import ctypes
    import ctypes.wintypes as wt
else:
    ctypes = None
    wt = None


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


CACHE_SECONDS = 1.0


TASK_CACHE_SECONDS = 5.0


_cache = {"at": 0.0, "data": None}
_tasks = {"at": 0.0, "data": {}, "refreshing": False, "error": ""}
_overview = {"at": 0.0, "data": {"tasks": [], "processes": []}, "refreshing": False,
             "gen": 0, "stored_gen": 0, "error": ""}


_lock = threading.Lock()

# --- 에이전트 프로세스 판정(Agents 탭) ---
# 프로세스 명령줄에서 에이전트 관련 실행을 찾는 키워드. 짧은 `agy`는 낱말 경계로만 잡는다.
AGENT_KEYWORD_PATTERN = (
    r"silent_sdk|agent-bridge|junie|cline|aside|hermes|freebuff|kilo|opencode|"
    r"devin|dosbox|claude|codex|(?<![A-Za-z0-9])agy(?![A-Za-z0-9])|"
    r"WindowsSandboxRemoteSession"
)
_AGENT_KEYWORD_RE = re.compile(AGENT_KEYWORD_PATTERN, re.IGNORECASE)
_AGENT_EXEC_RE = re.compile(
    r"junie|cline|aside|hermes|freebuff|kilo|opencode|devin|dosbox|claude|codex|"
    r"(?<![A-Za-z0-9])agy(?![A-Za-z0-9])|WindowsSandboxRemoteSession", re.IGNORECASE)
_WRAPPER_SHELLS = frozenset({
    "powershell", "powershell.exe", "pwsh", "pwsh.exe", "cmd", "cmd.exe",
    "bash", "bash.exe", "sh", "dash", "zsh", "wsl.exe",
})
_HUB_QUERY_MARKERS = (
    "get-ciminstance", "win32_process", "get-scheduledtask",
    "getscheduledtaskinfo", "get-nettcpconnection", "convertto-json",
)
_TASK_NEUTRAL_RESULTS = frozenset({0x41300, 0x41301, 0x41302, 0x41303, 0x41304, 0x41305})


def is_noise_process(proc):
    """Agents 목록에서 허브 상태 조회 셸·단순 래퍼 셸 잡음을 거른다.

    `powershell.exe -Command ... Get-CimInstance Win32_Process ...`처럼 조회 명령
    자체가 `silent_sdk` 키워드에 걸려 목록에 섞이는 것을 막는다. 실제 에이전트
    실행(claude·codex·kilo·agy·hermes 등)은 이름·명령줄 토큰으로 남긴다.
    """
    if not isinstance(proc, dict):
        return True
    name = str(proc.get("name") or "").replace("\\", "/").rsplit("/", 1)[-1].lower()
    if name not in _WRAPPER_SHELLS:
        return False
    cmd = str(proc.get("cmd") or proc.get("summary") or "").lower()
    if any(marker in cmd for marker in _HUB_QUERY_MARKERS):
        return True
    # 래퍼 셸이 저장소 경로(silent_sdk)만 걸려 잡힌 경우는 잡음이다.
    # 실제 에이전트 실행 토큰(claude 등)이 명령줄에 있으면 유지한다.
    return not _AGENT_EXEC_RE.search(cmd)


def normalize_ports(value):
    """PS 문자열(`'55324,8777'`)·목록·정수에서 리스닝 포트 목록을 만든다."""
    if value is None or value == "" or isinstance(value, bool):
        return []
    if isinstance(value, (int, float)):
        items = [value]
    elif isinstance(value, str):
        items = re.split(r"[,\s]+", value.strip())
    elif isinstance(value, (list, tuple, set)):
        items = list(value)
    else:
        return []
    ports = []
    for item in items:
        try:
            port = int(item)
        except (TypeError, ValueError):
            continue
        if 0 < port <= 65535 and port not in ports:
            ports.append(port)
    return ports


def normalize_task_result(value):
    """예약 작업 LastTaskResult를 정수로 바꾼다. 빈 값·해석 불가는 None."""
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return int(text, 0)
    except ValueError:
        try:
            return int(text)
        except ValueError:
            return None


def ps_quote(value):
    return "'" + str(value).replace("'", "''") + "'"


def run_ps(script, timeout=20):
    # CREATE_NO_WINDOW: this core can run under pythonw in the interactive
    # session, so a plain powershell child would pop a console window.
    if os.name != "nt":
        # POSIX는 pwsh(PowerShell 7)가 있으면 그대로 실행하고, 없으면 platform_ops가
        # 설치 안내가 담긴 PlatformUnsupportedError를 올린다.
        import platform_ops  # noqa: PLC0415
        return platform_ops.run_powershell(script, timeout=timeout)
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-Command", script],
        capture_output=True, text=True, timeout=timeout,
        creationflags=0x08000000)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout).strip()[:400])
    return result.stdout.strip()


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
    if os.name != "nt":
        if sys.platform.startswith("linux") and os.path.isdir("/proc"):
            return _list_processes_linux(names)
        return _list_processes_posix(names)
    if ctypes is None or wt is None:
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


def _list_processes_linux(names):
    """Linux adapter: /proc scan, same {pid, name, cmd} shape as Win32."""
    wanted = {n.lower() for n in names if n}
    found = []
    for entry in os.listdir("/proc"):
        if not entry.isdigit():
            continue
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as fh:
                cmd = fh.read().replace(b"\0", b" ").decode("utf-8", "replace").strip()
            with open(f"/proc/{entry}/comm") as fh:
                name = fh.read().strip()
        except OSError:
            continue
        if name.lower() in wanted:
            found.append({"pid": int(entry), "name": name, "cmd": cmd})
    return found


def _list_processes_posix(names):
    """macOS 등 /proc가 없는 POSIX: `ps` 기반 platform_ops.iter_processes에서 이름으로 거른다."""
    wanted = {str(n).lower() for n in names if n}
    wanted |= {name[:-4] if name.endswith(".exe") else name for name in list(wanted)}
    found = []
    try:
        import platform_ops  # noqa: PLC0415
        for proc in platform_ops.iter_processes():
            name = os.path.basename(str(proc.get("name") or "")).lower()
            stem = name[:-4] if name.endswith(".exe") else name
            if name in wanted or stem in wanted:
                found.append(proc)
    except Exception as exc:  # 프로세스 조회 실패는 빈 목록으로 폴백(메뉴 렌더를 막지 않는다)
        _log_core_failure("process listing (posix)", exc)
        return []
    return found


def _adapter_task_states(task_names):
    """비Windows(주로 macOS launchd) 어댑터에서 예약 작업 상태를 읽는다."""
    wanted = set(task_names)
    states = {}
    try:
        import platform_ops  # noqa: PLC0415
        tasks = platform_ops.get_platform_adapter().list_scheduled_tasks()
    except Exception as exc:  # 어댑터 조회 실패는 작업 상태 없음으로 폴백
        _log_core_failure("scheduled task listing", exc)
        return {name: "Missing" for name in wanted}
    for task in tasks:
        name = str(task.get("name") or "")
        if name not in wanted:
            continue
        state = str(task.get("state") or "")
        if state == "Loaded":
            state = "Ready"
        states[name] = state or "Missing"
    for name in wanted:
        states.setdefault(name, "Missing")
    return states


def _systemd_unit_states(units):
    """Linux adapter: systemd user unit ActiveState, mapped to task states."""
    import subprocess
    states = {}
    for unit in units:
        try:
            out = subprocess.run(
                ["systemctl", "--user", "show", unit,
                 "--property=ActiveState", "--value"],
                capture_output=True, text=True, timeout=10)
            value = out.stdout.strip()
        except FileNotFoundError:  # systemctl 없는 환경(선택적 POSIX 명령)은 상태 없음으로 둔다
            value = ""
        except Exception as exc:
            _log_core_failure(f"systemd unit state ({unit})", exc)
            value = ""
        states[unit] = "Running" if value == "active" else (value or "Missing")
    return states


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
    if os.name != "nt":
        units = sorted({s.get("unit", "") for s in services if s.get("unit")})
        if units:
            return _systemd_unit_states(units)
        names = sorted({s.get("task", "") for s in services if s.get("task")})
        if not names:
            return {}
        return _adapter_task_states(names)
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
                    _tasks["error"] = ""
            except Exception as exc:
                summary = _log_core_failure("scheduled task refresh", exc)
                with _lock:
                    _tasks["at"] = time.monotonic()
                    _tasks["error"] = summary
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
    # 빈 match(공백만 포함)는 `needle in cmd`가 명령줄이 있는 모든 프로세스에 참이
    # 된다. 빈 process와 겹치면(OpenUltron·windows-mcp가 이 설정이었다) 감시 대상이
    # 아닌 프로세스까지 전부 일치로 잡혀 stop_service가 무관한 프로세스를 종료한다.
    # match가 비어 있으면 프로세스 매칭 자체를 하지 않고 즉시 빈 목록을 돌려준다.
    needle = str(svc.get("match") or "").strip().lower()
    if not needle:
        return []
    proc_name = str(svc.get("process") or "").strip()
    if not proc_name:
        allowed_exes = set()
    elif os.name == "nt":
        allowed_exes = expand_proc_names([proc_name])
    else:
        # Linux 이름은 .exe 없이 오지만, 크로스플랫폼 테스트·설정 호환을 위해 원래 이름과
        # python/pythonw 별칭·.exe 접미사도 함께 허용한다.
        allowed_exes = {proc_name.lower()} | expand_proc_names([proc_name])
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


# SSH 상태 파일(ssh-status.json)은 로컬 파일 이벤트 소스다. mtime·크기가 그대로면
# 파싱 결과를 재사용해 매 프레임 읽기를 가볍게 하고, 파일이 바뀌면 즉시 다시 읽는다.
_ssh_file_cache = {"path": "", "stamp": None, "updated_at": 0, "devices": []}
_ssh_cache_lock = threading.Lock()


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
        _log_core_failure("sshStatus config", exc)
    root = base_dir if base_dir is not None else _core().HERE
    path = status_file if os.path.isabs(status_file) else os.path.join(
        root, status_file)
    try:
        st = os.stat(path)
        stamp = (st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = None
    if stamp is None:
        with _ssh_cache_lock:
            _ssh_file_cache.update(path=path, stamp=None, updated_at=0, devices=[])
        return {"state": "none", "updatedAt": 0, "ageSeconds": None,
                "staleSeconds": stale_seconds, "devices": []}
    with _ssh_cache_lock:
        cached = _ssh_file_cache
        hit = cached["path"] == path and cached["stamp"] == stamp
        updated_at = cached["updated_at"]
        devices = [dict(d) for d in cached["devices"]]
    if not hit:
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
        except Exception as exc:
            summary = _log_core_failure("ssh status load", exc)
            with _ssh_cache_lock:
                _ssh_file_cache.update(path=path, stamp=None, updated_at=0, devices=[])
            return {"state": "none", "updatedAt": 0, "ageSeconds": None,
                    "staleSeconds": stale_seconds, "devices": [], "error": summary}
        with _ssh_cache_lock:
            _ssh_file_cache.update(path=path, stamp=stamp, updated_at=updated_at,
                                   devices=[dict(d) for d in devices])
    age = max(0, int(time.time()) - updated_at)
    return {"state": "stale" if age > stale_seconds else "fresh",
            "updatedAt": updated_at, "ageSeconds": age,
            "staleSeconds": stale_seconds, "devices": devices}


_SECRET_RE = None


def summarize_cmd(cmd):
    """명령줄을 스크립트명·주요 인자로 요약하고 민감값을 마스킹한다."""
    global _SECRET_RE
    import re
    if _SECRET_RE is None:
        _SECRET_RE = re.compile(
            r"(?i)(token|secret|password|passwd|api[_-]?key|auth|bearer)"
            r"(\s*[=:]\s*|\s+)(\S+)")
    text = _SECRET_RE.sub(r"\1\2***", str(cmd or ""))
    text = re.sub(r"\b[A-Za-z0-9_\-]{32,}\b", "***", text)
    parts = re.findall(r'"([^"]+)"|(\S+)', text)
    tokens = [a or b for a, b in parts]
    if not tokens:
        return ""
    exe = tokens[0].replace("\\", "/").rsplit("/", 1)[-1]
    rest = []
    for tok in tokens[1:]:
        base = tok.replace("\\", "/").rsplit("/", 1)[-1]
        if base.lower().endswith((".py", ".ps1", ".js", ".mjs", ".exe", ".bat", ".cmd")):
            rest.append(base)
        elif tok.startswith("-") and len(rest) < 4:
            rest.append(tok)
        elif len(rest) < 4 and not tok.startswith("-"):
            rest.append(base)
    return " ".join([exe] + rest[:4])


def _refresh_overview_posix():
    """비Windows 대시보드 스냅샷: OS 어댑터의 예약 작업 + 프로세스 요약."""
    import platform_ops  # noqa: PLC0415
    tasks = []
    try:
        for task in platform_ops.get_platform_adapter().list_scheduled_tasks():
            item = {
                "name": str(task.get("name") or ""),
                "state": str(task.get("state") or ""),
                "last": str(task.get("last") or task.get("next") or ""),
            }
            if task.get("next") not in (None, ""):
                item["next"] = str(task.get("next") or "")
            if task.get("lastExit") is not None:
                item["lastResult"] = normalize_task_result(task.get("lastExit"))
            tasks.append(item)
    except Exception as exc:  # 어댑터 실패는 빈 작업 목록으로 폴백
        _log_core_failure("overview task listing (posix)", exc)
        tasks = []
    keyword = _AGENT_KEYWORD_RE
    processes = []
    try:
        for proc in platform_ops.iter_processes():
            cmd = str(proc.get("cmd") or "")
            if not keyword.search(cmd):
                continue
            name = str(proc.get("name") or "")
            if is_noise_process({"name": name, "cmd": cmd}):
                continue
            # POSIX에는 Win32_Process의 세션·계정·CPU·리스닝 포트가 없으므로 생략한다(안전 폴백).
            processes.append({
                "name": name,
                "pid": int(proc.get("pid") or 0),
                "mem": 0,
                "summary": summarize_cmd(cmd),
                "parent": "",
                "started": "",
            })
    except Exception as exc:  # 프로세스 조회 실패는 빈 목록으로 폴백
        _log_core_failure("overview process listing (posix)", exc)
        processes = []
    tasks.sort(key=lambda t: (t["state"] != "Running", t["name"]))
    processes.sort(key=lambda x: -int(x.get("mem") or 0))
    return {"tasks": tasks, "processes": processes}


# --- "예약 작업" 목록: 저장소 소속 작업만 표시 ---
# Windows 작업 스케줄러 루트 폴더의 작업을 이름을 가리지 않고 모두 긁으면 OneDrive처럼
# 저장소와 무관한 타사 작업까지 섞인다. 그래서 아래 중 하나에 해당하는 작업만 남긴다(허용 목록).
#   1) tray-config.json에 등록된 작업 이름(taskName·services.task·periodicTasks.task·exemptTasks.task)
#   2) 저장소 스크립트가 등록하는 이름(_REPO_TASK_NAMES)이나 silent_sdk-/silent-sdk- 접두사
#   3) Actions(Execute·Arguments·WorkingDirectory)에 저장소 경로나 저장소 이름(silent_sdk)이 있음
_REPO_TASK_NAMES = frozenset({
    "agent-bridge",
    "bw-session-unlock",
    "control-chat-ui worker",
    "happy cli daemon",
    "headless-duckapi",
    "openclaw gateway",
    "pickle-chat worker",
    "remote bridge",
    "remote-bridge",
})
_REPO_TASK_PREFIXES = ("silent_sdk-", "silent-sdk-")
_REPO_PATH_MARKER = "silent_sdk"


def _normalize_task_name(value):
    return " ".join(str(value or "").split()).lower()


def _repo_task_names(config_path=None):
    """tray-config.json에 등록된 예약 작업 이름(소문자) 모음.

    설정을 못 읽으면 빈 집합을 돌려주고 경로·접두사 기준으로만 거른다.
    """
    path = config_path or _core().DEFAULT_CONFIG_PATH
    try:
        with open(path, encoding="utf-8-sig") as fh:
            cfg = json.load(fh)
    except FileNotFoundError:  # 설정 파일이 없는 기본 상태는 이름 기준 없이 진행
        cfg = {}
    except Exception as exc:  # 설정이 깨졌으면 이름 기준 없이 진행하되 원인은 남긴다
        _log_core_failure("task filter config", exc)
        cfg = {}
    names = set()
    if isinstance(cfg, dict):
        names.add(_normalize_task_name(cfg.get("taskName")))
        for key in ("services", "periodicTasks", "exemptTasks"):
            items = cfg.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict):
                    names.add(_normalize_task_name(item.get("task")))
    names.discard("")
    return names


def _repo_task_roots():
    """저장소 루트 경로 후보. core.HERE(tools/silent-hub)의 두 단계 위가 저장소 루트다."""
    here = str(getattr(_core(), "HERE", "") or "")
    if not here:
        return []
    root = os.path.dirname(os.path.dirname(os.path.normpath(here)))
    return [root] if root else []


def _task_action_text(task):
    """작업 Actions의 Execute·Arguments·WorkingDirectory를 한 문자열로 합친다."""
    actions = task.get("actions")
    if actions is None:
        actions = task.get("action")
    if isinstance(actions, (str, dict)):
        actions = [actions]
    if not isinstance(actions, (list, tuple)):
        return ""
    parts = []
    for action in actions:
        if isinstance(action, dict):
            parts.extend(str(action.get(key) or "") for key in
                         ("execute", "arguments", "workingDirectory", "workingdirectory"))
        else:
            parts.append(str(action or ""))
    return " ".join(parts).replace("\\", "/").lower()


def is_repo_task(task, names=None, roots=None):
    """예약 작업이 이 저장소(silent_sdk·tray-config.json) 소속인지 판정한다."""
    if not isinstance(task, dict):
        return False
    name = _normalize_task_name(task.get("name"))
    if name and (name in _REPO_TASK_NAMES or name in (names or ())
                 or name.startswith(_REPO_TASK_PREFIXES)):
        return True
    text = _task_action_text(task)
    if not text:
        return False
    if _REPO_PATH_MARKER in text:
        return True
    for root in (_repo_task_roots() if roots is None else roots):
        norm = str(root or "").replace("\\", "/").rstrip("/").lower()
        if norm and norm in text:
            return True
    return False


def _repo_overview_tasks(tasks, config_path=None, roots=None):
    """Windows 루트 예약 작업 중 저장소 소속만 골라 화면용 필드만 남긴다."""
    names = _repo_task_names(config_path)
    if roots is None:
        roots = _repo_task_roots()
    kept = []
    for task in tasks:
        if not is_repo_task(task, names=names, roots=roots):
            continue
        item = {
            "name": str(task.get("name") or ""),
            "state": str(task.get("state") or ""),
            "last": str(task.get("last") or ""),
        }
        if "next" in task:
            item["next"] = str(task.get("next") or "")
        if "lastResult" in task:
            item["lastResult"] = normalize_task_result(task.get("lastResult"))
        if "principal" in task:
            item["principal"] = str(task.get("principal") or "")
        kept.append(item)
    return kept


def _refresh_overview_windows():
    """Windows 대시보드 스냅샷: 저장소 소속 루트 예약 작업 + 프로세스 요약."""
    script = (
        "$keep=@('bw-session-unlock','control-chat-ui worker','pickle-chat worker','OpenUltron Server');"
        "$tasks=@(Get-ScheduledTask | Where-Object { $_.TaskPath -eq '\\' } |"
        "ForEach-Object { $info=$_ | Get-ScheduledTaskInfo -ErrorAction SilentlyContinue;"
        "$trig=@($_.Triggers | ForEach-Object { $_.CimClass.CimClassName });"
        "$oneShot=($trig.Count -eq 0 -or @($trig | Where-Object { $_ -ne 'MSFT_TaskTimeTrigger' }).Count -eq 0);"
        "$keepTask=($keep -contains $_.TaskName);"
        "$hide=([string]$_.State -eq 'Ready' -and -not ($info -and $info.NextRunTime) -and $oneShot -and -not $keepTask);"
        "if(-not $hide){ @{name=$_.TaskName;state=[string]$_.State;"
        "last=if($info -and $info.LastRunTime){$info.LastRunTime.ToString('MM-dd HH:mm')}else{''};"
        "next=if($info -and $info.NextRunTime){$info.NextRunTime.ToString('MM-dd HH:mm')}else{''};"
        "lastResult=if($info){[int64]$info.LastTaskResult}else{''};"
        "principal=if($_.Principal -and $_.Principal.UserId){[string]$_.Principal.UserId}else{''};"
        "actions=@($_.Actions | ForEach-Object { [string]$_.Execute + ' ' + [string]$_.Arguments + ' ' + [string]$_.WorkingDirectory })} } });"
        "$kw=" + ps_quote(AGENT_KEYWORD_PATTERN) + ";"
        "$all=@(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue);"
        "$byId=@{};foreach($a in $all){$byId[[int]$a.ProcessId]=[string]$a.Name};"
        "$ports=@{};try{Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | ForEach-Object {"
        "$op=[int]$_.OwningProcess;if($op -gt 0){$ports[$op]=if($ports[$op]){[string]$ports[$op]+','+[string][int]$_.LocalPort}else{[string][int]$_.LocalPort}}}"
        "}catch{};"
        "$now=Get-Date;"
        "$procs=@($all | Where-Object { $_.CommandLine -match $kw } |"
        "ForEach-Object { $owner='';try{$o=Invoke-CimMethod -InputObject $_ -MethodName GetOwner -ErrorAction SilentlyContinue;"
        "if($o -and $o.User){$owner=if($o.Domain){[string]$o.Domain+[char]92+[string]$o.User}else{[string]$o.User}}}catch{};"
        "$ppid=[int]$_.ParentProcessId;"
        "$cpu=0;try{$cpu=[math]::Round((([double]($_.UserModeTime)+[double]($_.KernelModeTime))/10000000.0),1)}catch{};"
        "$up=0;try{if($_.CreationDate){$up=[math]::Max(0,[int](($now-$_.CreationDate).TotalSeconds))}}catch{};"
        "@{name=$_.Name;pid=$_.ProcessId;"
        "mem=[math]::Round($_.WorkingSetSize/1MB);cmd=[string]$_.CommandLine;"
        "parent=[string]$byId[$ppid];parentPid=$ppid;orphan=(-not $byId.ContainsKey($ppid));"
        "sessionId=[int]$_.SessionId;user=$owner;cpuSeconds=$cpu;uptimeSeconds=$up;"
        "started=if($_.CreationDate){$_.CreationDate.ToString('MM-dd HH:mm')}else{''};"
        "ports=if($ports.ContainsKey([int]$_.ProcessId)){[string]$ports[[int]$_.ProcessId]}else{''}} });"
        "@{tasks=$tasks;processes=$procs}|ConvertTo-Json -Depth 4 -Compress")
    data = json.loads(run_ps(script, timeout=30) or "{}")
    for key in ("tasks", "processes"):
        if isinstance(data.get(key), dict):
            data[key] = [data[key]]
        data[key] = data.get(key) or []
    data["tasks"] = _repo_overview_tasks(data["tasks"])
    data["tasks"].sort(key=lambda t: (t["state"] != "Running", t["name"]))
    procs = []
    for proc in data["processes"]:
        if not isinstance(proc, dict):
            continue
        if is_noise_process(proc):
            continue
        cmd = str(proc.pop("cmd", "") or "")
        proc["summary"] = summarize_cmd(cmd)
        if "ports" in proc:
            proc["ports"] = normalize_ports(proc.get("ports"))
        if "sessionId" in proc:
            try:
                proc["sessionId"] = int(proc["sessionId"])
            except (TypeError, ValueError):
                proc.pop("sessionId", None)
        if "orphan" in proc:
            proc["orphan"] = bool(proc["orphan"])
        proc["mem"] = int(proc.get("mem") or 0)
        procs.append(proc)
    data["processes"] = procs
    data["processes"].sort(key=lambda x: -x["mem"])
    return data


def refresh_overview():
    if os.name != "nt":
        return _refresh_overview_posix()
    return _refresh_overview_windows()


def _store_overview(fresh, gen):
    # 더 새로 시작한 조회 결과가 이미 저장됐으면 그보다 오래된 조회 결과로 덮지 않는다
    with _lock:
        if gen < _overview["stored_gen"]:
            return _overview["data"]
        # 조회가 일시 실패해 빈 목록이 오면 이전 목록을 유지한다 (깜빡임 방지)
        old = _overview["data"]
        if old.get("tasks") and not fresh.get("tasks"):
            fresh["tasks"] = old["tasks"]
        if old.get("processes") and not fresh.get("processes"):
            fresh["processes"] = old["processes"]
        _overview["data"] = fresh
        _overview["at"] = time.monotonic()
        _overview["stored_gen"] = gen
        _overview["error"] = ""
    return fresh


def overview(force=False, max_age=None):
    """대시보드 스냅샷. force=True면 캐시를 기다리지 않고 지금 다시 조회한다.

    force=True는 [R] 같은 명시적 새로고침에서만 쓴다. 일반 폴링(force=False)은
    캐시를 바로 돌려주고, max_age(기본 10초) 넘게 오래됐을 때만 백그라운드로 갱신하므로
    응답을 늦추지 않는다. 탭별 허용 나이는 core_refresh.view_overview_max_age가 정한다.
    """
    if force:
        with _lock:
            gen = _overview["gen"] + 1
            _overview["gen"] = gen
        try:
            fresh = refresh_overview()
        except Exception as exc:
            summary = _log_core_failure("overview refresh", exc)
            with _lock:
                _overview["at"] = time.monotonic()
                _overview["error"] = summary
                return _overview["data"]
        return _store_overview(fresh, gen)
    try:
        limit = 10.0 if max_age is None else float(max_age)
    except (TypeError, ValueError):
        limit = 10.0
    now = time.monotonic()
    with _lock:
        stale = now - _overview["at"] > limit
        spawn = stale and not _overview["refreshing"]
        if spawn:
            _overview["refreshing"] = True
            gen = _overview["gen"] + 1
            _overview["gen"] = gen
        data = _overview["data"]
    if spawn:
        def work():
            try:
                _store_overview(refresh_overview(), gen)
            except Exception as exc:
                summary = _log_core_failure("overview refresh", exc)
                with _lock:
                    _overview["at"] = time.monotonic()
                    _overview["error"] = summary
            finally:
                with _lock:
                    _overview["refreshing"] = False
        threading.Thread(target=work, daemon=True).start()
    return data


def overview_stale(max_age=None):
    """overview 캐시가 max_age(기본 10초)보다 오래됐는지(또는 아직 없음)."""
    try:
        limit = 10.0 if max_age is None else float(max_age)
    except (TypeError, ValueError):
        limit = 10.0
    with _lock:
        return _overview["at"] <= 0 or (time.monotonic() - _overview["at"]) > limit


def build_status(config_path, force=False, base_dir=None, include_overview=True,
                 overview_max_age=None):
    now = time.monotonic()
    with _lock:
        if not force and _cache["data"] and now - _cache["at"] < CACHE_SECONDS:
            return _cache["data"]
    services = _core().load_config(config_path)
    # 샌드박스는 services(트레이 메뉴·감독 대상)에 넣지 않고 별도 키로만 싣는다.
    # 프로세스·작업 상태 조회는 서비스와 같은 한 번의 조회에 얹는다.
    sandbox_svcs = [{"process": name, "task": _core().SANDBOX_TASK}
                    for name in _core().SANDBOX_PROCESSES]
    watched = services + sandbox_svcs
    status_errors = []
    try:
        procs = _core().list_processes([s["process"] for s in watched if s["process"]])
        if os.name == "nt" and any(not p.get("cmd") for p in procs):
            # 세션 0에서는 사용자 프로세스 명령줄을 못 읽어 CIM으로 보완한다
            cim, _ = query_system(watched)
            by_pid = {p["pid"]: p for p in cim}
            for p in procs:
                if not p.get("cmd") and p["pid"] in by_pid:
                    p["cmd"] = by_pid[p["pid"]].get("cmd", "")
        tasks = task_states(watched)
    except Exception as exc:
        primary_error = _log_core_failure("status process/task query", exc)
        status_errors.append({"source": "status", "error": primary_error})
        if os.name == "nt":
            try:
                procs, tasks = query_system(watched)
            except Exception as fallback_exc:
                fallback_error = _log_core_failure("status fallback query", fallback_exc)
                status_errors.append({"source": "status_fallback", "error": fallback_error})
                procs, tasks = [], {}
        else:
            procs, tasks = [], {}
    out = []
    for svc in services:
        matches = find_matches(svc, procs)
        has_port = svc["port"] > 0
        port_ready = port_ok(svc["port"]) if has_port else True
        state_key = svc["task"] if os.name == "nt" else svc.get("unit", "")
        task_running = tasks.get(state_key) == "Running"
        alive = ((port_ready or bool(matches) or task_running)
                 if has_port else (bool(matches) or task_running))
        out.append({
            "name": svc["name"],
            "alive": alive,
            "port": svc["port"],
            "portOk": port_ready if alive else False,
            "task": svc["task"],
            "taskState": tasks.get(state_key, "") if state_key else "",
            "expectedOff": (not alive and tasks.get(state_key) == "Disabled"),
            "pids": [m["pid"] for m in matches],
            "dependsOn": svc.get("dependsOn", ""),
        })
    # 상위 서비스가 설정에 있고 꺼져 있으면, 자식 프로세스가 살아 있어도 정상이 아니다.
    by_name = {s["name"]: s for s in out}
    for svc in out:
        dep = svc.get("dependsOn") or ""
        parent = by_name.get(dep)
        svc["dependencyDown"] = bool(dep and parent is not None and not parent.get("alive"))
    with _lock:
        task_error = str(_tasks.get("error") or "")
    if task_error:
        status_errors.append({"source": "tasks", "error": task_error})
    overview_data = overview(force=include_overview, max_age=overview_max_age)  # include_overview=True([R])면 지금 다시 조회한다
    with _lock:
        overview_error = str(_overview.get("error") or "")
    if overview_error:
        status_errors.append({"source": "overview", "error": overview_error})
    ssh_data = read_ssh_status(config_path, base_dir=base_dir)
    if ssh_data.get("error"):
        status_errors.append({"source": "ssh", "error": str(ssh_data["error"])})
    # 오류 표시 정본(core_errors)에 기록된 다른 실패도 같은 목록으로 합친다.
    # 이미 위에서 상태 필드로 옮긴 항목(source 또는 같은 요약)은 중복해 넣지 않는다.
    seen_sources = {str(item.get("source") or "") for item in status_errors}
    seen_errors = {str(item.get("error") or "") for item in status_errors}
    for item in canonical_errors():
        if item["source"] in seen_sources or item["error"] in seen_errors:
            continue
        status_errors.append(item)
        seen_sources.add(item["source"])
        seen_errors.add(item["error"])
    data = {
        "appName": _core().load_meta(config_path)["appName"],
        "version": _core().get_version(base_dir or _core().HERE),
        "services": out,
        "sandbox": _core().sandbox_entry(
            procs, tasks.get(_core().SANDBOX_TASK, "")),
        "overview": overview_data,
        "ssh": ssh_data,
        "at": int(time.time()),
        "errors": status_errors,
    }
    with _lock:
        _cache["at"] = now
        _cache["data"] = data
    return data
