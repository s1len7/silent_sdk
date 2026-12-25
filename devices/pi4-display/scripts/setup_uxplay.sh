#!/usr/bin/env bash
# uxplay(AirPlay 화면 미러링 수신) 설치 및 자동실행 설정 스크립트
# 저장소의 .config/autostart/uxplay.desktop을 사용자 ~/.config/autostart/에 복사
# 사용법: sudo bash scripts/setup_uxplay.sh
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
    log_console 'setup_uxplay' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

# sudo로 실행해도 실제 로그인 사용자의 홈에 적용
user_name="${SUDO_USER:-$(whoami)}"
user_home="$(getent passwd "$user_name" | cut -d: -f6)"

src="$(cd "$(dirname "$0")/.." && pwd)/.config/autostart/uxplay.desktop"
dst="$user_home/.config/autostart/uxplay.desktop"

# uxplay가 있고 자동실행 파일이 저장소와 같으면 건너뜀 (원본의 CR은 제거하고 비교)
if pkgs_installed uxplay && cmp -s <(tr -d '\r' < "$src") "$dst"; then
    skip_done "uxplay autostart is already set up"
fi

apt-get update
apt-get install -y uxplay

# ~/.config 등 중간 폴더가 root 소유로 만들어지지 않게 사용자 권한으로 폴더를 만듦
sudo -u "$user_name" mkdir -p "$(dirname "$dst")"
# 원본이 Windows에서 편집된 경우를 대비해 CR 제거
tr -d '\r' < "$src" > "$dst"
chown -R "$user_name:" "$user_home/.config/autostart"

log_console 'setup_uxplay' "Copied uxplay.desktop to $dst"
log_console 'setup_uxplay' "uxplay will start automatically on next login."
