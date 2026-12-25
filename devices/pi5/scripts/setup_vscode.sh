#!/usr/bin/env bash
# VS Code 설치
# Raspberry Pi OS 저장소(archive.raspberrypi.com)에 code 패키지가 있으므로 apt로 바로 설치함
# (설치하면 code 패키지가 Microsoft 저장소를 apt 목록에 추가해 이후 업데이트도 apt로 받음)
# 사용법: sudo bash scripts/setup_vscode.sh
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
    log_console 'setup_vscode' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

# code 패키지가 설치돼 있으면 건너뜀
if pkgs_installed code; then
    skip_done "VS Code is already installed"
fi

log_console 'setup_vscode' "[1/1] Installing VS Code (code)"
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y code

if ! command -v code >/dev/null; then
    log_console 'setup_vscode' "code command not found after installing VS Code" >&2
    exit 1
fi

log_console 'setup_vscode' "VS Code installed: $(code --version 2>/dev/null | head -n 1)"
