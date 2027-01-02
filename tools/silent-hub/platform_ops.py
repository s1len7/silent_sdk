# silent-log-exception: OS 어댑터 진단은 print 대신 표준 에러로 남긴다
"""크로스플랫폼 OS 어댑터 (silent-hub 단일 정본).

- 프로세스 생존·명령줄·리스닝 포트 조회는 `psutil`이 있으면 우선 사용하고,
  없으면 OS 기본 명령으로 안전하게 폴백한다 (`iter_processes`, `find_listening_ports`,
  `has_psutil`).
- 시스템 리소스(CPU·RAM·디스크·가동시간)는 `get_system_resources()` 한 곳에서 읽는다
  (TUI·웹 Nexus SYS 패널, `/api/resources` 공용).
- 예약 작업(서비스) 조회·시작·중지는 OS별 얇은 어댑터로 분리한다.
  `get_platform_adapter(os_name=None)`가 `os.name`(`nt`/`darwin`/`posix`)에 맞는
  어댑터를 고른다 (`name`, `list_scheduled_tasks()`, `start_task(name)`, `stop_task(name)`).

공통 인터페이스: WindowsAdapter(`schtasks`/PowerShell) · MacOSAdapter(`launchctl`) ·
LinuxAdapter(`systemctl --user` + `crontab`).
"""
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser

try:  # 선택 의존성: requirements-hub.txt (없어도 OS 명령 폴백으로 동작)
    import psutil  # type: ignore
except Exception:  # pragma: no cover - 설치 여부는 실행 환경마다 다르다
    psutil = None

HERE = os.path.dirname(os.path.abspath(__file__))


def _psutil_module():
    """현재 사용할 psutil 모듈(없으면 None). 테스트에서 이 함수를 패치해 부재를 흉내 낸다."""
    return psutil


def has_psutil():
    """psutil을 쓸 수 있는지 여부."""
    return _psutil_module() is not None


def _load_core():
    """core 모듈을 늦게 불러온다 (core.py가 이 모듈을 import하므로 순환 import 방지)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import core  # noqa: PLC0415
    return core


def _run_capture(cmd, timeout=10):
    """명령을 실행해 (returncode, stdout, stderr)를 돌려준다. 실행 실패도 같은 모양으로 돌려준다."""
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=timeout,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return 127, "", str(exc)
    return res.returncode, res.stdout or "", res.stderr or ""


def _run(cmd, timeout=10):
    """성공(returncode 0)했을 때만 stdout을 돌려주고, 아니면 빈 문자열을 돌려준다."""
    rc, out, _err = _run_capture(cmd, timeout=timeout)
    return out if rc == 0 else ""


def _run_ps(script, timeout=30):
    """PowerShell 스크립트를 core.run_ps로 실행한다 (Windows 전용 경로 위임)."""
    return _load_core().run_ps(script, timeout=timeout)


def _ps_quote(value):
    """PowerShell 작은따옴표 문자열 리터럴로 감싼다."""
    return "'" + str(value).replace("'", "''") + "'"


def _json_or_none(text):
    """JSON 문자열을 파싱한다. 비었거나 깨졌으면 None."""
    if not text or not str(text).strip():
        return None
    try:
        return json.loads(text)
    except (ValueError, TypeError):
        return None


# --- OS 분류·도우미 실행 (플랫폼 공통 단일 정본) ---


class PlatformUnsupportedError(OSError):
    """이 OS에는 해당 도우미가 없다는 명확한 오류(임포트·메뉴 렌더를 깨지 않는다)."""


def platform_key(platform_name=None):
    """플랫폼 이름을 `windows`/`macos`/`linux`/`unsupported`로 정규화한다.

    `os.name`은 macOS에서도 `posix`라서 darwin 구분은 `sys.platform`으로 한다.
    인자로 `nt`/`darwin`/`posix` 같은 이름을 직접 넘길 수도 있다.
    """
    if platform_name is not None:
        key = str(platform_name).strip().lower()
        if key in ("nt", "windows", "win32"):
            return "windows"
        if key in ("darwin", "macos", "mac", "osx"):
            return "macos"
        if key in ("posix", "linux", "linux2", "freebsd", "openbsd", "netbsd"):
            return "linux"
        return "unsupported"
    if os.name == "nt":
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    if sys.platform.startswith("linux"):
        return "linux"
    return "unsupported"


def resolve_powershell():
    """사용할 PowerShell 실행 파일 경로. Windows는 powershell(.exe), POSIX는 pwsh."""
    if os.name == "nt":
        return (shutil.which("powershell.exe") or shutil.which("powershell")
                or shutil.which("pwsh"))
    return shutil.which("pwsh")


def run_powershell(script, timeout=30):
    """PowerShell 스크립트를 OS 공통으로 실행한다(없으면 명확한 오류)."""
    exe = resolve_powershell()
    if not exe:
        raise PlatformUnsupportedError(
            "PowerShell is not available on this OS; install pwsh (PowerShell 7) "
            "or use the native platform adapter")
    kwargs = {
        "capture_output": True,
        "text": True,
        "errors": "replace",
        "timeout": timeout,
    }
    if os.name == "nt":
        kwargs["creationflags"] = 0x08000000
    res = subprocess.run(
        [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", str(script)],
        **kwargs,
    )
    if res.returncode != 0:
        detail = (res.stderr or res.stdout or "").strip()[:400]
        raise RuntimeError(detail or "PowerShell command failed")
    return (res.stdout or "").strip()


def terminate_process(pid, force=True):
    """프로세스를 종료한다. Windows는 taskkill, POSIX는 SIGTERM/SIGKILL."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0 or pid == os.getpid():
        return False
    if os.name == "nt":
        cmd = ["taskkill", "/PID", str(pid), "/T"]
        if force:
            cmd.append("/F")
        rc, _out, _err = _run_capture(cmd, timeout=10)
        return rc == 0
    import signal  # noqa: PLC0415
    try:
        os.kill(pid, signal.SIGKILL if force else signal.SIGTERM)
        return True
    except OSError:  # 이미 종료됐거나 권한이 없으면 False
        return False


# --- 프로세스·리스닝 포트 공통 조회 (psutil 우선, 미설치 시 OS 명령 폴백) ---


def _iter_processes_psutil(ps):
    """psutil로 전 프로세스의 {pid, name, cmd}를 순회한다."""
    for item in ps.process_iter(["pid", "name", "cmdline"], ad_value=""):
        info = getattr(item, "info", item)  # psutil은 Process.info 딕셔너리를 채워 준다
        if not isinstance(info, dict):
            info = {"pid": getattr(info, "pid", 0), "name": getattr(info, "name", ""),
                    "cmdline": getattr(info, "cmdline", "")}
        cmd = info.get("cmdline")
        if isinstance(cmd, (list, tuple)):
            cmd = " ".join(str(part) for part in cmd)
        yield {
            "pid": int(info.get("pid") or 0),
            "name": str(info.get("name") or ""),
            "cmd": str(cmd or ""),
        }


def _iter_processes_windows():
    """psutil이 없을 때 Windows에서 PowerShell CIM으로 프로세스 목록을 읽는다."""
    script = (
        "$p=@(Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | "
        "ForEach-Object { @{pid=[int]$_.ProcessId;name=[string]$_.Name;"
        "cmd=[string]$_.CommandLine} });"
        "ConvertTo-Json -InputObject $p -Depth 3 -Compress"
    )
    data = _json_or_none(_run_ps(script))
    if isinstance(data, dict):
        data = [data]
    for item in data or []:
        if not isinstance(item, dict):
            continue
        yield {
            "pid": int(item.get("pid") or 0),
            "name": str(item.get("name") or ""),
            "cmd": str(item.get("cmd") or ""),
        }


def _iter_processes_posix():
    """psutil이 없을 때 POSIX 계열에서 `ps` 출력을 파싱한다."""
    out = _run(["ps", "-eo", "pid=,comm=,args="])
    for line in out.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) < 2 or not parts[0].isdigit():
            continue
        name = os.path.basename(parts[1])
        cmd = parts[2] if len(parts) > 2 else parts[1]
        yield {"pid": int(parts[0]), "name": name, "cmd": cmd}


def iter_processes():
    """현재 보이는 모든 프로세스를 {pid, name, cmd} 딕셔너리로 하나씩 돌려준다.

    psutil이 있으면 우선 쓰고, 없으면 OS 명령(`ps` 또는 PowerShell CIM)으로 폴백한다.
    """
    ps = _psutil_module()
    if ps is not None:
        yield from _iter_processes_psutil(ps)
        return
    if os.name == "nt":
        yield from _iter_processes_windows()
    else:
        yield from _iter_processes_posix()


def _port_from_addr(text):
    """`127.0.0.1:8777`·`[::]:22`·`*:22` 같은 주소에서 포트만 꺼낸다."""
    text = str(text or "").strip()
    if ":" not in text:
        return 0
    port = text.rsplit(":", 1)[1].strip()
    return int(port) if port.isdigit() else 0


def _parse_windows_netstat(text):
    """`netstat -ano -p tcp` 출력에서 LISTENING 로컬 포트를 모은다."""
    ports = set()
    for line in (text or "").splitlines():
        cols = line.split()
        if len(cols) < 4 or cols[0].upper() != "TCP":
            continue
        if cols[3].upper() != "LISTENING":
            continue
        port = _port_from_addr(cols[1])
        if port:
            ports.add(port)
    return ports


def _parse_ss(text):
    """`ss -ltnH` 출력에서 리스닝 로컬 포트를 모은다."""
    ports = set()
    for line in (text or "").splitlines():
        cols = line.split()
        if len(cols) < 4:
            continue
        port = _port_from_addr(cols[3])
        if port:
            ports.add(port)
    return ports


def _parse_lsof(text):
    """`lsof -nP -iTCP -sTCP:LISTEN -Fn` 출력에서 리스닝 포트를 모은다."""
    ports = set()
    for line in (text or "").splitlines():
        if not line.startswith("n"):
            continue
        addr = line[1:].split("->", 1)[0]
        port = _port_from_addr(addr)
        if port:
            ports.add(port)
    return ports


def _parse_posix_netstat(text):
    """`netstat -an` 출력(BSD·GNU 공통)에서 LISTEN 로컬 포트를 모은다."""
    ports = set()
    for line in (text or "").splitlines():
        cols = line.split()
        if len(cols) < 4 or "LISTEN" not in line.upper():
            continue
        local = cols[3]
        if ":" in local:
            port = _port_from_addr(local)
        else:  # BSD netstat은 127.0.0.1.8777 처럼 점으로 포트를 붙인다
            tail = local.rsplit(".", 1)[-1]
            port = int(tail) if tail.isdigit() else 0
        if port:
            ports.add(port)
    return ports


def _find_listening_ports_os():
    """psutil 없이 OS 기본 명령으로 리스닝 포트를 찾는다."""
    if os.name == "nt":
        return _parse_windows_netstat(_run(["netstat", "-ano", "-p", "tcp"]))
    ss = shutil.which("ss")
    if ss:
        ports = _parse_ss(_run([ss, "-ltnH"]))
        if ports:
            return ports
    lsof = shutil.which("lsof")
    if lsof:
        ports = _parse_lsof(_run([lsof, "-nP", "-iTCP", "-sTCP:LISTEN", "-Fn"]))
        if ports:
            return ports
    return _parse_posix_netstat(_run(["netstat", "-an"]))


def find_listening_ports():
    """이 컴퓨터가 TCP로 리스닝 중인 포트 번호를 오름차순 리스트로 돌려준다."""
    ps = _psutil_module()
    if ps is not None:
        try:
            conns = ps.net_connections(kind="tcp")
        except Exception:  # 권한 부족 등은 OS 명령 폴백으로 넘긴다
            conns = None
        if conns is not None:
            ports = set()
            for conn in conns:
                laddr = getattr(conn, "laddr", None)
                if not laddr:
                    continue
                status = getattr(conn, "status", "")
                if status and status != ps.CONN_LISTEN:
                    continue
                port = int(getattr(laddr, "port", 0) or 0)
                if port > 0:
                    ports.add(port)
            return sorted(ports)
    return sorted(_find_listening_ports_os())


# --- OS별 예약 작업 어댑터 ---


class WindowsAdapter:
    """Windows 작업 스케줄러 어댑터 — 기존 PowerShell(`core.run_ps`)로 위임한다."""

    name = "windows"

    def list_scheduled_tasks(self):
        script = (
            "$tasks=@(Get-ScheduledTask -ErrorAction SilentlyContinue | ForEach-Object { "
            "@{name=[string]$_.TaskName;state=[string]$_.State;path=[string]$_.TaskPath} });"
            "ConvertTo-Json -InputObject $tasks -Depth 3 -Compress"
        )
        data = _json_or_none(_run_ps(script))
        if isinstance(data, dict):
            data = [data]
        tasks = []
        for item in data or []:
            if not isinstance(item, dict):
                continue
            tasks.append({
                "name": str(item.get("name") or ""),
                "state": str(item.get("state") or ""),
                "path": str(item.get("path") or "\\"),
            })
        return tasks

    def start_task(self, name):
        # core.start_service와 같은 규칙: Disabled면 잠시 켜서 시작하고 원래대로 되돌린다
        script = (
            "$t=Get-ScheduledTask -TaskName %s -ErrorAction Stop;"
            "if([string]$t.State -eq 'Running'){'already-running';return};"
            "$wasDisabled=-not $t.Settings.Enabled;"
            "if($wasDisabled){Enable-ScheduledTask -TaskName %s|Out-Null};"
            "try{Start-ScheduledTask -TaskName %s -ErrorAction Stop;'started'}"
            "finally{if($wasDisabled){Disable-ScheduledTask -TaskName %s|Out-Null}}"
            % ((_ps_quote(name),) * 4)
        )
        return _run_ps(script).strip()

    def stop_task(self, name):
        script = (
            "Stop-ScheduledTask -TaskName %s -ErrorAction SilentlyContinue; 'stopped'"
            % _ps_quote(name)
        )
        return _run_ps(script).strip()


def _read_plist_label(path):
    """LaunchAgent plist에서 Label을 읽는다. 실패하면 빈 문자열."""
    try:
        with open(path, "rb") as fh:
            data = plistlib.load(fh)
    except Exception:
        return ""
    if isinstance(data, dict):
        return str(data.get("Label") or "").strip()
    return ""


class MacOSAdapter:
    """macOS launchd(LaunchAgents) 어댑터 — `launchctl list`/`bootstrap`/`bootout`."""

    name = "macos"

    def __init__(self, launch_agents_dir=None, uid=None):
        self.launch_agents_dir = launch_agents_dir or os.path.expanduser(
            "~/Library/LaunchAgents")
        self.uid = os.getuid() if uid is None else int(uid)

    def _plist_paths(self):
        """`~/Library/LaunchAgents/*.plist`의 Label → 경로 표."""
        try:
            entries = sorted(os.listdir(self.launch_agents_dir))
        except OSError:
            return {}
        paths = {}
        for entry in entries:
            if not entry.endswith(".plist"):
                continue
            path = os.path.join(self.launch_agents_dir, entry)
            label = _read_plist_label(path) or entry[:-len(".plist")]
            paths[label] = path
        return paths

    def list_scheduled_tasks(self):
        plists = self._plist_paths()
        listed = {}
        rc, out, _err = _run_capture(["launchctl", "list"])
        if rc == 0:
            for line in out.splitlines():
                cols = line.split("\t")
                if len(cols) < 3:
                    cols = line.split()
                    if len(cols) < 3:
                        continue
                pid_text, status_text, label = (
                    cols[0].strip(), cols[1].strip(), cols[2].strip())
                if label == "Label" or not label:
                    continue
                pid = int(pid_text) if pid_text.isdigit() else 0
                try:
                    last_exit = int(status_text)
                except ValueError:
                    last_exit = None
                listed[label] = {
                    "name": label,
                    "state": "Running" if pid > 0 else "Loaded",
                    "pid": pid,
                    "lastExit": last_exit,
                    "plist": plists.get(label, ""),
                }
        tasks = []
        for label in sorted(set(listed) | set(plists)):
            if label in listed:
                tasks.append(listed[label])
            else:
                tasks.append({
                    "name": label,
                    "state": "Unloaded",
                    "pid": 0,
                    "lastExit": None,
                    "plist": plists[label],
                })
        return tasks

    def start_task(self, name):
        plist = self._plist_paths().get(name)
        if not plist:
            raise RuntimeError(
                f"launchd plist not found for {name!r} in {self.launch_agents_dir}")
        rc, out, err = _run_capture(["launchctl", "bootstrap", f"gui/{self.uid}", plist])
        if rc == 0:
            return "started"
        detail = (err or out or "").strip()
        low = detail.lower()
        if "already" in low or "service already loaded" in low:
            rc_k, out_k, err_k = _run_capture(
                ["launchctl", "kickstart", f"gui/{self.uid}/{name}"])
            if rc_k == 0:
                return "started"
            raise RuntimeError((err_k or out_k).strip()[:400] or detail)
        # bootstrap을 지원하지 않는 구형 macOS는 load로 폴백
        rc2, out2, err2 = _run_capture(["launchctl", "load", "-w", plist])
        if rc2 == 0:
            return "started"
        raise RuntimeError((detail or err2 or out2).strip()[:400] or "launchctl start failed")

    def stop_task(self, name):
        plist = self._plist_paths().get(name)
        rc, out, err = _run_capture(["launchctl", "bootout", f"gui/{self.uid}/{name}"])
        if rc == 0:
            return "stopped"
        detail = (err or out or "").strip()
        low = detail.lower()
        if "could not find service" in low or "no such process" in low or "not loaded" in low:
            return "already-stopped"
        if plist:
            rc2, out2, err2 = _run_capture(["launchctl", "unload", "-w", plist])
            if rc2 == 0:
                return "stopped"
            detail = detail or (err2 or out2).strip()
        raise RuntimeError(detail[:400] or "launchctl stop failed")


def _linux_state(active):
    """systemd ActiveState를 다른 OS 어댑터와 같은 상태 표기로 바꾼다."""
    active = str(active or "").strip().lower()
    if active == "active":
        return "Running"
    if active == "inactive":
        return "Inactive"
    if active == "failed":
        return "Failed"
    if active == "activating":
        return "Starting"
    return active.capitalize() if active else "Unknown"


class LinuxAdapter:
    """Linux systemd --user + crontab 어댑터."""

    name = "linux"

    def list_scheduled_tasks(self):
        tasks = []
        tasks.extend(self._list_services())
        tasks.extend(self._list_timers())
        tasks.extend(self._list_cron())
        return tasks

    def _list_services(self):
        rc, out, _err = _run_capture(
            ["systemctl", "--user", "list-units", "--type=service", "--all", "--output=json"])
        data = _json_or_none(out) if rc == 0 else None
        if isinstance(data, list):
            tasks = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                unit = str(item.get("unit") or "").strip()
                if not unit:
                    continue
                active = str(item.get("active") or "").strip().lower()
                tasks.append({
                    "name": unit,
                    "state": _linux_state(active),
                    "kind": "service",
                    "load": str(item.get("load") or ""),
                    "active": active,
                    "sub": str(item.get("sub") or ""),
                    "description": str(item.get("description") or ""),
                })
            return tasks
        # 구형 systemd(--output=json 미지원)는 텍스트 출력을 파싱한다
        rc2, out2, _err2 = _run_capture(
            ["systemctl", "--user", "list-units", "--type=service", "--all",
             "--no-legend", "--plain"])
        tasks = []
        if rc2 != 0:
            return tasks
        for line in out2.splitlines():
            cols = line.replace("●", " ").split(None, 4)
            if len(cols) < 4 or not cols[0].endswith(".service"):
                continue
            unit, load, active, sub = cols[:4]
            tasks.append({
                "name": unit,
                "state": _linux_state(active),
                "kind": "service",
                "load": load,
                "active": active.lower(),
                "sub": sub,
                "description": cols[4] if len(cols) > 4 else "",
            })
        return tasks

    def _list_timers(self):
        rc, out, _err = _run_capture(
            ["systemctl", "--user", "list-timers", "--all", "--output=json"])
        data = _json_or_none(out) if rc == 0 else None
        tasks = []
        if isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    continue
                unit = str(item.get("unit") or "").strip()
                if not unit:
                    continue
                tasks.append({
                    "name": unit,
                    "state": "Timer",
                    "kind": "timer",
                    "activates": str(item.get("activates") or ""),
                    "next": str(item.get("next") or ""),
                    "last": str(item.get("last") or ""),
                })
            return tasks
        rc2, out2, _err2 = _run_capture(
            ["systemctl", "--user", "list-timers", "--all", "--no-legend", "--plain"])
        if rc2 != 0:
            return tasks
        for line in out2.splitlines():
            match = re.search(r"(\S+\.timer)\s+(\S+)", line)
            if not match:
                continue
            tasks.append({
                "name": match.group(1),
                "state": "Timer",
                "kind": "timer",
                "activates": match.group(2),
                "next": "",
                "last": "",
            })
        return tasks

    def _list_cron(self):
        rc, out, _err = _run_capture(["crontab", "-l"])
        if rc != 0:
            return []
        tasks = []
        for raw in out.splitlines():
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            if re.match(r"^[A-Za-z_][A-Za-z0-9_]*\s*=", line):  # MAILTO=... 같은 환경 변수 줄
                continue
            if line.startswith("@"):
                parts = line.split(None, 1)
                schedule = parts[0]
                command = parts[1].strip() if len(parts) > 1 else ""
            else:
                parts = line.split(None, 5)
                if len(parts) < 6:
                    continue
                schedule = " ".join(parts[:5])
                command = parts[5].strip()
            if not command:
                continue
            tasks.append({
                "name": "cron:" + command,
                "state": "Cron",
                "kind": "cron",
                "schedule": schedule,
                "command": command,
            })
        return tasks

    def start_task(self, name):
        self._reject_cron(name)
        rc, out, err = _run_capture(["systemctl", "--user", "start", str(name)])
        if rc != 0:
            raise RuntimeError((err or out).strip()[:400] or f"systemctl start failed: {name}")
        return "started"

    def stop_task(self, name):
        self._reject_cron(name)
        rc, out, err = _run_capture(["systemctl", "--user", "stop", str(name)])
        if rc != 0:
            raise RuntimeError((err or out).strip()[:400] or f"systemctl stop failed: {name}")
        return "stopped"

    @staticmethod
    def _reject_cron(name):
        if str(name).startswith("cron:"):
            raise ValueError("crontab entries cannot be started or stopped from tray")


def get_platform_adapter(os_name=None):
    """현재 OS에 맞는 예약 작업 어댑터를 돌려준다.

    인자를 생략하면 `os.name`이 아니라 `sys.platform`까지 보는 `platform_key()`를
    쓴다(macOS는 `os.name`이 `posix`라서 darwin 구분이 필요하다).
    """
    key = platform_key(os_name) if os_name is not None else platform_key()
    if key == "windows":
        return WindowsAdapter()
    if key == "macos":
        return MacOSAdapter()
    if key == "linux":
        return LinuxAdapter()
    raise PlatformUnsupportedError(
        f"scheduled-task adapter is not available on this platform: {sys.platform!r}")


# --- 웹 위젯 창 열기·포커스 (Windows PowerShell 위젯 실행기의 크로스플랫폼 대응) ---

WIDGET_WINDOW_SIZE = "390,844"
_CHROME_CANDIDATES = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
    "chrome",
    "microsoft-edge",
    "microsoft-edge-stable",
    "brave-browser",
)


def _safe_processes():
    """iter_processes()의 예외를 빈 목록으로 바꾼다(메뉴·재시작을 깨지 않는다)."""
    try:
        yield from iter_processes()
    except Exception:  # 프로세스 조회 실패는 호출자가 빈 목록으로 폴백한다
        return


def _escape_applescript(value):
    """AppleScript 문자열 리터럴 안의 따옴표·역슬래시를 이스케이프한다."""
    return str(value).replace("\\", "\\\\").replace('"', '\\"')


def _focus_window(window, runner=None, key=None):
    """이미 열린 위젯 창을 포커스한다(가능할 때만). 성공 여부를 돌려준다."""
    key = key or platform_key()
    if runner is not None:  # 테스트 주입: (argv) -> (rc, stdout, stderr)
        run_capture = runner
    else:
        run_capture = lambda argv: _run_capture(argv, timeout=10)  # noqa: E731
    if key == "macos":
        app = str((window or {}).get("app") or "").strip()
        if not app or not shutil.which("osascript"):
            return False
        script = f'tell application "{_escape_applescript(app)}" to activate'
        rc, _out, _err = run_capture(["osascript", "-e", script])
        return rc == 0
    if key == "linux":
        wid = str((window or {}).get("id") or "").strip()
        if not wid:
            return False
        wmctrl = shutil.which("wmctrl")
        if wmctrl:
            rc, _out, _err = run_capture([wmctrl, "-ia", wid])
            if rc == 0:
                return True
        xdotool = shutil.which("xdotool")
        if xdotool:
            rc, _out, _err = run_capture([xdotool, "windowactivate", "--sync", wid])
            return rc == 0
    return False


def open_web_widget(url, title_pattern="", match_tab=False, *, width=390, height=844,
                    base_dir=None, platform_name=None, which=None, runner=None,
                    popen=None, finder=None, opener=None):
    """웹 위젯 창(세로 Chrome `--app=`)을 열거나 이미 있으면 포커스한다.

    Windows는 기존 `platform-windows/open-web-widget.ps1`에 그대로 위임한다.
    macOS·Linux는 window_probe 캡션 탐색으로 기존 창을 찾고, 없으면 Chrome 계열
    브라우저를 `--app=<url>`로 띄우며, 브라우저가 없으면 기본 브라우저로 연다.
    모든 외부 실행은 shell=False argv다.
    """
    url = str(url or "").strip()
    if not url:
        return {"ok": False, "opened": "none", "message": "url is required"}
    key = platform_key(platform_name) if platform_name is not None else platform_key()
    here = os.path.abspath(base_dir) if base_dir else HERE
    if key == "windows":
        script = os.path.join(here, "platform-windows", "open-web-widget.ps1")
        if not os.path.isfile(script):
            return {"ok": False, "opened": "none",
                    "message": f"open-web-widget.ps1 not found: {script}"}
        exe = resolve_powershell()
        if not exe:
            return {"ok": False, "opened": "none",
                    "message": "PowerShell is not available on this OS"}
        cmd = [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script,
               "-Url", url, "-TitlePattern", str(title_pattern or url),
               "-Width", str(int(width)), "-Height", str(int(height))]
        if match_tab:
            cmd.append("-MatchTab")
        run = runner or subprocess.run
        kwargs = {"capture_output": True, "text": True, "timeout": 60}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000
        try:
            res = run(cmd, **kwargs)
        except (OSError, subprocess.SubprocessError) as exc:
            return {"ok": False, "opened": "none", "message": str(exc)[:200]}
        rc = int(getattr(res, "returncode", 1))
        out = (getattr(res, "stdout", "") or getattr(res, "stderr", "") or "").strip()
        return {"ok": rc == 0, "opened": "widget" if rc == 0 else "none",
                "message": out[:200]}
    pattern = str(title_pattern or url)
    if finder is not None:
        found = finder(pattern)
    else:
        found = None
        try:
            probe_dir = os.path.join(here, "control-chat-ui")
            if probe_dir not in sys.path:
                sys.path.insert(0, probe_dir)
            import window_probe  # noqa: PLC0415
            found = window_probe.find_window_by_caption(pattern)
        except Exception:  # 캡션 탐색 도우미가 없거나 실패하면 새 창 열기로 폴백
            found = None
    if found:
        focused = _focus_window(found, runner=runner, key=key)
        return {"ok": True, "opened": "focused", "focused": bool(focused), "window": found}
    lookup = which or shutil.which
    browser = None
    for name in _CHROME_CANDIDATES:
        found_bin = lookup(name)
        if found_bin:
            browser = found_bin
            break
    if browser:
        spawn = popen or subprocess.Popen
        try:
            proc = spawn(
                [browser, f"--app={url}", f"--window-size={int(width)},{int(height)}"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
        except OSError as exc:
            return {"ok": False, "opened": "none", "message": str(exc)[:200]}
        return {"ok": True, "opened": "app-window", "browser": browser,
                "pid": getattr(proc, "pid", None)}
    open_url = opener or webbrowser.open
    try:
        opened = bool(open_url(url))
    except Exception as exc:  # 기본 브라우저 열기 실패는 안내만 돌려준다
        return {"ok": False, "opened": "none", "message": str(exc)[:200]}
    return {"ok": True, "opened": "browser" if opened else "none",
            "message": "" if opened else "no browser could be opened"}


# --- 트레이 재시작 (Windows restart-hub.ps1 + POSIX tray.py 재기동) ---


def restart_tray(config_path=None, base_dir=None, *, runner=None, popen=None,
                 processes=None):
    """트레이를 다시 시작한다.

    Windows는 기존 `restart-hub.ps1`(예약 작업 재시작)에 그대로 맡긴다.
    POSIX는 실행 중인 `tray.py`(pystray)를 종료하고 새로 띄운다. 찾지 못하면
    명확한 안내를 결과에 담아 돌려준다(예외로 메뉴·HTTP 핸들러를 깨지 않는다).
    """
    here = os.path.abspath(base_dir) if base_dir else HERE
    config_path = os.path.abspath(config_path) if config_path else os.path.join(
        here, "tray-config.json")
    if os.name == "nt":
        script = os.path.join(here, "restart-hub.ps1")
        if not os.path.isfile(script):
            return {"ok": False, "restarted": False,
                    "message": f"restart-hub.ps1 not found: {script}"}
        exe = resolve_powershell()
        if not exe:
            return {"ok": False, "restarted": False,
                    "message": "PowerShell is not available on this OS"}
        cmd = [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script]
        run = runner or subprocess.run
        # restart-hub.ps1 waits for the old tray to exit (up to ~20s), relaunches,
        # then polls the monitor endpoint for up to 45s.
        kwargs = {"capture_output": True, "text": True, "timeout": 120}
        if os.name == "nt":
            kwargs["creationflags"] = 0x08000000
        try:
            res = run(cmd, **kwargs)
        except (OSError, subprocess.SubprocessError) as exc:
            return {"ok": False, "restarted": False, "message": str(exc)[:200]}
        rc = int(getattr(res, "returncode", 1))
        out = (getattr(res, "stdout", "") or getattr(res, "stderr", "") or "").strip()
        return {"ok": rc == 0, "restarted": rc == 0, "message": out[:200]}
    tray_script = os.path.join(here, "tray.py")
    if not os.path.isfile(tray_script):
        return {"ok": False, "restarted": False,
                "message": f"tray.py not found: {tray_script}"}
    procs = list(processes) if processes is not None else list(_safe_processes())
    pids = []
    for proc in procs:
        cmd = str(proc.get("cmd") or "")
        name = os.path.basename(str(proc.get("name") or ""))
        if "tray.py" not in cmd and name != "tray.py":
            continue
        pid = int(proc.get("pid") or 0)
        if pid > 0 and pid != os.getpid():
            pids.append(pid)
    if not pids:
        return {"ok": False, "restarted": False, "pids": [],
                "message": "no running tray.py process found; start it manually"}
    for pid in pids:
        terminate_process(pid)
    spawn = popen or subprocess.Popen
    kwargs = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name != "nt":
        kwargs["start_new_session"] = True
    try:
        proc = spawn([sys.executable, tray_script, "--config", config_path], **kwargs)
    except OSError as exc:
        return {"ok": False, "restarted": False, "pids": pids,
                "message": f"failed to start tray: {exc}"[:200]}
    return {"ok": True, "restarted": True, "pids": pids,
            "pid": getattr(proc, "pid", None), "message": "tray restarted"}

# ---------------------------------------------------------------------------
# 시스템 리소스(CPU·RAM·디스크·가동시간) 조회 단일 정본
# TUI Nexus SYS 패널, 웹 Nexus(/api/frame), GET /api/resources가 모두 이 함수를 쓴다.
# Windows·macOS·Linux 공통: psutil이 있으면 우선 사용, 없으면 OS 제공 정보로 폴백.
# ---------------------------------------------------------------------------
SYSTEM_RESOURCE_KEYS = ("cpu_pct", "ram_pct", "ram_used_gb", "ram_total_gb",
                        "disk_pct", "disk_used_gb", "disk_total_gb", "uptime_s", "source")


def _empty_system_resources(source="stdlib"):
    return {"cpu_pct": None, "ram_pct": None, "ram_used_gb": None, "ram_total_gb": None,
            "disk_pct": None, "disk_used_gb": None, "disk_total_gb": None,
            "uptime_s": None, "source": source}


def _sys_pct(value):
    if value is None:
        return None
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    return round(max(0.0, min(100.0, v)), 1)


def _sys_gb(num_bytes):
    if num_bytes is None:
        return None
    try:
        return round(float(num_bytes) / (1024 ** 3), 1)
    except (TypeError, ValueError):
        return None


def _sys_disk_target(base_dir=None):
    """용량을 잴 경로: base_dir가 있는 폴더면 그곳, 아니면 루트(Windows는 현재 드라이브 루트)."""
    if base_dir:
        try:
            path = os.path.abspath(str(base_dir))
            if os.path.exists(path):
                return path
        except (OSError, ValueError):
            pass
    try:
        return os.path.abspath(os.sep)
    except (OSError, ValueError):
        return os.sep


def _read_proc_stat_cpu_pct(sample_gap=0.05):
    """/proc/stat의 두 샘플 차이로 CPU 사용률(%)을 계산한다 (Linux 폴백)."""
    def sample():
        try:
            with open("/proc/stat", "r", encoding="ascii", errors="replace") as fh:
                line = ""
                for row in fh:
                    if row.startswith("cpu "):
                        line = row
                        break
        except OSError:
            return None
        try:
            nums = [int(x) for x in line.split()[1:]] if line else []
        except ValueError:
            return None
        if len(nums) < 4:
            return None
        idle = nums[3] + (nums[4] if len(nums) > 4 else 0)  # idle + iowait
        return sum(nums), idle

    first = sample()
    if not first:
        return None
    time.sleep(sample_gap)
    second = sample()
    if not second:
        return None
    total_d = second[0] - first[0]
    idle_d = second[1] - first[1]
    if total_d <= 0:
        return None
    return (1.0 - (idle_d / float(total_d))) * 100.0


def _read_proc_meminfo():
    """/proc/meminfo → (전체 바이트, 사용 바이트). 읽을 수 없으면 None (Linux 폴백)."""
    info = {}
    try:
        with open("/proc/meminfo", "r", encoding="ascii", errors="replace") as fh:
            for row in fh:
                key, _, rest = row.partition(":")
                parts = rest.split()
                if not parts:
                    continue
                try:
                    info[key.strip()] = int(parts[0])
                except ValueError:
                    continue
    except OSError:
        return None
    total_kb = info.get("MemTotal")
    if not total_kb:
        return None
    available_kb = info.get("MemAvailable")
    if available_kb is None:
        available_kb = (info.get("MemFree", 0) + info.get("Buffers", 0)
                        + info.get("Cached", 0))
    used_kb = max(0, total_kb - available_kb)
    return total_kb * 1024, used_kb * 1024


def _read_proc_uptime():
    """/proc/uptime 첫 값(초) → int. 읽을 수 없으면 None (Linux 폴백)."""
    try:
        with open("/proc/uptime", "r", encoding="ascii", errors="replace") as fh:
            first = fh.read().split()
        return max(0, int(float(first[0])))
    except (OSError, ValueError, IndexError):
        return None


def _shutil_disk_usage(path):
    """shutil.disk_usage 공용 폴백 → (total, used, pct) 또는 (None, None, None)."""
    try:
        usage = shutil.disk_usage(path)
        total = float(usage.total)
        used = float(usage.used)
        return total, used, ((used / total) * 100.0 if total else None)
    except Exception:
        return None, None, None


# psutil cpu_percent(interval=None)는 직전 호출 이후 사용률을 블로킹 없이 돌려준다.
# 첫 호출은 기준점만 잡는 의미 없는 값(0.0)이라 버리고(prime), 이후 샘플부터 쓴다.
_cpu_sample_lock = threading.Lock()
_cpu_sample = {"module": None, "primed": False}


def _cpu_percent_nonblocking(ps):
    with _cpu_sample_lock:
        if _cpu_sample["module"] is not ps:
            _cpu_sample["module"] = ps
            _cpu_sample["primed"] = False
        value = ps.cpu_percent(interval=None)
        if not _cpu_sample["primed"]:
            _cpu_sample["primed"] = True
            return None
        return value


def _system_resources_psutil(ps, disk_path):
    data = _empty_system_resources("psutil")
    try:
        data["cpu_pct"] = _sys_pct(_cpu_percent_nonblocking(ps))
    except Exception:
        pass
    try:
        vm = ps.virtual_memory()
        total = float(vm.total)
        used = float(vm.total - vm.available)
        data["ram_total_gb"] = _sys_gb(total)
        data["ram_used_gb"] = _sys_gb(used)
        data["ram_pct"] = _sys_pct((used / total) * 100.0 if total else None)
    except Exception:
        pass
    try:
        du = ps.disk_usage(disk_path)
        total = float(du.total)
        used = float(du.used)
        data["disk_total_gb"] = _sys_gb(total)
        data["disk_used_gb"] = _sys_gb(used)
        data["disk_pct"] = _sys_pct(du.percent if du.percent is not None
                                    else ((used / total) * 100.0 if total else None))
    except Exception:
        pass
    try:
        data["uptime_s"] = max(0, int(time.time() - ps.boot_time()))
    except Exception:
        pass
    return data


def get_system_resources(base_dir=None):
    """CPU·RAM·디스크·가동시간 단일 정본 조회. 실패한 항목은 None, 예외를 내지 않는다.

    반환 키: cpu_pct·ram_pct·ram_used_gb·ram_total_gb·disk_pct·disk_used_gb·
    disk_total_gb·uptime_s·source("psutil"|"proc"|"stdlib").
    """
    disk_path = _sys_disk_target(base_dir)
    try:
        ps = _psutil_module()
        if ps is not None:
            return _system_resources_psutil(ps, disk_path)

        data = _empty_system_resources("stdlib")
        used_proc = False
        try:
            cpu = _read_proc_stat_cpu_pct()
            if cpu is not None:
                data["cpu_pct"] = _sys_pct(cpu)
                used_proc = True
        except Exception:
            pass
        try:
            mem = _read_proc_meminfo()
            if mem:
                total_b, used_b = mem
                data["ram_total_gb"] = _sys_gb(total_b)
                data["ram_used_gb"] = _sys_gb(used_b)
                data["ram_pct"] = _sys_pct((used_b / total_b) * 100.0 if total_b else None)
                used_proc = True
        except Exception:
            pass
        try:
            uptime = _read_proc_uptime()
            if uptime is not None:
                data["uptime_s"] = uptime
                used_proc = True
        except Exception:
            pass
        total, used, pct = _shutil_disk_usage(disk_path)
        if total is not None:
            data["disk_total_gb"] = _sys_gb(total)
            data["disk_used_gb"] = _sys_gb(used)
            data["disk_pct"] = _sys_pct(pct)
        if used_proc:
            data["source"] = "proc"
        else:
            # macOS·기타: load average로 CPU를 근사한다 (가용할 때만)
            try:
                load1 = os.getloadavg()[0]
                cpus = os.cpu_count() or 1
                data["cpu_pct"] = _sys_pct((load1 / float(cpus)) * 100.0)
            except Exception:
                pass
            data["source"] = "stdlib"
        return data
    except Exception:
        return _empty_system_resources("stdlib")
