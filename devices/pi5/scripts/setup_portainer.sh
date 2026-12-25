#!/usr/bin/env bash
# Portainer CE 서버 설치 스크립트 (Docker)
# docker/portainer/docker-compose.yml로 실행, 웹 UI는 http://<hostname>.local:9000
# setup_docker.sh 다음에 실행할 것
# 사용법: sudo bash scripts/setup_portainer.sh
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
    log_console 'setup_portainer' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

compose="$(cd "$(dirname "$0")/.." && pwd)/docker/portainer/docker-compose.yml"

if ! command -v docker >/dev/null; then
    log_console 'setup_portainer' "docker not found. Run setup_docker.sh first." >&2
    exit 1
fi

# 컨테이너가 실행 중이면 건너뜀
if compose_running "$compose"; then
    skip_done "Portainer is already running"
fi

log_console 'setup_portainer' "[1/1] Starting Portainer"
docker compose -f "$compose" up -d

log_console 'setup_portainer' "Portainer started: http://$(hostname).local:9000"
log_console 'setup_portainer' "Create the admin account within 5 minutes, or restart the container: docker restart portainer"
