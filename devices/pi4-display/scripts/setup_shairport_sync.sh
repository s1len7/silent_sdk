#!/usr/bin/env bash
# shairport-sync(AirPlay 오디오 수신) 설치 스크립트
# 패키지 설치 시 서비스가 자동 등록되어 부팅 시 자동실행됨
# 사용법: sudo bash scripts/setup_shairport_sync.sh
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
    log_console 'setup_shairport_sync' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

pkgs_installed shairport-sync && skip_done "shairport-sync is already installed"

apt-get update
apt-get install -y shairport-sync

log_console 'setup_shairport_sync' "shairport-sync installed."
