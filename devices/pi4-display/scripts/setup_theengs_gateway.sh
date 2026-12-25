#!/usr/bin/env bash
# theengs-gateway(BLE 센서 -> MQTT) 실행 스크립트
# docker/theengs-gateway/docker-compose.yml 실행 (restart 설정에 따라 재부팅 시 자동 시작)
# 사용법: sudo bash scripts/setup_theengs_gateway.sh
set -euo pipefail

# 로그 형식 함수는 tools/silent-log/silent-log.sh가 원본이다. 못 찾으면 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log="$(dirname "${BASH_SOURCE[0]:-}")/../../../tools/silent-log/silent-log.sh"
    if [[ -f "${BASH_SOURCE[0]:-}" && -f "$_silent_log" ]]; then
        # shellcheck source=/dev/null
        source "$_silent_log" 2>/dev/null || true
    fi
    unset _silent_log
    declare -F log_console >/dev/null 2>&1 || log_console() { printf '%s\n' "${2:-}"; }
fi

if [[ $EUID -ne 0 ]]; then
    log_console 'setup_theengs_gateway' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

repo="$(cd "$(dirname "$0")/.." && pwd)"
compose="$repo/docker/theengs-gateway/docker-compose.yml"

# 컨테이너가 모두 실행 중이면 건너뜀
compose_running "$compose" && skip_done "theengs-gateway is already running"

docker compose -f "$compose" up -d

log_console 'setup_theengs_gateway' "theengs-gateway started"
