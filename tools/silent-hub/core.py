# silent-hub 공용 코어 진입점(facade): 서비스·프로세스·SSH 상태·제어, 버전·업데이트,
# 음성 상태·캡션·레벨, agent-bridge 채팅, 음성 백엔드 전환, TUI·웹 공통 설정, OS 어댑터 재노출.
# silent-log-exception: CLI 출력·오류 표시는 print 사용
# Python standard library only. Shared by CLI/TUI (cli.py), web add-on
# (monitor-server.py), and future silent-hub add-ons.
#
# 실제 구현은 책임별 core_*.py 모듈에 나뉘어 있고, 이 파일은 진입점으로 남아 모든
# 공개/비공개 이름을 예전처럼 그대로 재수출한다 (기존 import·monkeypatch·CLI·테스트 호환).
#   core_config.py        경로·메타·tray-config 로드/원자적 저장
#   core_update.py        git CalVer 버전 조회·자동 업데이트
#   core_status.py        프로세스·예약 작업·포트·SSH·대시보드 스냅샷(캐시·_lock)
#   core_service.py       예약 작업 시작/중지·감독형 서비스 정지 표시
#   core_scrcpy.py        scrcpy 폰 목록 조회·연결(shell=False·시리얼 검증·캐시)
#   core_reason.py        Reason Network 팀 상태(로컬 CLI/MCP만·회전형 토큰 미호출·캐시)
#   core_voice.py         voice-state·진단·캡션·레벨 공유 파일 계약
#   core_voice_backend.py 음성 백엔드(builtin ↔ glassist) 배타 전환
#   core_net.py           폰 페어링 주소·agent-bridge 채팅 HTTP
#   core_chat.py          Nexus 채팅 로그 JSONL 영속화(원자적 기록·상한·마스킹)·조회
#   core_tui_settings.py  테마(THEMES)·전환키·앱 쉘·코드레인·채팅창 높이·Settings
#   core_errors.py        오류 표시 정본: 비밀값 마스킹 요약·[core] 로그·TUI 상태 오류 목록
import json
import math
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from core_config import (
    APP_NAME,
    DEFAULT_CONFIG_PATH,
    HERE,
    PROTECTED_TASKS,
    RESTART_HUB_PS1,
    TASK_NAME,
    TRAY_STATUS_PS1,
    _DEFAULT_META,
    _load_raw_config,
    _log_core_failure,
    _runtime_tmp_dir,
    _save_raw_config,
    find_service,
    load_config,
    load_meta,
)
from core_update import (
    _read_git_version,
    _version_cache,
    apply_update,
    check_update,
    get_version,
)
from core_status import (
    AGENT_KEYWORD_PATTERN,
    CACHE_SECONDS,
    TASK_CACHE_SECONDS,
    _cache,
    _lock,
    _overview,
    _tasks,
    build_status,
    expand_proc_names,
    find_matches,
    is_noise_process,
    list_processes,
    normalize_ports,
    normalize_task_result,
    overview,
    overview_stale,
    port_ok,
    ps_quote,
    query_system,
    read_ssh_status,
    refresh_overview,
    refresh_task_states,
    run_ps,
    task_states,
)
from core_refresh import (
    AGENTS_OVERVIEW_SECONDS,
    DEFAULT_REFRESH_SECONDS,
    OVERVIEW_CACHE_SECONDS,
    VIEW_REFRESH_SECONDS,
    WEB_LOOP_INTERVAL_SECONDS,
    WEB_VIEW_IDLE_SECONDS,
    refresh_due,
    view_needs_status,
    view_overview_max_age,
    view_refresh_seconds,
)
from core_service import (
    SANDBOX_NAME,
    SANDBOX_PROCESSES,
    SANDBOX_TASK,
    _stopped_flag,
    sandbox_entry,
    start_sandbox,
    start_service,
    stop_service,
)
from core_scrcpy import (
    CONNECT_TIMEOUT_SECONDS,
    CREATE_NO_WINDOW,
    DETAIL_CACHE_SECONDS,
    DETAIL_TIMEOUT_SECONDS,
    LIST_CACHE_SECONDS,
    LIST_TIMEOUT_SECONDS,
    MAX_SERIALS,
    SERIAL_MAX_LEN,
    SERIAL_RE,
    PAIR_CODE_RE,
    PAIR_STATE_FILENAME,
    PAIR_TARGET_RE,
    PAIR_TIMEOUT_SECONDS,
    TAILSCALE_STATUS_TIMEOUT_SECONDS,
    ScrcpyError,
    _reset_cache,
    build_command,
    build_pair_command,
    cached_list,
    connect_devices,
    connect_status,
    device_details,
    enrich_devices,
    list_devices,
    load_last_pair_target,
    match_tailscale_peer_ip,
    pair_device,
    pair_state_path,
    pair_status,
    parse_api_level,
    parse_battery_level,
    parse_device_list,
    parse_tailscale_ip,
    parse_tailscale_peers,
    read_device_details,
    save_last_pair_target,
    refresh_async,
    scrcpy_dir,
    start_connect,
    start_pair,
    validate_pair_code,
    validate_pair_target,
    validate_serial,
    validate_serials,
)
# TUI·웹이 쓰는 별칭(다른 코어 모듈 이름과 겹치지 않게 scrcpy_ 접두사를 붙인다)
scrcpy_cached_list = cached_list
scrcpy_refresh_async = refresh_async
scrcpy_start_connect = start_connect
scrcpy_connect_status = connect_status
scrcpy_start_pair = start_pair
scrcpy_pair_status = pair_status
from core_reason import (
    REASON_CACHE_SECONDS,
    REASON_TIMEOUT_SECONDS,
    ReasonError,
    _reset_cache as _reset_reason_cache,
    build_command as build_reason_command,
    cached_status as reason_cached_status,
    detect_reason_binaries,
    detect_reason_binary,
    list_team,
    list_team_cli,
    list_team_mcp,
    parse_reason_payload,
    parse_reason_who,
    refresh_async as reason_refresh_async,
)
from core_net import (
    DEFAULT_AGENT_CHAT_MODEL,
    agent_bridge_working_directories,
    agent_bridge_working_directory,
    get_pair_urls,
    list_agent_models,
    load_agent_bridge_target,
    send_agent_chat,
)
from core_chat import (
    CHAT_LOG_DISPLAY_LIMIT,
    CHAT_LOG_ENTRY_TEXT_MAX,
    CHAT_LOG_FILENAME,
    CHAT_LOG_MAX_ENTRIES,
    chat_log_append,
    chat_log_append_line,
    chat_log_lines,
    chat_log_load,
    chat_log_path,
    format_chat_line,
    mask_chat_secrets,
    parse_chat_line,
)
from core_voice import (
    CAPTION_DEFAULT_TTL,
    CAPTION_DETAIL_STAGES,
    CAPTION_ELLIPSIS,
    CAPTION_MAX_CHARS,
    CAPTION_RED_STAGES,
    CAPTION_IDLE_STAGES,
    CAPTION_SPEECH_MAX_SECONDS,
    CAPTION_SPEECH_MIN_SECONDS,
    CAPTION_SPEECH_SECONDS_PER_CHAR,
    CAPTION_STAGES,
    CAPTION_TONE_NORMAL,
    CAPTION_TONE_RECORDING,
    CAPTION_TTL,
    CAPTION_VOICE_PRIORITY_STAGES,
    MCP_SESSION_EVENT_FILENAME,
    MCP_SESSION_EVENT_KINDS,
    VOICE_CAPTION_FILENAME,
    VOICE_CAPTION_PID_FILENAME,
    VOICE_DIAGNOSTICS_FILENAME,
    VOICE_IDLE_NOISE_CEILING,
    VOICE_LEVEL_FILENAME,
    VOICE_LEVEL_MAX_AGE,
    VOICE_LEVEL_MIN_BARS,
    VOICE_STATES,
    _CAPTION_CONTROL_RE,
    _clamp_voice_unit,
    _live_bands_from_level,
    _parse_voice_level,
    _resample_voice_bands,
    _simulated_voice_energy,
    _voice_level_cache,
    _voice_level_cache_lock,
    caption_overlay_alive,
    caption_pid_path,
    caption_signal,
    caption_speech_seconds,
    caption_tone,
    caption_ttl,
    caption_voice_active,
    clear_voice_caption,
    clip_caption_text,
    format_caption,
    format_caption_elapsed,
    mcp_session_event_path,
    normalize_caption_text,
    read_mcp_session_event,
    read_voice_caption,
    read_voice_diagnostics,
    read_voice_level,
    read_voice_state,
    resolve_voice_energy,
    spawn_caption_window,
    stop_caption_window,
    voice_caption,
    voice_caption_path,
    voice_diagnostics_line,
    voice_diagnostics_path,
    voice_level_path,
    voice_state_path,
    write_mcp_session_event,
    write_voice_caption,
    write_voice_diagnostics,
    write_voice_level,
    write_voice_state,
)
from core_voice_backend import (
    DEFAULT_VOICE_BACKENDS,
    VOICE_BACKENDS,
    _voice_cfg,
    _voice_service_name,
    ensure_voice_backend,
    get_voice_backend,
    get_voice_status,
    switch_voice_backend,
)
from core_errors import (
    ERROR_TTL_SECONDS,
    error_summary,
    record as record_error,
    clear as clear_error,
    status_errors,
)
from core_tui_settings import (
    DEFAULT_TUI_CHAT_HEIGHT,
    DEFAULT_TUI_KEYBINDINGS,
    DEFAULT_TUI_RAIN,
    DEFAULT_TUI_SHELL,
    DEFAULT_TUI_THEME,
    EGA_16,
    THEME_NAMES,
    THEMES,
    TUI_CHAT_HEIGHT_MIN,
    VIEW_ALIASES,
    _is_valid_chat_height,
    _theme_config_path,
    _tui_state_path,
    get_theme_palette,
    get_tui_chat_height,
    get_tui_rain,
    get_tui_settings,
    get_tui_shell_config,
    get_tui_theme,
    load_tui_keybindings,
    normalize_view,
    save_tui_chat_height,
    save_tui_settings,
    set_tui_theme,
    step_view,
)

# 탭 순서 단일 정본: 콘솔 표시·클릭·방향키 순환·웹 탭 버튼·숫자키가 전부 이 순서를 쓴다.
# 구 Monitor 탭은 Services 탭으로 흡수됐고(VIEW_ALIASES: main/monitor → services),
# 저장소 용량은 독립 Storage 탭이다(VIEW_ALIASES: repo/repo_size → storage).
def monitor_port(config_path=None):
    try:
        cfg=json.loads(Path(config_path or DEFAULT_CONFIG_PATH).read_text(encoding="utf-8-sig"))
        return int(cfg.get("monitorPort") or 8777)
    except Exception as exc:  # 설정을 못 읽으면 기본 포트로 폴백하되 원인은 남긴다
        _log_core_failure("monitorPort config", exc)
        return 8777
MONITOR_PORT = monitor_port()
VIEW_ORDER = ("nexus", "services", "storage", "ssh", "tasks", "agents", "reason", "scrcpy", "m11", "macros", "settings")


# --- 크로스플랫폼 OS 어댑터(platform_ops.py) 얇은 연결 ---
# 공통 구현의 정본은 platform_ops.py이며 core는 재노출만 한다.
# (함수 정의가 끝난 뒤에 import해 순환 import를 피한다)
import platform_ops  # noqa: E402

get_platform_adapter = platform_ops.get_platform_adapter
platform_key = platform_ops.platform_key
PlatformUnsupportedError = platform_ops.PlatformUnsupportedError
resolve_powershell = platform_ops.resolve_powershell
run_powershell = platform_ops.run_powershell
terminate_process = platform_ops.terminate_process
open_web_widget = platform_ops.open_web_widget
restart_tray = platform_ops.restart_tray
find_listening_ports = platform_ops.find_listening_ports
iter_processes = platform_ops.iter_processes
has_psutil = platform_ops.has_psutil
get_system_resources = platform_ops.get_system_resources
SYSTEM_RESOURCE_KEYS = platform_ops.SYSTEM_RESOURCE_KEYS
