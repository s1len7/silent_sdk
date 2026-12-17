#!/bin/sh
iface=$(ip route show default 2>/dev/null | awk '{for (i=1; i<=NF; i++) if ($i == "dev") {print $(i+1); exit}}')
lan_ip=""
if [ -n "$iface" ]; then
    lan_ip=$(ip -4 addr show dev "$iface" 2>/dev/null | awk '$1 == "inet" {split($2, a, "/"); print a[1]; exit}')
fi
case "$lan_ip" in
    ''|*[!0-9.]*)
        echo "phonebox-proxy: could not detect LAN IPv4 address (iface=$iface)" >&2
        exit 1
        ;;
esac
sed "s/__LAN_IP__/$lan_ip/" /etc/nginx/phonebox-default.conf.template > /etc/nginx/conf.d/default.conf
echo "phonebox-proxy: listening on $lan_ip:8765"
