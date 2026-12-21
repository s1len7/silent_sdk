#!/usr/bin/env bash
# setup_*.sh 모듈 공통 함수 (pi 계열 공용, 장비별 scripts/lib.sh가 source함)

# 이미 설정돼 있을 때의 종료 코드 (setup.sh가 SKIP으로 표시)
SKIP_EXIT=3

# 이미 설정돼 있다는 메시지를 출력하고 SKIP으로 종료
skip_done() {
    echo "$1, skipped"
    exit "$SKIP_EXIT"
}

# 인자로 받은 apt 패키지가 모두 설치돼 있으면 0
pkgs_installed() {
    local p
    for p in "$@"; do
        dpkg-query -W -f='${Status}' "$p" 2>/dev/null | grep -q 'install ok installed' || return 1
    done
}

# docker compose 파일의 서비스가 모두 실행 중이면 0
compose_running() {
    local file="$1" all running
    all="$(docker compose -f "$file" config --services 2>/dev/null | sort)"
    running="$(docker compose -f "$file" ps --services --status running 2>/dev/null | sort)"
    [[ -n "$all" && "$all" == "$running" ]]
}

# ---------------- 공용 로그 형식 함수 (logfmt) ----------------

# logfmt 한 줄: ts, level, msg, host 순서로 키=값, 뒤에 추가 키=값
# 예: ts=2026-12-22T09:00:00+09:00 level=info msg="Docker started" host=pi4-display module=setup_docker
logfmt() {
    local level="$1" msg="$2"; shift 2 || return 0
    local ts; ts="$(date +%Y-%m-%dT%H:%M:%S%z 2>/dev/null || date +%Y-%m-%dT%H:%M:%S)"
    ts="${ts:0:22}:${ts:22:2}"
    printf 'ts=%s level=%s msg="%s" host=%s' "$ts" "$level" "$msg" "$(hostname 2>/dev/null || echo unknown)"
    local kv
    for kv in "$@"; do
        printf ' %s' "$kv"
    done
    printf '\n'
}

# 모듈 시작 첫 줄: 환경 정보(호스트·사용자)와 분기 시작 표시
log_step_start() {
    local name="$1"
    echo
    echo "=== [$name] started $(date +%H:%M:%S)"
    logfmt info "Step started" "module=$name"
}

# 모듈 종료 첫 줄: 결과·소요시간·사유
log_step_finish() {
    local name="$1" result="$2" seconds="$3" reason="${4:-}"
    echo "=== [$name] $result (${seconds}s)"
    local level=info
    [[ "$result" == FAIL* ]] && level=error
    if [[ -n "$reason" ]]; then
        logfmt "$level" "Step finished" "module=$name" "result=${result%% *}" "seconds=$seconds" "reason=$reason"
    else
        logfmt "$level" "Step finished" "module=$name" "result=${result%% *}" "seconds=$seconds"
    fi
}

# 전체 셋업 요약 표 한 줄: 모듈명·결과·소요시간
log_summary_line() {
    local name="$1" result="$2" seconds="$3"
    printf '%-24s %s (%ss)\n' "$name" "$result" "$seconds"
}

# 전체 셋업 요약 로그(logfmt)
log_setup_summary() {
    local total="$1" skipped="$2" failed="$3" level=info
    (( failed )) && level=error
    logfmt "$level" "Setup summary" "total=$total" "skipped=$skipped" "failed=$failed"
}
