# 탭별 실시간 갱신 정책 단일 정본(코어) — TUI·웹 서버가 같은 주기를 쓴다.
#
# 원칙:
# 1) 지금 보여 주는 탭만 활성 갱신한다(안 보는 탭·화면이 없는 웹은 상태 폴링을 멈춘다).
# 2) 로컬 파일·로그(ssh-status.json, tmp/logs, nexus-chat.jsonl)는 파일 변경 감지 즉시 반영한다.
#    (SSH는 core_status.read_ssh_status가 파일 mtime으로 캐시한다)
# 3) SSH·Tasks·Reason(list_team)·Phones(adb)처럼 폴링이 필요한 소스는 짧은 주기 +
#    백그라운드 비동기 수집 + 캐시 즉시 표시(바뀐 프레임만 렌더)로 처리한다.
from __future__ import annotations

import time

# 탭별 상태 갱신 주기(초). None이면 상태 폴링을 하지 않는다(로컬 스캔·사용자 조작 시에만 갱신).
# - Services 2초: 프로세스·포트 확인은 가볍고 상태 변화를 빨리 보여 줄 때 유용하다.
# - Agents 2.5초: 프로세스 목록(overview)은 2~3초면 충분하고 PowerShell 부담도 작다.
# - Tasks 5초: Task Scheduler 조회가 PowerShell 1회(~0.8초)라 5초로 묶는다.
# - SSH 5초: ssh-status.json은 파일 이벤트(mtime)로 즉시 반영되고, 폴링은 누락 대비 백업이다.
# - Reason 5초: 로컬 MCP list_team subprocess(타임아웃 5초)라 캐시 TTL 5초와 맞춘다.
# - Phones 5초: adb 폰 목록 5초 캐시(배터리·API 세부는 30초 캐시 유지).
# - Nexus 3초: VUI 코드레인에 쓰는 서비스 alive 이름만 필요하다.
VIEW_REFRESH_SECONDS = {
    "nexus": 3.0,
    "services": 2.0,
    "agents": 2.5,
    "ssh": 5.0,
    "tasks": 5.0,
    "reason": 5.0,
    "scrcpy": 5.0,
    "storage": None,
    "m11": None,
    "macros": None,
    "settings": None,
}
DEFAULT_REFRESH_SECONDS = 3.0
# overview(tasks·processes) 캐시를 새로 조회하는 최대 나이(초)
OVERVIEW_CACHE_SECONDS = 5.0
AGENTS_OVERVIEW_SECONDS = 2.5
# 웹: 마지막 /api/frame 요청이 이 시간 안에 있으면 그 탭을 보고 있는 것으로 본다.
WEB_VIEW_IDLE_SECONDS = 15.0
WEB_LOOP_INTERVAL_SECONDS = 0.5


def view_refresh_seconds(view):
    """탭(view)의 상태 갱신 주기(초). 폴링하지 않는 탭은 None."""
    name = str(view or "").strip().lower()
    if name in VIEW_REFRESH_SECONDS:
        return VIEW_REFRESH_SECONDS[name]
    return DEFAULT_REFRESH_SECONDS


def view_needs_status(view):
    """build_status 스냅샷을 주기적으로 갱신할 탭인지.

    Reason·Phones는 자체 캐시(TTL 5초)를 프레임이 읽을 때 백그라운드 갱신을 시작하므로
    상태 스냅샷 폴링 대상이 아니다. storage·m11·macros·settings는 폴링하지 않는다.
    """
    name = str(view or "").strip().lower()
    if name in ("reason", "scrcpy"):
        return False
    return VIEW_REFRESH_SECONDS.get(name, DEFAULT_REFRESH_SECONDS) is not None


def view_overview_max_age(view):
    """그 탭이 보일 때 overview(tasks·processes)를 허용하는 최대 캐시 나이(초)."""
    name = str(view or "").strip().lower()
    if name == "agents":
        return AGENTS_OVERVIEW_SECONDS
    return OVERVIEW_CACHE_SECONDS


def refresh_due(interval, last_at, now=None):
    """interval초가 지났는지(또는 한 번도 갱신 안 했는지). interval<=0/None이면 False."""
    if interval is None:
        return False
    try:
        gap = float(interval)
    except (TypeError, ValueError):
        return False
    if gap <= 0:
        return False
    now = time.monotonic() if now is None else float(now)
    try:
        last = float(last_at or 0.0)
    except (TypeError, ValueError):
        last = 0.0
    return last <= 0 or (now - last) >= gap
