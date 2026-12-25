#!/usr/bin/env bash
# SFTP(SSH) 활성화 자동화 스크립트
# 사용법: sudo bash scripts/setup_sftp.sh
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
    log_console 'setup_sftp' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

# ssh 서비스가 등록돼 있고 실행 중이면 건너뜀
if systemctl is-enabled --quiet ssh 2>/dev/null && systemctl is-active --quiet ssh; then
    skip_done "SSH (SFTP) is already enabled and running"
fi

# 1. raspi-config 비대화형 모드로 SSH 활성화 (0 = enable)
log_console 'setup_sftp' "[1/3] Enabling SSH via raspi-config"
raspi-config nonint do_ssh 0

# 2. 서비스 등록 및 시작
log_console 'setup_sftp' "[2/3] Enabling and starting ssh service"
systemctl enable ssh
systemctl start ssh

# 3. 상태 확인 및 접속 정보 출력
log_console 'setup_sftp' "[3/3] Checking status"
if systemctl is-active --quiet ssh; then
    log_console 'setup_sftp' "ssh service is running"
else
    log_console 'setup_sftp' "Failed to start ssh service" >&2
    systemctl status ssh --no-pager >&2 || true
    exit 1
fi

user_name="${SUDO_USER:-$(whoami)}"
port="$(sshd -T 2>/dev/null | awk '/^port /{print $2; exit}')"
port="${port:-22}"

echo
echo "Client (e.g. FileZilla) connection info:"
for ip in $(hostname -I); do
    echo "  Host: sftp://${ip}  User: ${user_name}  Port: ${port}"
done
