#!/bin/sh

# 로그 형식 함수(log_console)는 tools/silent-log/silent-log.sh가 원본이다 (bash 전용).
# sh로 실행되거나 라이브러리를 못 찾으면(컨테이너 단독 배포 등) 기존 echo와 같은 출력으로 계속한다.
if ! command -v log_console >/dev/null 2>&1; then
    if [ -n "${BASH_VERSION:-}" ]; then
        # shellcheck source=/dev/null
        . "$(dirname "$0")/../../../../../../tools/silent-log/silent-log.sh" 2>/dev/null || true
    fi
    command -v log_console >/dev/null 2>&1 || log_console() { printf '%s\n' "${2:-}"; }
fi

iface=$(ip route show default 2>/dev/null | awk '{for (i=1; i<=NF; i++) if ($i == "dev") {print $(i+1); exit}}')
lan_ip=""
if [ -n "$iface" ]; then
    lan_ip=$(ip -4 addr show dev "$iface" 2>/dev/null | awk '$1 == "inet" {split($2, a, "/"); print a[1]; exit}')
fi
case "$lan_ip" in
    ''|*[!0-9.]*)
        log_console '15-phonebox-lan-ip' "phonebox-proxy: could not detect LAN IPv4 address (iface=$iface)" >&2
        exit 1
        ;;
esac
sed "s/__LAN_IP__/$lan_ip/" /etc/nginx/phonebox-default.conf.template > /etc/nginx/conf.d/default.conf
log_console '15-phonebox-lan-ip' "phonebox-proxy: listening on $lan_ip:8765"
