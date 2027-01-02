# 공용 코어 설정·경로·메타 — tray-config.json 메타/서비스 목록과 원자적 설정 IO.
# silent-log-exception: CLI 출력·오류 표시는 print 사용
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
import json
import os
from pathlib import Path

from core_errors import error_summary, record


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CONFIG_PATH = os.path.join(HERE, "tray-config.json")
TRAY_STATUS_PS1 = os.path.join(HERE, "platform-windows", "tray-status.ps1")
RESTART_HUB_PS1 = os.path.join(HERE, "restart-hub.ps1")


def _error_summary(exc, limit=240):
    """오류 요약 정본은 core_errors.error_summary(비밀값 마스킹 포함)다."""
    return error_summary(exc, limit)


def _log_core_failure(event, exc):
    """코어 폴백 실패를 오류 정본(core_errors.record)에 기록하고 요약을 돌려준다.

    [core] <event> failed: <요약> stderr 로그와 TUI 상태 오류 목록(errors)이 같은 레코드를 쓴다.
    """
    return record(event, exc)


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
        _log_core_failure("config load", exc)
    return {"appName": app_name or "silent-hub", "taskName": task_name}


_DEFAULT_META = load_meta(DEFAULT_CONFIG_PATH)
APP_NAME = _DEFAULT_META["appName"]
TASK_NAME = _DEFAULT_META["taskName"]
PROTECTED_TASKS = {TASK_NAME} if TASK_NAME else set()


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
            "unit": str(svc.get("unit", "")),
            "dependsOn": str(svc.get("dependsOn") or ""),
            "launch": svc.get("launch") or None,
        })
    return services


def find_service(config_path, name):
    for svc in _core().load_config(config_path):
        if svc["name"] == name:
            return svc
    return None


def _load_raw_config(config_path):
    with open(config_path, encoding="utf-8-sig") as fh:
        return json.load(fh) or {}


def _save_raw_config(config_path, data):
    target = Path(config_path)
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)


def _runtime_tmp_dir():
    # 실행 중 상태 파일은 저장소 tmp/에만 둔다 (git 추적 대상 아님)
    return Path(__file__).resolve().parents[2] / "tmp"
