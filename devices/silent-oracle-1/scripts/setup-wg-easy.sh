#!/bin/bash
# wg-easy(WireGuard 서버)를 VM ~/wg-easy에 세운다.
# 관리자 비밀번호는 VM ~/wg-easy/admin-password.txt(권한 600)에만 두고 저장소에 넣지 않는다.
# Oracle 보안 목록에서 UDP 51820을 여는 것은 콘솔에서 따로 해야 한다.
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

pw_file="$HOME/wg-easy/admin-password.txt"
compose="$HOME/wg-easy/compose.yaml"

container_running() {
  [ "$(sudo docker inspect -f '{{.State.Running}}' wg-easy 2>/dev/null || true)" = "true" ]
}

if [ -f "$pw_file" ] && [ "$(stat -c '%a' "$pw_file")" = "600" ] \
  && [ -f "$compose" ] && container_running; then
  log_console 'setup-wg-easy' "wg-easy is already installed and running, skipped"
  exit "$SKIP_EXIT"
fi

[ -d "$HOME/wg-easy" ] || mkdir -p "$HOME/wg-easy"
if [ ! -f "$pw_file" ]; then
  head -c 18 /dev/urandom | base64 | tr -d '/+=' > "$pw_file"
  log_console 'setup-wg-easy' "admin password created: $pw_file"
fi
[ "$(stat -c '%a' "$pw_file")" = "600" ] || chmod 600 "$pw_file"
PW=$(cat "$pw_file")
TSIP=$(tailscale ip -4)

wanted="$(cat <<EOF2
services:
  wg-easy:
    image: ghcr.io/wg-easy/wg-easy:15
    container_name: wg-easy
    restart: unless-stopped
    environment:
      - INIT_ENABLED=true
      - INIT_USERNAME=admin
      - INIT_PASSWORD=$PW
      - INIT_HOST=silent-oracle-1.mooo.com
      - INIT_PORT=51820
      - INIT_DNS=1.1.1.1
      - INIT_IPV4_CIDR=10.8.0.0/24
      - INIT_IPV6_CIDR=fdcc:ad94:bacf:61a3::/64
    volumes:
      - ./data:/etc/wireguard
      - /lib/modules:/lib/modules:ro
    ports:
      - "51820:51820/udp"
      - "$TSIP:51821:51821/tcp"
    cap_add:
      - NET_ADMIN
      - SYS_MODULE
    sysctls:
      - net.ipv4.ip_forward=1
      - net.ipv4.conf.all.src_valid_mark=1
      - net.ipv6.conf.all.disable_ipv6=0
      - net.ipv6.conf.all.forwarding=1
      - net.ipv6.conf.default.forwarding=1
EOF2
)"

if [ ! -f "$compose" ]; then
  printf '%s\n' "$wanted" > "$compose"
  chmod 600 "$compose"
  log_console 'setup-wg-easy' "compose file written: $compose"
elif ! diff -q <(printf '%s\n' "$wanted") "$compose" >/dev/null 2>&1; then
  # 사용자가 손으로 바꾼 내용은 덮지 않는다 (멱등성 계약 2번)
  log_console 'setup-wg-easy' "existing $compose differs from the template, left unchanged"
fi

if ! container_running; then
  (cd "$HOME/wg-easy" && sudo docker compose up -d)
fi
log_console 'setup-wg-easy' "wg-easy UI: http://$TSIP:51821/ (tailscale only)"
