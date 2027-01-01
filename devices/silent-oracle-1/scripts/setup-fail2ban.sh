#!/bin/bash
# fail2ban으로 SSH 무차별 대입을 차단한다.
# Tailscale 대역(100.64.0.0/10)과 localhost는 차단 대상에서 제외해 자기 접속이 잠기지 않게 한다. # secret-ok: intentional, tracked in improvement item 1.1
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

JAIL_LOCAL=/etc/fail2ban/jail.local
read -r -d '' WANTED <<'JAIL' || true
[DEFAULT]
ignoreip = 127.0.0.1/8 ::1 100.64.0.0/10 # secret-ok: intentional, tracked in improvement item 1.1
bantime = 1h
findtime = 10m
maxretry = 5

[sshd]
enabled = true
backend = systemd
JAIL

if command -v fail2ban-client >/dev/null 2>&1 \
  && [ -f "$JAIL_LOCAL" ] && [ "$(cat "$JAIL_LOCAL")" = "$WANTED" ] \
  && systemctl is-active --quiet fail2ban; then
  log_console 'setup-fail2ban' "fail2ban is already installed and configured, skipped"
  exit "$SKIP_EXIT"
fi

if ! command -v fail2ban-client >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y fail2ban
fi

printf '%s\n' "$WANTED" | sudo tee "$JAIL_LOCAL" >/dev/null
sudo systemctl enable --now fail2ban
sudo systemctl restart fail2ban
for _ in $(seq 1 15); do
  sudo fail2ban-client ping >/dev/null 2>&1 && break
  sleep 1
done
sudo fail2ban-client status sshd
log_console 'setup-fail2ban' "OK fail2ban installed"
