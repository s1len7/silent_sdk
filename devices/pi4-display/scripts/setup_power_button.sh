#!/usr/bin/env bash
# Power off 버튼 활성화 스크립트
# 배선: 37번 핀(GPIO26) - 버튼 - 39번 핀(GND)
# 사용법: sudo bash scripts/setup_power_button.sh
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
    log_console 'setup_power_button' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

config=/boot/firmware/config.txt
line="dtoverlay=gpio-shutdown,gpio_pin=26"

if grep -qx "$line" "$config"; then
    skip_done "Power button is already configured in $config"
elif grep -q "^dtoverlay=gpio-shutdown" "$config"; then
    # 다른 설정의 gpio-shutdown이 있으면 GPIO26으로 교체
    sed -i "s|^dtoverlay=gpio-shutdown.*|$line|" "$config"
    log_console 'setup_power_button' "Updated existing gpio-shutdown line in $config"
else
    # 파일 끝이 특정 모델 섹션([pi5] 등)일 수 있으므로 [all] 섹션으로 추가
    printf '\n[all]\n%s\n' "$line" >> "$config"
    log_console 'setup_power_button' "Added '$line' to $config"
fi

log_console 'setup_power_button' "Reboot required to apply: sudo reboot"
