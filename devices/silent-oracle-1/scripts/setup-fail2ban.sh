#!/bin/bash
# fail2ban으로 SSH 무차별 대입을 차단한다.
# Tailscale 대역(100.64.0.0/10)과 localhost는 차단 대상에서 제외해 자기 접속이 잠기지 않게 한다.
set -eu

JAIL_LOCAL=/etc/fail2ban/jail.local
read -r -d '' WANTED <<'JAIL' || true
[DEFAULT]
ignoreip = 127.0.0.1/8 ::1 100.64.0.0/10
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
  echo "SKIP fail2ban already installed and configured"
  exit 0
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
echo "OK fail2ban installed"
