#!/usr/bin/env bash
# Hermes Agent 설치 (공식 설치 스크립트, hermesagent.com)
# - ~/.hermes에 설치하고 hermes 명령을 ~/.local/bin에 둠. sudo 없음
# - --non-interactive로 설정 마법사를 건너뛰고, --no-gateway-service로 로그인 백그라운드 서비스도 설치하지 않음
# - 모델·계정은 설정하지 않음 (첫 실행 때 hermes setup으로 모델 연결)
# - 이미 설치돼 있으면 건너뜀
# - 텔레메트리: 공유 지표는 opt-in이라 첫 실행 때 "Share with Nous"를 물음.
#   telemetry.shared_metrics.enabled/send = false와 offer_version = 2를 미리 넣어 묻지 않고 수집·전송도 끔
# Docs: https://hermesagent.com
set -euo pipefail
# silent-log 공통 로그(log_console). 못 찾으면 기존 echo와 같은 출력으로 폴백해 셋업이 멈추지 않음
if ! declare -F log_console >/dev/null 2>&1; then
    _silent_log_src="${BASH_SOURCE[0]:-}"
    if [[ -n "$_silent_log_src" && -f "$(dirname "$_silent_log_src")/../../../tools/silent-log/silent-log.sh" ]]; then
        # shellcheck disable=SC1091
        source "$(dirname "$_silent_log_src")/../../../tools/silent-log/silent-log.sh" 2>/dev/null || true
    fi
    if ! declare -F log_console >/dev/null 2>&1; then
        log_console() { printf '%s\n' "${2:-}"; }
    fi
    unset _silent_log_src
fi

source "$(dirname "$0")/lib.sh"

PATH="$LOCAL_BIN:$PATH"

already_installed=0
if command -v hermes >/dev/null 2>&1; then
    already_installed=1
else
    log_console 'setup_hermes_agent' "Installing Hermes Agent (official installer, non-interactive)"
    installer="$(mktemp)"
    trap 'rm -f "$installer"' EXIT
    curl -fsSL --max-time 60 https://hermesagent.com/install.sh -o "$installer"
    bash "$installer" --non-interactive --no-gateway-service
fi

if ! command -v hermes >/dev/null 2>&1; then
    log_console 'setup_hermes_agent' "hermes not found after install (expected in $LOCAL_BIN)" >&2
    exit 1
fi

# 공유 지표가 이미 꺼져 있으면 느린 hermes 명령을 부르지 않음
telemetry_changed=0
hermes_config="$HOME/.hermes/config.yaml"
if ! awk '/^telemetry:/ { t = 1; next } /^[^ \t]/ { t = 0; s = 0 } t && /^  shared_metrics:/ { s = 1; next } s && /^    enabled:[[:space:]]*false/ { e = 1 } s && /^    send:[[:space:]]*false/ { d = 1 } s && /^    offer_version:[[:space:]]*2[[:space:]]*$/ { v = 1 } END { exit !(e && d && v) }' "$hermes_config" 2>/dev/null; then
    hermes config set telemetry.shared_metrics.enabled false >/dev/null
    hermes config set telemetry.shared_metrics.send false >/dev/null
    # offer_version이 없으면 Hermes가 옛 답으로 보고 한 번 더 물음
    hermes config set telemetry.shared_metrics.offer_version 2 --force >/dev/null
    log_console 'setup_hermes_agent' "Telemetry off: Hermes shared metrics disabled (telemetry.shared_metrics.enabled/send = false, offer_version = 2)"
    telemetry_changed=1
fi

if (( already_installed && ! telemetry_changed )); then
    skip_done "Hermes Agent is already installed ($(command -v hermes))"
fi
hermes --version
log_console 'setup_hermes_agent' "Hermes Agent setup done: run 'hermes setup' once to connect a model, then 'hermes' in a project folder"
echo "Update: hermes update"
