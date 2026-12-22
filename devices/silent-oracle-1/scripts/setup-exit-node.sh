#!/bin/bash
# Tailscale 출구 노드 제공을 켠다. 승인(관리 콘솔에서 exit node 허용)은 별도다.
set -eu
echo 'net.ipv4.ip_forward = 1' | sudo tee /etc/sysctl.d/99-tailscale.conf >/dev/null
echo 'net.ipv6.conf.all.forwarding = 1' | sudo tee -a /etc/sysctl.d/99-tailscale.conf >/dev/null
sudo sysctl -p /etc/sysctl.d/99-tailscale.conf
sudo tailscale set --advertise-exit-node
echo "exit node advertised; approve it in the Tailscale admin console"
