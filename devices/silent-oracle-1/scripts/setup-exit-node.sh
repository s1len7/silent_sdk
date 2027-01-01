#!/bin/bash
# Tailscale 출구 노드 제공을 켠다. 승인(관리 콘솔에서 exit node 허용)은 별도다.
set -eu
SKIP_EXIT=3

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다.
# 라이브러리를 못 찾으면(파일만 복사해 배포·curl 실행 등) 기존 echo와 같은 출력으로 계속한다.
if ! declare -F log_console >/dev/null 2>&1; then
    # shellcheck source=/dev/null
    if ! source "$(dirname "${BASH_SOURCE[0]:-$0}")/../../../tools/silent-log/silent-log.sh" 2>/dev/null; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
fi

SYSCTL_FILE=/etc/sysctl.d/99-tailscale.conf

sysctl_file_ok() {
  [ -f "$SYSCTL_FILE" ] || return 1
  [ "$(grep -cx 'net.ipv4.ip_forward = 1' "$SYSCTL_FILE")" = 1 ] || return 1
  [ "$(grep -cx 'net.ipv6.conf.all.forwarding = 1' "$SYSCTL_FILE")" = 1 ] || return 1
}

sysctl_active_ok() {
  [ "$(sysctl -n net.ipv4.ip_forward 2>/dev/null)" = 1 ] || return 1
  [ "$(sysctl -n net.ipv6.conf.all.forwarding 2>/dev/null)" = 1 ] || return 1
}

exit_node_advertised() {
  sudo tailscale debug prefs 2>/dev/null | grep -q '"0.0.0.0/0"'
}

if sysctl_file_ok && sysctl_active_ok && exit_node_advertised; then
  log_console 'setup-exit-node' "exit node is already advertised, skipped"
  exit "$SKIP_EXIT"
fi

# 두 줄을 한 번에 써서 재실행해도 줄이 중복되지 않게 한다
# (이전 tee 뒤 tee -a 방식은 append 경로라 중복이 쌓일 여지가 있었다).
if ! sysctl_file_ok; then
  printf '%s\n' 'net.ipv4.ip_forward = 1' 'net.ipv6.conf.all.forwarding = 1' | sudo tee "$SYSCTL_FILE" >/dev/null
fi
if ! sysctl_active_ok; then
  sudo sysctl -p "$SYSCTL_FILE"
fi
if ! exit_node_advertised; then
  sudo tailscale set --advertise-exit-node
fi
log_console 'setup-exit-node' "exit node advertised; approve it in the Tailscale admin console"
