# 공용 코어 음성 백엔드 전환 — builtin(wakeword@control-chat-ui) ↔ glassist 배타 전환과 복구.
# 실행 중 선택한 백엔드는 git이 추적하지 않는 tmp/voice-backend.json에 저장하고,
# tray-config.json의 voice.backend는 기본값으로만 읽는다(실행 중 추적 파일을 고치지 않는다).
# Python standard library only. core.py가 모든 공개/비공개 이름을 재수출한다.
from core_config import _error_summary
from core_errors import clear as _clear_error


def _core():
    """core 진입점(facade)을 호출 시점에 읽는다 — core.HERE 패치와 순환 import를 피한다."""
    import core  # noqa: PLC0415
    return core


VOICE_BACKENDS = ("builtin", "glassist")
VOICE_STATE_FILENAME = "voice-backend.json"
TRAY_VOICE_ERROR_SOURCE = "voice-switch"
DEFAULT_VOICE_BACKENDS = {
    "builtin": {"service": "wakeword@control-chat-ui"},
    "glassist": {"service": "glassist"},
}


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


def _voice_state_path(config_path=None, base_dir=None):
    """음성 백엔드 실행 중 선택 저장 경로(tmp/voice-backend.json)."""
    from core_tui_settings import _tui_state_path  # noqa: PLC0415
    return _tui_state_path(config_path, base_dir).with_name(VOICE_STATE_FILENAME)


def _read_voice_override(config_path=None, base_dir=None):
    try:
        data = _core()._load_raw_config(str(_voice_state_path(config_path, base_dir)))
    except Exception:  # 상태 파일 없음·손상은 tray-config.json 기본값 폴백으로 넘어간다
        return ""
    backend = str(data.get("backend") or "").strip().lower() if isinstance(data, dict) else ""
    return backend if backend in VOICE_BACKENDS else ""


def _save_voice_override(backend, config_path=None, base_dir=None):
    path = _voice_state_path(config_path, base_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    _core()._save_raw_config(str(path), {"backend": backend})


def get_voice_backend(config_path):
    """Return active voice backend ('builtin' or 'glassist'): tmp 상태 우선, tray-config.json은 기본값."""
    override = _read_voice_override(config_path)
    if override:
        return override
    cfg = _core()._load_raw_config(config_path)
    voice, _ = _voice_cfg(cfg)
    backend = str(voice.get("backend") or "builtin").strip().lower()
    if backend not in VOICE_BACKENDS:
        raise ValueError(f"unsupported voice.backend: {backend!r} (expected one of {VOICE_BACKENDS})")
    return backend


def get_voice_status(config_path, *, procs=None):
    """Return active voice backend and per-backend service/running state."""
    active = _core().get_voice_backend(config_path)
    cfg = _core()._load_raw_config(config_path)
    _, backends_cfg = _voice_cfg(cfg)
    services = {s["name"]: s for s in _core().load_config(config_path)}
    process_error = ""
    if procs is None:
        try:
            procs = _core().list_processes([s["process"] for s in services.values() if s.get("process")])
        except Exception as exc:
            try:
                procs, _ = _core().query_system(list(services.values()))
            except Exception as fallback_exc:
                procs = []
                process_error = (f"프로세스 조회 실패: {_error_summary(exc)} / "
                                 f"대체 조회 실패: {_error_summary(fallback_exc)}")
    backends = []
    for name in VOICE_BACKENDS:
        svc_name = _voice_service_name(backends_cfg, name)
        svc = services.get(svc_name) if svc_name else None
        backends.append({
            "name": name,
            "service": svc_name or None,
            "configured": svc is not None,
            "running": bool(svc and _core().find_matches(svc, procs)),
            "active": name == active,
        })
    result = {
        "backend": active,
        "allowed": list(VOICE_BACKENDS),
        "backends": backends,
    }
    if process_error:
        result["error"] = process_error
    return result


def switch_voice_backend(config_path, backend, *, stop_fn=None, start_fn=None):
    """Exclusively switch voice backend (stop other backend services first, then start target)."""
    target = str(backend or "").strip().lower()
    if target not in VOICE_BACKENDS:
        raise ValueError(f"unsupported voice.backend: {target!r} (expected one of {VOICE_BACKENDS})")

    cfg = _core()._load_raw_config(config_path)
    voice, backends_cfg = _voice_cfg(cfg)

    services = {s["name"]: s for s in _core().load_config(config_path)}
    stopper = stop_fn if stop_fn is not None else _core().stop_service
    starter = start_fn if start_fn is not None else _core().start_service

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
    # 추적 설정(tray-config.json)은 쓰지 않고 실행 중 상태 파일에만 저장한다.
    _save_voice_override(target, config_path)
    _clear_error(TRAY_VOICE_ERROR_SOURCE)  # 트레이의 지난 전환 실패 표시를 해소
    return {
        "backend": target,
        "stopped": stopped,
        "started": started,
        "target_service_configured": bool(target_svc_name and target_svc_name in services),
    }


def ensure_voice_backend(config_path, *, procs=None, stop_fn=None, start_fn=None, respect_stopped_flag=True):
    """Ensure the active voice.backend process is running and opposing backends are stopped."""
    active = _core().get_voice_backend(config_path)
    cfg = _core()._load_raw_config(config_path)
    _, backends_cfg = _voice_cfg(cfg)
    services = {s["name"]: s for s in _core().load_config(config_path)}
    if procs is None:
        try:
            procs = _core().list_processes([s["process"] for s in services.values() if s.get("process")])
        except Exception:  # 1차 조회 실패는 OS 대체 조회로 폴백하고, 대체 조회도 실패하면 예외를 그대로 올린다
            procs, _ = _core().query_system(list(services.values()))

    stopper = stop_fn if stop_fn is not None else _core().stop_service
    starter = start_fn if start_fn is not None else _core().start_service

    stopped = []
    for name in VOICE_BACKENDS:
        if name == active:
            continue
        svc_name = _voice_service_name(backends_cfg, name)
        svc = services.get(svc_name)
        if svc and _core().find_matches(svc, procs):
            stopper(config_path, svc)
            stopped.append(svc_name)

    target_svc_name = _voice_service_name(backends_cfg, active)
    target_svc = services.get(target_svc_name)
    if not target_svc:
        return {"backend": active, "service": target_svc_name or None, "action": "not-configured", "stopped": stopped}
    if _core().find_matches(target_svc, procs):
        return {"backend": active, "service": target_svc_name, "action": "already-running", "stopped": stopped}
    if respect_stopped_flag and target_svc.get("launch") and _core()._stopped_flag(target_svc).exists():
        return {"backend": active, "service": target_svc_name, "action": "skipped-manual-stop", "stopped": stopped}
    starter(target_svc)
    return {"backend": active, "service": target_svc_name, "action": "started", "stopped": stopped}
