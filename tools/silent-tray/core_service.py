# 공용 코어 서비스 제어 — 예약 작업 시작/중지와 감독형(launch) 서비스 정지 표시.
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
import os


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


def _stopped_flag(svc):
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
    out = _core().run_ps(
        "$t=Get-ScheduledTask -TaskName %s -ErrorAction Stop;"
        "if([string]$t.State -eq 'Running'){'already-running';return};"
        "$wasDisabled=-not $t.Settings.Enabled;"
        "if($wasDisabled){Enable-ScheduledTask -TaskName %s|Out-Null};"
        "try{Start-ScheduledTask -TaskName %s -ErrorAction Stop;'started'}"
        "finally{if($wasDisabled){Disable-ScheduledTask -TaskName %s|Out-Null}}"
        % ((_core().ps_quote(svc["task"]),) * 4))
    return out.strip()


def stop_service(config_path, svc):
    if svc.get("launch"):
        flag = _stopped_flag(svc)
        flag.parent.mkdir(parents=True, exist_ok=True)
        flag.write_text("stopped", encoding="utf-8")
    if svc["task"] in _core().PROTECTED_TASKS:
        raise RuntimeError("protected task")
    services = _core().load_config(config_path)
    try:
        procs = _core().list_processes([s["process"] for s in services if s["process"]])
    except Exception:
        procs, _ = _core().query_system(services)
    pids = [m["pid"] for m in _core().find_matches(svc, procs)
            if m["pid"] != os.getpid()]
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
