#!/usr/bin/env bash
# 블루투스 스피커 다리 설치 스크립트
# 블루투스 스피커(기가지니 등)를 DLNA 렌더러(gmediarender)로 노출해
# Home Assistant dlna_dmr 통합이 media_player로 자동 발견하게 한다.
# - 부팅 시 rfkill 블루투스 차단 해제 (systemd 시스템 서비스)
# - 스피커 자동 재연결 루프 + gmediarender (systemd 사용자 서비스)
# 스피커 MAC은 ~/.config/bluetooth-speaker-bridge/env 의 BT_SPEAKER_MAC 으로 지정
# (없으면 재연결 없이 기본 출력으로만 재생). 페어링은 최초 1회 수동.
# 사용법: sudo bash scripts/setup_bluetooth_speaker_bridge.sh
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
    log_console 'setup_bluetooth_speaker_bridge' "Root privileges required. Run with sudo: sudo bash $0" >&2
    exit 1
fi

source "$(dirname "$0")/lib.sh"

target_user="${SUDO_USER:-root}"
target_home="$(getent passwd "$target_user" | cut -d: -f6)"
config_dir="$target_home/.config/bluetooth-speaker-bridge"
user_unit_dir="$target_home/.config/systemd/user"

# 이미 설치돼 있으면 건너뜀 (패키지 + 서비스 파일 존재)
if pkgs_installed gmediarender gstreamer1.0-plugins-ugly \
    && [[ -f /etc/systemd/system/bluetooth-unblock.service ]] \
    && [[ -f "$user_unit_dir/gmediarender.service" ]] \
    && [[ -f "$user_unit_dir/bluetooth-speaker-reconnect.service" ]] \
    && grep -q '^StartLimitBurst=3$' "$user_unit_dir/gmediarender.service" \
    && grep -q '^StartLimitBurst=3$' "$user_unit_dir/bluetooth-speaker-reconnect.service"; then
    skip_done "bluetooth speaker bridge is already installed"
fi

apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y gmediarender gstreamer1.0-plugins-ugly

# 1) 부팅 시 rfkill 블루투스 차단 해제 (재부팅 후에도 블루투스 유지)
cat > /etc/systemd/system/bluetooth-unblock.service <<'UNIT'
[Unit]
Description=Unblock Bluetooth rfkill
Before=bluetooth.service
After=systemd-rfkill.service

[Service]
Type=oneshot
ExecStart=/bin/sh -c 'for d in /sys/class/rfkill/*; do [ "$(cat $d/type 2>/dev/null)" = bluetooth ] && echo 1 > $d/state; done; true'
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now bluetooth-unblock.service
systemctl enable bluetooth.service

# 2) 사용자 서비스: DLNA 렌더러 + 스피커 재연결 루프 (PipeWire 사용자 세션 필요)
mkdir -p "$config_dir" "$user_unit_dir"
[[ -f "$config_dir/env" ]] || cat > "$config_dir/env" <<'ENV'
# 블루투스 스피커 MAC 주소 (예: BT_SPEAKER_MAC=AA:BB:CC:DD:EE:FF)
# 비워 두면 재연결 없이 기본 출력으로 재생한다.
BT_SPEAKER_MAC=
# HA에 보일 렌더러 이름
DLNA_RENDERER_NAME=Bluetooth Speaker
ENV

cat > "$config_dir/reconnect.sh" <<'LOOP'
#!/usr/bin/env bash
# 스피커 연결이 끊기면 30초 간격으로 재연결한다.
# (§5 의도적 예외: 끊긴 스피커를 30초 간격으로 계속 재연결하는 감시 루프 — run-phonebox-nas-tunnel.ps1과 같은 상시 재연결)
set -u
source "$HOME/.config/bluetooth-speaker-bridge/env" 2>/dev/null || true
[[ -n "${BT_SPEAKER_MAC:-}" ]] || exit 0
while true; do
    if ! bluetoothctl info "$BT_SPEAKER_MAC" 2>/dev/null | grep -q 'Connected: yes'; then
        bluetoothctl power on >/dev/null 2>&1 || true
        bluetoothctl connect "$BT_SPEAKER_MAC" >/dev/null 2>&1 || true
    fi
    sleep 30
done
LOOP
chmod +x "$config_dir/reconnect.sh"

cat > "$user_unit_dir/gmediarender.service" <<'UNIT'
[Unit]
Description=DLNA renderer for Bluetooth speaker (Home Assistant media_player)
After=pipewire.service wireplumber.service bluetooth-speaker-reconnect.service
StartLimitIntervalSec=300
StartLimitBurst=3

[Service]
EnvironmentFile=%h/.config/bluetooth-speaker-bridge/env
ExecStart=/bin/sh -c 'exec gmediarender -f "${DLNA_RENDERER_NAME:-Bluetooth Speaker}"'
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT

cat > "$user_unit_dir/bluetooth-speaker-reconnect.service" <<'UNIT'
[Unit]
Description=Reconnect Bluetooth speaker
After=bluetooth.target
StartLimitIntervalSec=300
StartLimitBurst=3

[Service]
ExecStart=%h/.config/bluetooth-speaker-bridge/reconnect.sh
Restart=always
RestartSec=5

[Install]
WantedBy=default.target
UNIT

chown -R "$target_user:" "$config_dir" "$user_unit_dir"
# 로그인 없이도 사용자 서비스가 뜨게 linger 활성화
loginctl enable-linger "$target_user" || true
sudo -u "$target_user" XDG_RUNTIME_DIR="/run/user/$(id -u "$target_user")" \
    systemctl --user daemon-reload || true
sudo -u "$target_user" XDG_RUNTIME_DIR="/run/user/$(id -u "$target_user")" \
    systemctl --user enable --now gmediarender.service bluetooth-speaker-reconnect.service || true

log_console 'setup_bluetooth_speaker_bridge' "bluetooth speaker bridge installed. Set BT_SPEAKER_MAC in $config_dir/env and pair the speaker once."
