#!/usr/bin/env bash
# Kiro CLI 설치 (공식 설치 스크립트, cli.kiro.dev)
# - ~/.kiro에 설치하고 kiro-cli 명령을 ~/.local/bin에 둠. sudo 없음
# - 이미 설치돼 있으면 건너뜀
# - 규칙은 ~/.kiro/steering/AGENTS.md에 적용 (전역 지침서, 항상 포함됨)
# Docs: https://kiro.dev/docs/cli/setup.md, https://kiro.dev/docs/steering.md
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
source "$(dirname "$0")/lib_agent_rules.sh"

PATH="$LOCAL_BIN:$PATH"

already_installed=0
if command -v kiro-cli >/dev/null 2>&1; then
    already_installed=1
else
    log_console 'setup_kiro_cli' "Installing Kiro CLI (official installer)"
    installer="$(mktemp "${TMPDIR:-/tmp}/kiro-install.XXXXXX")" || exit 1
    trap 'rm -f "$installer"' EXIT
    curl -fsSL --max-time 60 https://cli.kiro.dev/install -o "$installer"
    bash "$installer"
fi

if ! command -v kiro-cli >/dev/null 2>&1; then
    log_console 'setup_kiro_cli' "kiro-cli not found after install (expected in $LOCAL_BIN)" >&2
    exit 1
fi
kiro-cli --version

# 텔레메트리: 무료·개인 계정은 텔레메트리와 콘텐츠 공유가 기본 켜짐. 공식 설정 명령으로 둘 다 끔
telemetry_changed=0
for key in telemetry.enabled codeWhisperer.shareCodeWhispererContentWithAWS; do
    if [[ "$(kiro-cli settings "$key" 2>/dev/null || true)" != false* ]]; then
        kiro-cli settings "$key" false >/dev/null
        log_console 'setup_kiro_cli' "Telemetry off: kiro-cli settings $key = false"
        telemetry_changed=1
    fi
done

# 설치가 끝난 뒤에만 규칙을 적용함 (설치 실패 시 규칙 파일만 남지 않게)
rules_status=0
agent_rules_apply kiro || rules_status=$?
if (( rules_status != 0 )); then
    log_console 'setup_kiro_cli' "Failed to apply the silent_sdk rules to Kiro CLI. See the message above" >&2
    exit 1
fi
if (( already_installed && agent_rules_changed == 0 && telemetry_changed == 0 )); then
    skip_done "Kiro CLI is already installed ($(command -v kiro-cli)) and the rules are already applied"
fi
log_console 'setup_kiro_cli' "Kiro CLI setup done: run 'kiro-cli' in a new terminal. Free tier: 50 credits/month"