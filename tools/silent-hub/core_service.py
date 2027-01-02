# 공용 코어 서비스 제어 — 예약 작업 시작/중지, 감독형(launch) 서비스 정지 표시,
# Windows Sandbox 상태·실행(TUI Services 항목, 트레이 메뉴에는 넣지 않는다).
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
import os
import subprocess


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


def start_service(svc):
    # 감독 모듈: 정지 표시를 지우면 트레이가 다음 폴링에 다시 띄운다.
    if svc.get("launch"):
        flag = _stopped_flag(svc)
        if flag.exists():
            flag.unlink()
        return "started"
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
