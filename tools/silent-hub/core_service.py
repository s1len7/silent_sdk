# 공용 코어 서비스 제어 — 예약 작업 시작/중지, 감독형(launch) 서비스 정지 표시·직접 실행 검증,
# Windows Sandbox 상태·실행(TUI Services 항목, 트레이 메뉴에는 넣지 않는다).
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


# Windows Sandbox는 상시 감독 서비스가 아니라 필요할 때 여는 창이라
# tray-config.json services(트레이 메뉴·감독 대상)에 넣지 않는다. 상태는
# build_status의 별도 sandbox 키로만 싣고, 실행은 로그인 자동 실행과 같은
# 예약 작업 Sandbox(→ tmp\sandbox\open-sandbox.ps1 → sandbox.wsb)를 쓴다.
SANDBOX_NAME = "Windows Sandbox"
SANDBOX_TASK = "Sandbox"
# 실측(2027-01-01 desktop): 실행 중이면 Server·RemoteSession이 뜬다.
# vmmemWindowsSandbox는 .exe 없는 세션 0 프로세스라 목록 조회에 안 잡히고,
# codex-windows-sandbox-service는 별개 제품이라 세지 않는다.
SANDBOX_PROCESSES = (
    "WindowsSandboxServer",
    "WindowsSandboxRemoteSession",
    "WindowsSandboxClient",
    "WindowsSandbox",
)


def sandbox_entry(procs=None, task_state=""):
    """서비스 항목과 같은 모양의 샌드박스 상태 1건(꺼짐은 의도적 꺼짐으로 본다)."""
    wanted = {name.lower() for name in SANDBOX_PROCESSES}
    pids = [p["pid"] for p in procs or []
            if str(p.get("name", "")).lower().removesuffix(".exe") in wanted]
    alive = bool(pids)
    return {
        "name": SANDBOX_NAME,
        "alive": alive,
        "port": 0,
        "portOk": True,
        "task": SANDBOX_TASK,
        "taskState": task_state or "",
        "expectedOff": not alive,
        "pids": pids,
        "sandbox": True,
    }


def _sandbox_launcher_path():
    """로그인 자동 실행 예약 작업이 쓰는 것과 같은 샌드박스 런처(tmp\\sandbox\\open-sandbox.ps1)."""
    return _core()._runtime_tmp_dir() / "sandbox" / "open-sandbox.ps1"


def _launch_sandbox_direct(popen=None):
    """예약 작업 시작이 권한·누락으로 실패할 때 같은 런처로 샌드박스를 직접 연다.

    setup을 관리자 권한으로 실행한 경우 예약 작업 Sandbox의 소유자가 Administrators이고
    일반 권한 사용자에게는 읽기(FR)만 있어 Start-ScheduledTask가 액세스 거부로 실패할 수 있다.
    런처(tmp\\sandbox\\open-sandbox.ps1)는 사용자 권한으로 바로 실행할 수 있다.
    """
    if os.name != "nt":
        raise RuntimeError("Windows Sandbox는 Windows에서만 실행할 수 있습니다.")
    folder = _core()._runtime_tmp_dir() / "sandbox"
    launcher = folder / "open-sandbox.ps1"
    wsb = folder / "sandbox.wsb"
    if launcher.is_file():
        argv = ["conhost.exe", "--headless", "powershell.exe", "-NoProfile",
                "-ExecutionPolicy", "Bypass", "-File", str(launcher)]
    elif wsb.is_file():
        argv = [r"C:\Windows\System32\WindowsSandbox.exe", str(wsb)]
    else:
        raise RuntimeError("샌드박스 런처를 찾을 수 없습니다 (tmp\\sandbox\\open-sandbox.ps1).")
    run = popen or subprocess.Popen
    # headless-ok: user-clicked sandbox launch; conhost --headless keeps the launcher window hidden
    run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=0x08000000)
    return "started"


def start_sandbox(*, popen=None):
    """샌드박스를 연다. 이미 실행 중이면 창을 건드리지 않고 already-running.

    먼저 로그인 자동 실행과 같은 예약 작업 Sandbox로 시작하고, 권한 거부(관리자 소유 작업의
    FR만 가진 경우)·작업 누락 등으로 실패하면 같은 런처 스크립트로 직접 연다.
    """
    core = _core()
    try:
        procs = core.list_processes(list(SANDBOX_PROCESSES))
    except Exception:  # 1차 프로세스 조회 실패는 OS 대체 조회로 폴백(대체도 실패하면 그대로 올라간다)
        procs, _ = core.query_system(
            [{"process": name, "task": SANDBOX_TASK}
             for name in SANDBOX_PROCESSES])
    if sandbox_entry(procs)["alive"]:
        return "already-running"
    target = {"name": SANDBOX_NAME, "task": SANDBOX_TASK, "launch": None}
    task_error = ""
    try:
        res = core.start_service(target)
        if res in ("started", "already-running"):
            return res
        task_error = str(res or "task start returned no result")
    except Exception as exc:
        task_error = str(exc)
    try:
        return _launch_sandbox_direct(popen=popen)
    except Exception as exc:
        raise RuntimeError(
            f"샌드박스 실행 실패: {task_error} / 런처 실행 실패: {exc}") from exc


def _stopped_flag(svc):
    # tray-status.ps1(Invoke-ModuleEnsure)도 같은 저장소 tmp/ 경로를 본다.
    import re
    name = re.sub(r"[^A-Za-z0-9_-]", "_", svc["name"])
    return _core()._runtime_tmp_dir() / ("stopped-%s.flag" % name)


# launch(감독형) 모듈을 직접 띄운 뒤 살아났는지 확인하는 최대 대기 시간. TUI는 배경
# 스레드에서, 웹은 요청 처리 중에 불리므로 몇 초 안으로 짧게 끊는다.
LAUNCH_VERIFY_TIMEOUT_SECONDS = 3.0
LAUNCH_POLL_INTERVAL_SECONDS = 0.1


def _resolve_pythonw():
    """pythonw.exe를 tray-status.ps1(Resolve-PythonExe -Windowed)과 비슷한 순서로 찾는다.

    WindowsApps 실행 별칭은 제외하고, 활성 venv -> 현재 디렉터리 .venv -> 현재
    인터프리터 옆 -> python.org 설치본 -> PATH 순으로 실제 파일이 있는지 본다.
    """
    candidates = []
    venv = os.environ.get("VIRTUAL_ENV")
    if venv:
        candidates.append(Path(venv) / "Scripts" / "pythonw.exe")
    candidates.append(Path.cwd() / ".venv" / "Scripts" / "pythonw.exe")
    if sys.executable:
        candidates.append(Path(sys.executable).with_name("pythonw.exe"))
    install_bases = []
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        install_bases.append(Path(local_appdata) / "Programs" / "Python")
    program_files = os.environ.get("ProgramFiles")
    if program_files:
        install_bases.append(Path(program_files) / "Python")
    for base in install_bases:
        try:
            dirs = sorted((p for p in base.iterdir()
                           if p.is_dir() and p.name.startswith("Python3")),
                          key=lambda p: p.name, reverse=True)
        except OSError:
            dirs = []
        candidates.extend(d / "pythonw.exe" for d in dirs)
    which = shutil.which("pythonw")
    if which:
        candidates.append(Path(which))
    for candidate in candidates:
        try:
            if candidate.is_file():
                return str(candidate)
        except OSError:
            continue
    return ""


def _launch_command(svc):
    """tray-status.ps1 Invoke-ModuleEnsure과 같은 실행 파일·인자로 명령줄을 만든다.

    powershell/cmd는 conhost.exe --headless 아래에서 돌리고, 인자는 tray처럼
    공백으로 나눈 조각을 그대로 다시 이어 붙여(따옴표 보존) 넘긴다.
    """
    launch = svc.get("launch") or {}
    file = str(launch.get("file") or "").strip()
    if not file:
        raise RuntimeError("launch command is not configured")
    args = str(launch.get("args") or "").split()
    if file == "pythonw":
        exe = _resolve_pythonw()
        if not exe:
            raise RuntimeError("pythonw.exe not found")
        file_args = args
    elif file == "powershell":
        exe = "conhost.exe"
        file_args = ["--headless", "powershell.exe"] + args
    elif file == "cmd":
        exe = "conhost.exe"
        file_args = ["--headless", "cmd.exe"] + args
    else:
        exe = file
        file_args = args
    if " " in exe and not exe.startswith('"'):
        exe = '"%s"' % exe
    return " ".join([exe] + file_args)


def _launch_status(svc):
    """(alive, port_ready, matches, probe_error) — build_status와 같은 생존 규칙.

    포트가 설정된 모듈은 포트가 응답하거나 match 프로세스가 있으면 살아 있고,
    포트가 없는 모듈은 match 프로세스로만 판정한다.
    """
    port = int(svc.get("port") or 0)
    if port > 0:
        try:
            port_ready = _core().port_ok(port)
        except Exception:
            port_ready = False
        if port_ready:
            return True, True, [], ""
    else:
        port_ready = True
    matches = []
    probe_error = ""
    match = str(svc.get("match") or "").strip()
    if match:
        names = [svc["process"]] if str(svc.get("process") or "").strip() else []
        try:
            matches = _core().find_matches(svc, _core().list_processes(names))
        except Exception as exc:
            probe_error = str(exc)
    alive = bool(port_ready or matches) if port > 0 else bool(matches)
    return alive, port_ready, matches, probe_error


def _tray_running():
    """트레이 감독 프로세스(tray-status.ps1)가 도는지 본다. Windows 밖은 항상 False."""
    if getattr(os, "name", "") != "nt":
        return False
    try:
        procs = _core().list_processes(["powershell", "pwsh"])
    except Exception:
        return False
    return any("tray-status.ps1" in str(p.get("cmd") or "").lower() for p in procs)


def _tray_hint():
    try:
        running = _tray_running()
    except Exception:
        running = False
    if running:
        return "; tray supervisor is running and will retry on its next poll"
    return "; tray supervisor is not running, so nothing will retry it automatically"


def _probe_detail(port, match):
    parts = []
    if port > 0:
        parts.append("port %d" % port)
    if match:
        parts.append("process matching %r" % match)
    return " and ".join(parts) or "service liveness"


def _start_launch_service(svc, *, popen=None, verify_timeout=None, poll_interval=None):
    """감독형(launch) 모듈을 직접 띄우고 실제로 살아났는지 확인해 결과를 돌려준다.

    tray-status.ps1 Invoke-ModuleEnsure과 같은 방식(정지 표시 제거, conhost --headless
    또는 pythonw로 작업 디렉터리 core에서 분리 실행)으로 시작한다. 이미 살아 있으면
    중복 실행하지 않고 already-running을 돌려주며, 실패하면 이유를 담은 RuntimeError를
    올린다(트레이 미실행·실행 오류·즉시 종료·포트 미응답·확인 시간 초과).
    """
    name = str(svc.get("name") or "")
    port = int(svc.get("port") or 0)
    match = str(svc.get("match") or "").strip()
    flag = _stopped_flag(svc)
    alive, port_ready, matches, _probe_error = _launch_status(svc)
    if alive:
        if flag.exists():
            flag.unlink()
        if port > 0 and not port_ready:
            pid_txt = matches[0]["pid"] if matches else "?"
            raise RuntimeError(
                "%s: already running (pid %s) but port %d is not responding"
                % (name, pid_txt, port))
        return "already-running"
    # 사용자가 시작을 눌렀으니 정지 표시는 지운다. 이후 트레이 폴링도 이 모듈을 감시한다.
    if flag.exists():
        flag.unlink()
    if popen is None and getattr(os, "name", "") != "nt":
        raise RuntimeError(
            "%s: launch-managed modules are started by the Windows tray supervisor "
            "(unsupported on %s)" % (name, getattr(os, "name", "unknown")))
    try:
        command = _launch_command(svc)
    except Exception as exc:
        raise RuntimeError("%s: launch command error: %s" % (name, exc)) from exc
    runner = popen or subprocess.Popen
    launch_kwargs = {
        "cwd": str(_core().HERE),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if getattr(os, "name", "") == "nt":
        # CREATE_NO_WINDOW: pythonw/conhost 자식이 콘솔 창을 띄우지 않게 한다.
        launch_kwargs["creationflags"] = 0x08000000
    try:
        proc = runner(command, **launch_kwargs)
    except Exception as exc:
        raise RuntimeError("%s: launch failed: %s%s" % (name, exc, _tray_hint())) from exc
    pid = getattr(proc, "pid", None)
    timeout = (LAUNCH_VERIFY_TIMEOUT_SECONDS if verify_timeout is None
               else max(0.0, float(verify_timeout)))
    interval = (LAUNCH_POLL_INTERVAL_SECONDS if poll_interval is None
                else max(0.0, float(poll_interval)))
    if port <= 0 and not match:
        # 생존을 볼 포트·match가 없는 모듈은 실행 프로세스가 살아 있는지만 본다.
        exit_code = proc.poll()
        if exit_code is None:
            return "started"
        raise RuntimeError(
            "%s: launch process exited immediately (exit code %s)%s"
            % (name, exit_code, _tray_hint()))
    deadline = time.monotonic() + timeout
    exit_code = None
    alive = False
    port_ready = port <= 0
    matches = []
    while True:
        alive, port_ready, matches, _probe_error = _launch_status(svc)
        code = proc.poll()
        if code is not None and exit_code is None:
            exit_code = code
        if alive and (port <= 0 or port_ready):
            return "started"
        now = time.monotonic()
        if now >= deadline:
            break
        time.sleep(min(interval, max(0.0, deadline - now)))
    probe = _probe_detail(port, match)
    if alive and port > 0 and not port_ready:
        pid_txt = matches[0]["pid"] if matches else pid
        raise RuntimeError(
            "%s: process started (pid %s) but port %d did not respond within %gs%s"
            % (name, pid_txt, port, timeout, _tray_hint()))
    if exit_code is not None:
        if exit_code == 0:
            raise RuntimeError(
                "%s: launch process exited (exit code 0) before %s became ready%s"
                % (name, probe, _tray_hint()))
        raise RuntimeError(
            "%s: launch process exited immediately (exit code %s); %s is not up%s"
            % (name, exit_code, probe, _tray_hint()))
    raise RuntimeError(
        "%s: launch process is running (pid %s) but %s was not observed within %gs%s"
        % (name, pid, probe, timeout, _tray_hint()))


def start_service(svc, *, popen=None, verify_timeout=None, poll_interval=None):
    # 감독형(launch) 모듈: 정지 표시를 지우고 직접 띄운 뒤 살아났는지 확인한다.
    if svc.get("launch"):
        return _start_launch_service(
            svc, popen=popen, verify_timeout=verify_timeout,
            poll_interval=poll_interval)
    if not svc["task"]:
        raise RuntimeError("no scheduled task for this service")
    if svc["task"] in _core().PROTECTED_TASKS:
        raise RuntimeError("protected task")
    if os.name != "nt":
        # macOS launchctl·Linux systemctl 어댑터로 위임한다(같은 공통 인터페이스).
        return _core().get_platform_adapter().start_task(svc["task"])
    out = _core().run_ps(
        "$t=Get-ScheduledTask -TaskName %s -ErrorAction Stop;"
        "if([string]$t.State -eq 'Running'){'already-running';return};"
        "$wasDisabled=-not $t.Settings.Enabled;"
        "if($wasDisabled){Enable-ScheduledTask -TaskName %s|Out-Null};"
        "try{Start-ScheduledTask -TaskName %s -ErrorAction Stop;'started'}"
        "finally{if($wasDisabled){Disable-ScheduledTask -TaskName %s|Out-Null}}"
        % ((_core().ps_quote(svc["task"]),) * 4))
    return out.strip()


def _can_scope_process_kill(svc):
    """프로세스 종료 범위를 특정할 수 있는 서비스인지(core_status.find_matches와 같은 규칙).

    빈 match는 명령줄이 있는 모든 프로세스와 일치한다(`needle in cmd` 항상 참).
    빈 match·빈 process 서비스(예: 포트 전용 OpenUltron·windows-mcp)는 pid를
    계산하지 않아 감시 대상이 아닌 프로세스를 죽이는 일을 원천 차단한다.
    """
    return bool(str(svc.get("match") or "").strip())


def stop_service(config_path, svc):
    if svc.get("launch"):
        flag = _stopped_flag(svc)
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("stopped", encoding="utf-8")
    if svc["task"] in _core().PROTECTED_TASKS:
        raise RuntimeError("protected task")
    # 이중 방어: find_matches()가 빈 match에서 []를 돌려주지만 여기서도 pid 계산과
    # 프로세스 조회를 건너뛰어 종료 대상을 만들지 않는다. task 중지는 별개로 유지한다.
    pids = []
    if _can_scope_process_kill(svc):
        services = _core().load_config(config_path)
        try:
            procs = _core().list_processes([s["process"] for s in services if s["process"]])
        except Exception:  # 1차 프로세스 조회 실패는 OS 대체 조회로 폴백(대체도 실패하면 그대로 올라간다)
            procs, _ = _core().query_system(services)
        pids = [m["pid"] for m in _core().find_matches(svc, procs)
                if m["pid"] != os.getpid()]
    if os.name != "nt":
        if svc["task"]:
            _core().get_platform_adapter().stop_task(svc["task"])
        for pid in pids:
            _core().terminate_process(pid)
        return pids
    parts = []
    if svc["task"]:
        parts.append("Stop-ScheduledTask -TaskName %s "
                     "-ErrorAction SilentlyContinue" % _core().ps_quote(svc["task"]))
    for pid in pids:
        parts.append("Stop-Process -Id %d -Force -ErrorAction SilentlyContinue"
                     % int(pid))
    if parts:
        _core().run_ps(";".join(parts))
    return pids
